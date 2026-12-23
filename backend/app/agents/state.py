from __future__ import annotations

from typing import Any, TypedDict

from app.schemas.retrieval import RetrievedChunk
from app.services.retrieval.candidates import SearchTarget


class QAState(TypedDict, total=False):
    """Execution state for the LangGraph QA Agentic Workflow (§9.3)."""

    repo_id: str
    commit_sha: str
    embedding_model: str
    user_id: str
    repo_full_name: str
    languages: str
    question: str
    standalone_question: str
    history: list[dict[str, str]]
    strategy_override: str | None
    stream_tokens: bool
    paths: list[str] | None  # only these files; None = the whole repository
    extra_targets: list[SearchTarget]  # other repositories the question is about

    # Routing
    route: dict[str, Any]
    queries: list[str]

    # Retrieval & Reranking
    candidates: list[RetrievedChunk]
    warnings: list[str]
    context: str
    sources_map: dict[str, dict[str, Any]]
    attempt: int
    insufficient: bool

    # Generation & Verification
    answer: str
    cleaned_answer: str
    citations: list[dict[str, Any]]
    removed_citations: list[str]
    confidence: dict[str, Any]
    usage: dict[str, Any]
    timings: dict[str, float]
    trace: dict[str, Any]
    events: list[dict[str, Any]]
