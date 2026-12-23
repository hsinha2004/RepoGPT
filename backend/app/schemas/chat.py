from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from app.schemas.retrieval import RetrievalStrategy, RouteResult
from app.services.chat.citations import ValidCitation
from app.services.chat.confidence import ConfidenceResult
from app.services.llm.base import LLMUsage


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=100)
    # Other repositories every question of this conversation also searches.
    extra_repo_ids: list[str] = Field(default_factory=list, max_length=4)


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=100)


class ConversationResponse(BaseModel):
    id: str
    repo_id: str
    user_id: str
    title: str
    extra_repo_ids: list[str] = Field(default_factory=list)
    share_token: str | None = None  # set while a read-only link exists
    message_count: int = 0
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(BaseModel):
    items: list[ConversationResponse]


class SendMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    strategy: RetrievalStrategy = "auto"
    # Answer the question of this message again, in place. ``content`` is ignored then.
    regenerate_of: str | None = None
    # Search only these files and folders of the conversation's repository.
    paths: list[Annotated[str, Field(min_length=1, max_length=1000)]] = Field(
        default_factory=list, max_length=20
    )


class FeedbackRequest(BaseModel):
    rating: Literal["up", "down"]
    comment: str | None = Field(default=None, max_length=1000)
    # Only with "down": where the right answer is. Makes the question part of the benchmark.
    expected_files: list[Annotated[str, Field(min_length=1, max_length=1000)]] = Field(
        default_factory=list, max_length=5
    )


class FeedbackResponse(BaseModel):
    rating: Literal["up", "down"]
    comment: str | None = None
    expected_files: list[str] = Field(default_factory=list)
    at: datetime


class MessageResponse(BaseModel):
    id: str
    conversation_id: str
    user_id: str
    role: Literal["user", "assistant"]
    content: str
    status: Literal["streaming", "complete", "stopped", "error"] = "complete"
    paths: list[str] = Field(default_factory=list)
    route: RouteResult | None = None
    sources: list[dict[str, Any]] = Field(default_factory=list)
    citations: list[ValidCitation] = Field(default_factory=list)
    confidence: ConfidenceResult | None = None
    usage: LLMUsage | None = None
    latency_ms: dict[str, float] = Field(default_factory=dict)
    trace: dict[str, Any] = Field(default_factory=dict)
    cached: bool = False
    feedback: FeedbackResponse | None = None
    created_at: datetime


class ConversationDetailResponse(BaseModel):
    conversation: ConversationResponse
    messages: list[MessageResponse]


class ShareResponse(BaseModel):
    share_token: str


class SharedMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    citations: list[ValidCitation] = Field(default_factory=list)
    created_at: datetime


class SharedConversationResponse(BaseModel):
    """What anyone with the link sees: no names, ids, scores or source snippets."""

    title: str
    repo_name: str
    messages: list[SharedMessage]


class ExportResponse(BaseModel):
    markdown: str
    filename: str
