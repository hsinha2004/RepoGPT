from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any

import structlog

logger = structlog.get_logger(__name__)

# USD per 1,000,000 tokens (input, output), checked 2026-12-22 on each provider's price page.
MODEL_PRICING: dict[str, tuple[float, float]] = {
    # Anthropic
    "claude-fable-5-2": (8.00, 40.00),
    "claude-opus-5-6": (4.00, 20.00),
    "claude-opus-5-5": (4.00, 20.00),
    "claude-opus-5": (5.00, 25.00),
    "claude-opus-4-8": (5.00, 25.00),
    "claude-opus-4-7": (5.00, 25.00),
    "claude-opus-4-6": (5.00, 25.00),
    "claude-sonnet-5-6": (2.00, 10.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-sonnet-5": (2.00, 10.00),
    "claude-sonnet-4-6": (3.00, 15.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-haiku-4-5": (1.00, 5.00),
    # OpenAI
    "gpt-6.3-astra": (8.00, 40.00),
    "gpt-6.2-astra": (8.00, 40.00),
    "gpt-6.2-sol": (2.00, 10.00),
    "gpt-6.1-sol": (2.00, 10.00),
    "gpt-6-sol": (2.00, 10.00),
    "gpt-6.1-terra": (1.00, 5.00),
    "gpt-6-luna": (0.10, 0.50),
    "gpt-5.4": (2.50, 15.00),
    "gpt-5.4-mini": (0.75, 4.50),
    "gpt-5.4-nano": (0.20, 1.25),
    "gpt-4.1": (2.00, 8.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    # Google Gemini (3.8 and 3.6 Flash cost half of this until 2026-12-31)
    "gemini-4-carbon": (4.00, 20.00),
    "gemini-4-neon": (3.00, 15.00),
    "gemini-4-hydrogen": (1.50, 7.50),
    "gemini-3.8-flash": (1.50, 7.50),
    "gemini-3.6-flash": (1.50, 7.50),
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "gemini-2.5-flash-lite": (0.10, 0.40),
    # Groq
    "gpt-oss-120b": (0.15, 0.60),
    "gpt-oss-20b": (0.075, 0.30),
}

# What may follow a known name and still be the same model: a snapshot date or a tag.
_SNAPSHOT = r"(-\d{4}[\d-]*|-latest|:[\w-]+)?"


def _plain(model: str) -> str:
    """ "anthropic/claude-sonnet-5.6" and "claude-sonnet-5-6" are the same model."""
    return model.lower().rsplit("/", 1)[-1].replace(".", "-")


@lru_cache(maxsize=4)
def _overrides(pricing_json: str) -> dict[str, tuple[float, float]]:
    """LLM_PRICING_JSON: {"model-id": {"input_per_mtok": x, "output_per_mtok": y}} or [x, y]."""
    try:
        prices: dict[str, tuple[float, float]] = {}
        entries: dict[str, Any] = json.loads(pricing_json)
        for model, rates in entries.items():
            if isinstance(rates, dict):
                rates = (rates["input_per_mtok"], rates["output_per_mtok"])
            into, out = rates
            prices[_plain(model)] = (float(into), float(out))
        return prices
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        logger.warning("llm_pricing_json_ignored", error=f"{type(exc).__name__}: {exc}")
        return {}


def calculate_cost(
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    pricing_override_json: str | None = None,
) -> float | None:
    """Cost in USD (§9.7): 0.0 for local, fake and free models, None when the price is unknown."""
    name = _plain(model)
    if any(word in name for word in ("fake", "ollama", "mock")) or name.endswith(":free"):
        return 0.0

    prices = _overrides(pricing_override_json) if pricing_override_json else {}
    rates = prices.get(name) or next(
        (
            rates
            for known, rates in MODEL_PRICING.items()
            if re.fullmatch(re.escape(_plain(known)) + _SNAPSHOT, name)
        ),
        None,
    )
    if rates is None:
        return None  # never guessed (§9.7)
    return round((prompt_tokens * rates[0] + completion_tokens * rates[1]) / 1_000_000, 6)
