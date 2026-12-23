import inspect
from types import SimpleNamespace as NS
from typing import Any

import pytest
from pydantic import BaseModel

from app.core.config import Settings
from app.core.errors import UpstreamError
from app.schemas.retrieval import RouteResult
from app.services.llm.anthropic_provider import AnthropicProvider
from app.services.llm.base import THINKING_ROOM, ChatMessage
from app.services.llm.factory import get_llm_provider, resolve_model_name
from app.services.llm.fake import FakeProvider
from app.services.llm.openai_compat_provider import OpenAICompatibleProvider
from app.services.llm.presets import PRESETS
from app.services.llm.pricing import calculate_cost
from app.services.llm.structured import parse_structured_response


class SampleSchema(BaseModel):
    name: str
    count: int


@pytest.mark.asyncio
async def test_fake_provider_complete_extractive_citations() -> None:
    provider = FakeProvider()
    messages = [
        ChatMessage(
            role="user",
            content="""<sources>
<source id="S1" path="backend/app/main.py" lines="10-25" symbol="create_app">
10 | def create_app():
11 |     app = FastAPI()
12 |     return app
</source>
<source id="S2" path="backend/app/auth.py" lines="5-15" symbol="login">
5 | def login(email: str):
6 |     return Token()
</source>
</sources>
Question: Where is create_app defined?""",
        )
    ]

    res = await provider.complete(messages)
    assert res.text
    assert "[S1]" in res.text
    assert "[S2]" in res.text
    assert "`create_app`" in res.text
    assert res.usage.prompt_tokens > 0
    assert res.usage.completion_tokens > 0
    assert res.finish_reason == "stop"


@pytest.mark.asyncio
async def test_fake_provider_complete_structured_route() -> None:
    provider = FakeProvider()
    messages = [
        ChatMessage(
            role="user",
            content="Where is the JWT token created in backend/app/auth/security.py?",
        )
    ]

    res = await provider.complete(messages, response_schema=RouteResult)
    assert res.parsed is not None
    assert isinstance(res.parsed, RouteResult)
    assert res.parsed.intent == "locate"
    assert res.parsed.strategy in ("keyword", "vector", "hybrid", "hybrid_rerank")


@pytest.mark.asyncio
async def test_fake_provider_stream() -> None:
    provider = FakeProvider()
    messages = [
        ChatMessage(
            role="user",
            content="""<sources>
<source id="S1" path="app/test.py" lines="1-2">
1 | print('hello')
</source>
</sources>
Question: Test question""",
        )
    ]

    tokens: list[str] = []
    final_usage = None
    async for delta in provider.stream(messages):
        if delta.text:
            tokens.append(delta.text)
        if delta.usage:
            final_usage = delta.usage

    full_text = "".join(tokens)
    assert "[S1]" in full_text
    assert final_usage is not None
    assert final_usage.completion_tokens > 0


def test_pricing_calculation() -> None:
    # Known model: gpt-4o ($2.50 / $10.00 per 1M)
    cost = calculate_cost("gpt-4o", prompt_tokens=1000, completion_tokens=500)
    assert cost is not None
    # 1000 * 2.5/1M + 500 * 10/1M = 0.0025 + 0.0050 = 0.0075
    assert cost == 0.0075

    # Fake / Ollama -> 0.0
    assert calculate_cost("fake", 5000, 2000) == 0.0
    assert calculate_cost("ollama-llama3", 5000, 2000) == 0.0

    # Unknown model -> None (never guessed)
    assert calculate_cost("my-custom-unlisted-model-v99", 100, 100) is None

    # Custom override JSON
    override = '{"custom-model": [1.0, 2.0]}'
    cost_override = calculate_cost(
        "custom-model",
        prompt_tokens=1_000_000,
        completion_tokens=1_000_000,
        pricing_override_json=override,
    )
    assert cost_override == 3.0


def test_structured_json_extraction() -> None:
    raw_markdown = """Here is the result:
```json
{
  "name": "RepoGPT",
  "count": 42
}
```
Done."""
    parsed, err = parse_structured_response(raw_markdown, SampleSchema)
    assert err is None
    assert parsed is not None
    assert parsed.name == "RepoGPT"
    assert parsed.count == 42


