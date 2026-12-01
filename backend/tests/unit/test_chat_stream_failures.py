"""What the chat stream saves when the AI fails mid-answer or the user presses Stop."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.config import get_settings
from app.services.chat.service import ChatService


class _Runner:
    """Stands in for the QA graph: sends one token, then fails with ``exc``."""

    primary_model = "test-model"

    def __init__(self, exc: BaseException) -> None:
        self.exc = exc

    async def stream(self, _state: Any) -> AsyncIterator[tuple[str, Any]]:
        yield "token", {"text": "Partial answer"}
        raise self.exc


def _service(exc: BaseException) -> tuple[ChatService, AsyncMock]:
    conv = AsyncMock()
    conv.get_by_id.return_value = {
        "_id": "c1",
        "user_id": "u1",
        "repo_id": "r1",
        "message_count": 0,
    }
    repos = AsyncMock()
    repos.get_by_id.return_value = {"_id": "r1", "display_name": "Demo", "commit_sha": "abc"}
    msgs = AsyncMock()
    msgs.create.side_effect = [{"_id": "m-user"}, {"_id": "m-asst"}]
    msgs.list_by_conversation.return_value = []
    cache = AsyncMock()
    cache.get.return_value = None
    llm = MagicMock()
    llm.name = "fake"
    svc = ChatService(
        get_settings(),
        conversation_repo=conv,
        message_repo=msgs,
        repo_repo=repos,
        retrieval_service=MagicMock(),
        llm_provider=llm,
        answer_cache=cache,
    )
    svc.qa_runner = _Runner(exc)  # type: ignore[assignment]
    return svc, msgs


@pytest.mark.asyncio
async def test_an_ai_failure_tells_the_user_and_keeps_the_partial_answer() -> None:
    svc, msgs = _service(RuntimeError("model crashed"))
    events = [e async for e in svc.stream_message("c1", "u1", "How does login work?")]

    error = [json.loads(e["data"]) for e in events if e["event"] == "error"]
    assert error and error[0]["code"] == "GENERATION_FAILED"
    assert "model crashed" not in error[0]["message"]  # internals are not shown to the user
    msgs.update_status.assert_awaited_with("m-asst", "error", content="Partial answer")


@pytest.mark.asyncio
async def test_stop_keeps_what_was_written_so_far() -> None:
    svc, msgs = _service(asyncio.CancelledError())
    with pytest.raises(asyncio.CancelledError):
        async for _ in svc.stream_message("c1", "u1", "How does login work?"):
            pass
    msgs.update_status.assert_awaited_with("m-asst", "stopped", content="Partial answer")
