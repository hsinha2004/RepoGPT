from __future__ import annotations

from typing import NamedTuple


class ProviderPreset(NamedTuple):
    name: str
    default_base_url: str | None
    default_model: str
    default_fast_model: str


PRESETS: dict[str, ProviderPreset] = {
    "gemini": ProviderPreset(
        name="gemini",
        default_base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        default_model="gemini-3.8-flash",
        default_fast_model="gemini-3.8-flash",
    ),
    "anthropic": ProviderPreset(
        name="anthropic",
        default_base_url=None,
        default_model="claude-sonnet-5-6",
        default_fast_model="claude-haiku-5-5",
    ),
    "openai": ProviderPreset(
        name="openai",
        default_base_url="https://api.openai.com/v1",
        default_model="gpt-6.2-sol",
        default_fast_model="gpt-6-luna",
    ),
    "groq": ProviderPreset(
        name="groq",
        default_base_url="https://api.groq.com/openai/v1",
        default_model="openai/gpt-oss-120b",
        default_fast_model="openai/gpt-oss-20b",
    ),
    "openrouter": ProviderPreset(
        name="openrouter",
        default_base_url="https://openrouter.ai/api/v1",
        default_model="anthropic/claude-sonnet-5.6",
        default_fast_model="openai/gpt-6-luna",
    ),
    "ollama": ProviderPreset(
        name="ollama",
        default_base_url="http://localhost:11434/v1",
        default_model="qwen2.5-coder:3b",
        default_fast_model="qwen2.5-coder:3b",
    ),
    "fake": ProviderPreset(
        name="fake",
        default_base_url=None,
        default_model="fake",
        default_fast_model="fake",
    ),
}
