"""Retry policy for LLM provider calls (§9.7).

Retry only what can succeed on a second try: 429, 5xx, timeouts and dropped connections.
Bad requests and rejected API keys fail immediately. Streams are retried only before the
first token has been sent, so a client never sees a duplicated half-answer.
"""

from __future__ import annotations

import asyncio
import random
from collections.abc import AsyncIterator, Callable
from typing import Any

import structlog
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential_jitter

from app.services.llm.base import LLMDelta

logger = structlog.get_logger(__name__)

MAX_ATTEMPTS = 3
MAX_RETRY_AFTER_SECONDS = 20.0
_TRANSIENT_NAMES = {"RateLimitError", "APITimeoutError", "APIConnectionError"}


def _status(exc: BaseException) -> int | None:
    status = getattr(exc, "status_code", None)
    return status if isinstance(status, int) else None


def is_retryable(exc: BaseException) -> bool:
    """True for errors a later attempt can fix (rate limits, outages, timeouts)."""
    if type(exc).__name__ in _TRANSIENT_NAMES:
        return True
    status = _status(exc)
    return status is not None and (status == 429 or status >= 500)


def retry_after_seconds(exc: BaseException) -> float | None:
    """The provider's ``Retry-After`` hint in seconds, when it sent a numeric one."""
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    if not headers:
        return None
    value = headers.get("retry-after")
    try:
        return min(float(value), MAX_RETRY_AFTER_SECONDS) if value is not None else None
    except (TypeError, ValueError):
        return None


# Decorator for one-shot ``complete`` calls.
retry_transient = retry(
    retry=retry_if_exception(is_retryable),
    stop=stop_after_attempt(MAX_ATTEMPTS),
    wait=wait_exponential_jitter(initial=1.0, max=10.0),
    reraise=True,
)


async def stream_with_retry(
    open_stream: Callable[[], AsyncIterator[LLMDelta]], *, provider: str
) -> AsyncIterator[LLMDelta]:
    """Yield from ``open_stream()``, reopening it on transient errors before the first delta."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        started = False
        try:
            async for delta in open_stream():
                started = True
                yield delta
            return
        except Exception as exc:
            if started or attempt == MAX_ATTEMPTS or not is_retryable(exc):
                raise
            delay = retry_after_seconds(exc) or min(10.0, 2.0 ** (attempt - 1)) + random.uniform(
                0, 0.5
            )
            logger.warning(
                "llm_stream_retry",
                provider=provider,
                attempt=attempt,
                status=_status(exc),
                delay_s=round(delay, 2),
            )
            await asyncio.sleep(delay)


def describe_llm_error(exc: BaseException) -> tuple[str, str] | None:
    """A user-facing (code, message) for provider failures; None for anything else."""
    status = _status(exc)
    name = type(exc).__name__
    if name == "RateLimitError" or status == 429:
        return (
            "LLM_RATE_LIMITED",
            "The language model provider is rate limiting requests. Wait a moment and try again.",
        )
    if name in {"APITimeoutError", "APIConnectionError"} or (status is not None and status >= 500):
        return (
            "LLM_UNAVAILABLE",
            "The language model provider is unavailable right now. Try again in a moment.",
        )
    if status in (401, 403):
        return (
            "LLM_AUTH_FAILED",
            "The language model provider rejected the server's API key. Ask an administrator to check it.",
        )
    return None


__all__: list[Any] = [
    "describe_llm_error",
    "is_retryable",
    "retry_transient",
    "stream_with_retry",
]
