from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, status

from app.core.deps import get_current_user
from app.core.errors import NotFoundError, ValidationFailedError
from app.db.repositories.benchmarks import BenchmarkRepository
from app.db.repositories.conversations import ConversationRepository
from app.db.repositories.files import FileRepository
from app.db.repositories.messages import MessageRepository
from app.db.repositories.repos import RepositoryRepository
from app.schemas.chat import FeedbackRequest, FeedbackResponse

router = APIRouter(prefix="/messages", tags=["chat"])


def get_message_repository() -> MessageRepository:
    return MessageRepository()


async def _update_benchmark(msg: dict[str, Any], payload: FeedbackRequest) -> None:
    """A bad answer plus the right files is a benchmark question; a good rating takes it out."""
    if msg["role"] != "assistant":
        return
    conversation = await ConversationRepository().get_by_id(msg["conversation_id"])
    if not conversation:
        return
    repo_id, message_id = str(conversation["repo_id"]), str(msg["_id"])
    expected = list(dict.fromkeys(payload.expected_files)) if payload.rating == "down" else []
    if not expected:
        await BenchmarkRepository().remove_feedback_question(repo_id, message_id)
        return

    known = {f["path"] for f in await FileRepository().list_paths(repo_id)}
    if unknown := [p for p in expected if p not in known]:
        raise ValidationFailedError(f"Not a file of this repository: {unknown[0]}")
    messages = await MessageRepository().list_by_conversation(msg["conversation_id"])
    before = messages[: next(i for i, m in enumerate(messages) if m["_id"] == msg["_id"])]
    asked = next((m for m in reversed(before) if m["role"] == "user"), None)
    repo = await RepositoryRepository().get_by_id(repo_id)
    if asked and repo:
        await BenchmarkRepository().add_feedback_question(
            repo_id,
            repo.get("display_name", ""),
            msg["user_id"],
            {
                "id": message_id,
                "question": asked["content"],
                "category": "feedback",
                "expected_files": expected,
            },
        )


@router.post(
    "/{message_id}/feedback",
    response_model=FeedbackResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit user feedback on assistant message (§9.9, §12)",
)
async def submit_message_feedback(
    message_id: str,
    payload: FeedbackRequest,
    user: dict[str, Any] = Depends(get_current_user),
    msg_repo: MessageRepository = Depends(get_message_repository),
) -> FeedbackResponse:
    user_id = str(user["_id"])
    msg = await msg_repo.get_by_id(message_id)
    if not msg or msg["user_id"] != user_id:
        raise NotFoundError("Message not found.")

    await _update_benchmark(msg, payload)
    await msg_repo.update_feedback(
        message_id=message_id,
        rating=payload.rating,
        comment=payload.comment,
        expected_files=payload.expected_files if payload.rating == "down" else [],
    )

    updated = await msg_repo.get_by_id(message_id)
    if not updated or not updated.get("feedback"):
        raise NotFoundError("Message not found.")

    fb = updated["feedback"]
    return FeedbackResponse(
        rating=fb["rating"],
        comment=fb.get("comment"),
        expected_files=fb.get("expected_files") or [],
        at=fb["at"],
    )
