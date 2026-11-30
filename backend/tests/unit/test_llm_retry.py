"""LLM retry policy (§9.7): retry transient errors only; streams only before the first token."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest

from app.services.llm import retry as llm_retry
from app.services.llm.base import LLMDelta


class StatusError(Exception):
    def __init__(self, status_code: int) -> None:
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


class RateLimitError(Exception):
    pass


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (StatusError(503), True),
        (StatusError(500), True),
        (StatusError(429), True),
        (RateLimitError(), True),
        (StatusError(400), False),
        (StatusError(401), False),
        (ValueError("bad"), False),
    ],
)
def test_only_transient_errors_are_retryable(exc: Exception, expected: bool) -> None:
    assert llm_retry.is_retryable(exc) is expected


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    async def instant(_seconds: float) -> None:
        return None

    monkeypatch.setattr(llm_retry.asyncio, "sleep", instant)


@pytest.mark.asyncio
async def test_stream_reopens_after_a_503_before_any_token() -> None:
    attempts = 0

    async def open_stream() -> AsyncIterator[LLMDelta]:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise StatusError(503)
        yield LLMDelta(text="hello")

    out = [d.text async for d in llm_retry.stream_with_retry(open_stream, provider="test")]
    assert out == ["hello"] and attempts == 2


@pytest.mark.asyncio
async def test_stream_never_retries_after_tokens_were_sent() -> None:
    attempts = 0

    async def open_stream() -> AsyncIterator[LLMDelta]:
        nonlocal attempts
        attempts += 1
        yield LLMDelta(text="partial")
        raise StatusError(503)

    received: list[str] = []
    with pytest.raises(StatusError):
        async for d in llm_retry.stream_with_retry(open_stream, provider="test"):
            received.append(d.text)
    assert received == ["partial"] and attempts == 1


@pytest.mark.asyncio
async def test_stream_gives_up_after_max_attempts_and_fails_fast_on_400() -> None:
    calls = {"503": 0, "400": 0}

    def opener(status: int):
        async def open_stream() -> AsyncIterator[LLMDelta]:
            calls[str(status)] += 1
            raise StatusError(status)
            yield LLMDelta()  # pragma: no cover

        return open_stream

    with pytest.raises(StatusError):
        async for _ in llm_retry.stream_with_retry(opener(503), provider="test"):
            pass
    with pytest.raises(StatusError):
        async for _ in llm_retry.stream_with_retry(opener(400), provider="test"):
            pass
    assert calls == {"503": llm_retry.MAX_ATTEMPTS, "400": 1}


def test_user_facing_messages_for_provider_failures() -> None:
    assert llm_retry.describe_llm_error(StatusError(503))[0] == "LLM_UNAVAILABLE"  # type: ignore[index]
    assert llm_retry.describe_llm_error(StatusError(429))[0] == "LLM_RATE_LIMITED"  # type: ignore[index]
    assert llm_retry.describe_llm_error(StatusError(401))[0] == "LLM_AUTH_FAILED"  # type: ignore[index]
    assert llm_retry.describe_llm_error(ValueError("x")) is None