def test_factory_offline_mode() -> None:
    settings = Settings(LLM_PROVIDER="gemini", LLM_API_KEY=None)
    provider = get_llm_provider(settings)
    assert provider.name == "fake"
    assert isinstance(provider, FakeProvider)

    # Model resolution
    assert resolve_model_name(settings, fast=False) == "gemini-3.8-flash"
    assert resolve_model_name(settings, fast=True) == "gemini-3.8-flash"


def test_every_preset_model_has_a_price() -> None:
    for name, preset in PRESETS.items():
        for model in (preset.default_model, preset.default_fast_model):
            priced = calculate_cost("ollama" if name == "ollama" else model, 1000, 1000)
            assert priced is not None, f"{name}: {model}"


def test_prices_are_never_borrowed_from_a_similar_name() -> None:
    million = 1_000_000
    assert calculate_cost("gpt-4o-mini", million, 0) == 0.15  # was billed as gpt-4o
    assert calculate_cost("gpt-4o-2024-08-06", million, 0) == 2.5
    assert calculate_cost("anthropic/claude-sonnet-5.6", million, 0) == 2.0
    assert calculate_cost("claude-sonnet-5-9", million, 0) is None
    assert calculate_cost("gpt-5.5-pro", million, 0) is None
    assert calculate_cost("o", million, 0) is None  # used to match the first name containing "o"
    assert calculate_cost("meta/llama-9:free", million, 0) == 0.0


def test_price_override_formats() -> None:
    documented = '{"My-Model": {"input_per_mtok": 1.5, "output_per_mtok": 2.5}}'
    assert calculate_cost("my-model", 1_000_000, 1_000_000, documented) == 4.0
    assert calculate_cost("gpt-4o", 1_000_000, 0, '{"gpt-4o": [9, 9]}') == 9.0
    assert calculate_cost("gpt-4o", 1_000_000, 0, "not json") == 2.5


@pytest.mark.parametrize(
    "bad",
    [
        {"LLM_PROVIDER": "gemni"},
        {"LLM_PROVIDER": "openai_compatible", "LLM_MODEL": "m", "LLM_BASE_URL": None},
    ],
)
def test_mistyped_provider_settings_stop_the_app(bad: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="LLM_PROVIDER"):
        Settings(**bad)
    assert Settings(LLM_PROVIDER=" Gemini ").LLM_PROVIDER == "gemini"


class _Limiter:
    def acquire(self) -> Any:
        return self

    async def __aenter__(self) -> None: ...

    async def __aexit__(self, *_: Any) -> None: ...


def _checked(real: Any, reply: Any, seen: list[dict[str, Any]]) -> Any:
    """A stand-in for an SDK call that rejects arguments the installed SDK does not know."""
    signature = inspect.signature(real)

    async def call(**kwargs: Any) -> Any:
        signature.bind(**kwargs)
        seen.append(kwargs)
        return reply

    return call


HELLO = [ChatMessage(role="system", content="Be brief."), ChatMessage(role="user", content="Hi")]


