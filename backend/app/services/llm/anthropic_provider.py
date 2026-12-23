from __future__ import annotations

import time
from collections.abc import AsyncIterator
from typing import Any

import structlog
from anthropic import AsyncAnthropic
from pydantic import BaseModel

from app.core.errors import UpstreamError
from app.core.metrics import record_llm_call
from app.services.llm.base import THINKING_ROOM, ChatMessage, LLMDelta, LLMResult, LLMUsage
from app.services.llm.clients import track
from app.services.llm.limiter import LLMLimiter
from app.services.llm.pricing import calculate_cost
from app.services.llm.retry import retry_transient, stream_with_retry
from app.services.llm.structured import make_repair_message, parse_structured_response

logger = structlog.get_logger(__name__)


def _check_refusal(stop_reason: str | None) -> None:
    """A declined request comes back as a normal reply without text; say so instead."""
    if stop_reason == "refusal":
        raise UpstreamError(
            message="The AI model declined to answer this. Try wording it differently.",
            code="LLM_REFUSED",
        )


class AnthropicProvider:
    """Official Anthropic SDK provider implementation (§9.7).

    ``temperature`` is part of the shared interface but is not sent: the API no longer takes it.
    """

    name: str = "anthropic"

    def __init__(
        self,
        api_key: str,
        limiter: LLMLimiter | None = None,
        pricing_json: str | None = None,
        timeout_seconds: float = 90.0,
    ) -> None:
        self.client = track(
            AsyncAnthropic(api_key=api_key, timeout=timeout_seconds, max_retries=0)
        )  # retries: app.services.llm.retry
        self.limiter = limiter or LLMLimiter(provider="anthropic")
        self.pricing_json = pricing_json

    @retry_transient
    async def complete(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        max_tokens: int = 1500,
        temperature: float = 0.1,
        response_schema: type[BaseModel] | None = None,
        timeout: float | None = None,
    ) -> LLMResult:
        _ = temperature
        system_content, user_messages = self._format_messages(messages)

        current_messages = list(user_messages)
        attempts = 0
        last_error = ""

        while attempts < 3:
            attempts += 1
            start_time = time.perf_counter()

            async with self.limiter.acquire():
                kwargs: dict[str, Any] = {
                    "model": model,
                    "max_tokens": max_tokens + THINKING_ROOM,
                    "messages": current_messages,
                }
                if system_content:
                    kwargs["system"] = system_content
                if timeout:
                    kwargs["timeout"] = timeout

                response = await self.client.messages.create(**kwargs)
            _check_refusal(response.stop_reason)

            latency = round((time.perf_counter() - start_time) * 1000, 2)
            content_text = ""
            for block in response.content:
                if block.type == "text":
                    content_text += block.text

            prompt_tokens = response.usage.input_tokens
            completion_tokens = response.usage.output_tokens
            cost = calculate_cost(
                model=model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                pricing_override_json=self.pricing_json,
            )
            usage = LLMUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens,
                cost_usd=cost,
            )
            record_llm_call("anthropic", latency, prompt_tokens, completion_tokens)

            if response_schema is None:
                return LLMResult(
                    text=content_text,
                    parsed=None,
                    usage=usage,
                    model=model,
                    finish_reason=response.stop_reason or "stop",
                    latency_ms=latency,
                )

            # Validate structured output
            parsed, error_msg = parse_structured_response(content_text, response_schema)
            if parsed is not None:
                return LLMResult(
                    text=content_text,
                    parsed=parsed,
                    usage=usage,
                    model=model,
                    finish_reason=response.stop_reason or "stop",
                    latency_ms=latency,
                )

            last_error = error_msg or "Failed to parse schema."
            if attempts < 3:
                # Add repair message and retry
                current_messages.append(
                    {"role": "assistant", "content": content_text or "(empty reply)"}
                )
                current_messages.append(
                    {"role": "user", "content": make_repair_message(last_error, response_schema)}
                )

        schema_name = response_schema.__name__ if response_schema else "schema"
        raise ValueError(
            f"Failed to produce structured output matching {schema_name}: {last_error}"
        )

    def stream(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        max_tokens: int = 1500,
        temperature: float = 0.1,
        timeout: float | None = None,
    ) -> AsyncIterator[LLMDelta]:
        """Stream the completion, retrying transient errors until the first token (§9.7)."""
        _ = temperature
        return stream_with_retry(
            lambda: self._stream_once(
                messages,
                model=model,
                max_tokens=max_tokens,
                timeout=timeout,
            ),
            provider="anthropic",
        )

    async def _stream_once(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        max_tokens: int,
        timeout: float | None,
    ) -> AsyncIterator[LLMDelta]:
        system_content, user_messages = self._format_messages(messages)

        async with self.limiter.acquire():
            kwargs: dict[str, Any] = {
                "model": model,
                "max_tokens": max_tokens + THINKING_ROOM,
                "messages": user_messages,
            }
            if system_content:
                kwargs["system"] = system_content
            if timeout:
                kwargs["timeout"] = timeout

            async with self.client.messages.stream(**kwargs) as stream:
                async for text in stream.text_stream:
                    yield LLMDelta(text=text)

                final_msg = await stream.get_final_message()
                _check_refusal(final_msg.stop_reason)
                prompt_tokens = final_msg.usage.input_tokens
                completion_tokens = final_msg.usage.output_tokens
                cost = calculate_cost(
                    model=model,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    pricing_override_json=self.pricing_json,
                )
                usage = LLMUsage(
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=prompt_tokens + completion_tokens,
                    cost_usd=cost,
                )
                yield LLMDelta(text="", usage=usage, finish_reason=final_msg.stop_reason or "stop")

    def _format_messages(self, messages: list[ChatMessage]) -> tuple[str, list[dict[str, str]]]:
        system_parts: list[str] = []
        user_msgs: list[dict[str, str]] = []

        for m in messages:
            if m.role == "system":
                system_parts.append(m.content)
            else:
                user_msgs.append({"role": m.role, "content": m.content})

        return "\n\n".join(system_parts), user_msgs