async def test_claude_requests_fit_the_installed_sdk(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = AnthropicProvider(api_key="k", limiter=_Limiter())  # type: ignore[arg-type]
    usage = NS(input_tokens=1000, output_tokens=100)
    reply = NS(content=[NS(type="text", text="Hello")], usage=usage, stop_reason="end_turn")
    seen: list[dict[str, Any]] = []
    messages = provider.client.messages
    monkeypatch.setattr(messages, "create", _checked(messages.create, reply, seen))
    result = await provider.complete(HELLO, model="claude-haiku-5-5", max_tokens=50)
    assert (result.text, result.usage.cost_usd) == ("Hello", 0.00015)
    assert seen[0]["max_tokens"] == 50 + THINKING_ROOM
    assert seen[0]["system"] == "Be brief."

    reply.stop_reason, reply.content = "refusal", []
    with pytest.raises(UpstreamError) as refused:
        await provider.complete(HELLO, model="claude-haiku-5-5")
    assert refused.value.code == "LLM_REFUSED"


async def test_claude_stream_fits_the_installed_sdk(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = AnthropicProvider(api_key="k", limiter=_Limiter())  # type: ignore[arg-type]
    signature = inspect.signature(provider.client.messages.stream)

    class Stream:
        async def __aenter__(self) -> "Stream":
            return self

        async def __aexit__(self, *_: Any) -> None: ...

        @property
        async def text_stream(self) -> Any:
            for word in ("Hel", "lo"):
                yield word

        async def get_final_message(self) -> Any:
            return NS(usage=NS(input_tokens=10, output_tokens=2), stop_reason="end_turn")

    def stream(**kwargs: Any) -> Stream:
        signature.bind(**kwargs)
        return Stream()

    monkeypatch.setattr(provider.client.messages, "stream", stream)
    deltas = [d async for d in provider.stream(HELLO, model="claude-sonnet-5-6")]
    assert "".join(d.text for d in deltas) == "Hello"
    assert deltas[-1].usage is not None and deltas[-1].usage.total_tokens == 12


@pytest.mark.parametrize(
    ("provider_name", "model", "expected"),
    [
        (
            "openai",
            "gpt-6-luna",
            {"max_completion_tokens": 100 + THINKING_ROOM, "reasoning_effort": "low"},
        ),
        (
            "openai",
            "gemini-3.8-flash",
            {"max_tokens": 100 + THINKING_ROOM, "reasoning_effort": "low"},
        ),
        ("openai", "openai/gpt-oss-20b", {"max_tokens": 1100, "reasoning_effort": "low"}),
        ("openai", "gpt-4o-mini", {"max_tokens": 100}),
        ("ollama", "repogpt-qwen3.5", {"max_tokens": 100, "reasoning_effort": "none"}),
        ("ollama", "gpt-oss:20b", {"max_tokens": 1100, "reasoning_effort": "low"}),
    ],
)
async def test_openai_style_limits(
    monkeypatch: pytest.MonkeyPatch, provider_name: str, model: str, expected: dict[str, Any]
) -> None:
    provider = OpenAICompatibleProvider(
        name=provider_name,
        api_key="k",
        base_url="http://localhost:1",
        limiter=_Limiter(),  # type: ignore[arg-type]
    )
    # Gemini reports 5 visible tokens; the other 95 were thinking and are billed too.
    usage = NS(prompt_tokens=10, completion_tokens=5, total_tokens=110)
    reply = NS(choices=[NS(message=NS(content="Hi"), finish_reason="stop")], usage=usage)
    seen: list[dict[str, Any]] = []
    completions = provider.client.chat.completions
    monkeypatch.setattr(completions, "create", _checked(completions.create, reply, seen))
    result = await provider.complete(HELLO, model=model, max_tokens=100, temperature=0.2)
    sent = {k: v for k, v in seen[0].items() if k not in ("model", "messages")}
    if "max_tokens" in expected:
        expected = {**expected, "temperature": 0.2}
    assert sent == expected
    assert result.usage.completion_tokens == 100


@pytest.mark.parametrize(("name", "form"), [("ollama", "json_schema"), ("groq", "json_object")])
async def test_only_ollama_gets_the_exact_answer_form(
    monkeypatch: pytest.MonkeyPatch, name: str, form: str
) -> None:
    provider = OpenAICompatibleProvider(
        name=name,
        base_url="http://localhost:1",
        limiter=_Limiter(),  # type: ignore[arg-type]
    )
    content = '{"name": "a", "count": 1}'
    reply = NS(choices=[NS(message=NS(content=content), finish_reason="stop")], usage=None)
    seen: list[dict[str, Any]] = []
    completions = provider.client.chat.completions
    monkeypatch.setattr(completions, "create", _checked(completions.create, reply, seen))
    result = await provider.complete(HELLO, model="m", response_schema=SampleSchema)
    assert result.parsed == SampleSchema(name="a", count=1)
    sent = seen[0]["response_format"]
    assert sent["type"] == form
    if form == "json_schema":
        assert sent["json_schema"]["schema"]["required"] == ["name", "count"]
