from __future__ import annotations

import asyncio
import contextlib
import json
import time
from collections.abc import AsyncIterator
from typing import Any

import structlog

from app.agents.qa_graph import QAGraphRunner
from app.agents.state import QAState
from app.core.config import Settings
from app.core.errors import NotFoundError, QuotaExceededError
from app.core.quotas import check_and_consume_quota
from app.db.redis import get_redis
from app.db.repositories.conversations import ConversationRepository
from app.db.repositories.messages import MessageRepository
from app.db.repositories.repos import RepositoryRepository
from app.services.chat.cache import AnswerCache, build_answer_cache_key
from app.services.llm.base import LLMProvider
from app.services.llm.factory import get_llm_provider
from app.services.llm.prompts.templates import PROMPT_VERSION
from app.services.llm.retry import describe_llm_error
from app.services.retrieval.embedding_model import repo_embedding_model
from app.services.retrieval.service import RetrievalService

logger = structlog.get_logger(__name__)


def _redis_or_none() -> Any:
    """Shared Redis client when initialised (API process); None disables answer caching."""
    try:
        return get_redis()
    except Exception:
        return None


class ChatService:
    """Manages conversations, message history, answer caching, and SSE streaming (§9.8, §9.9)."""

    def __init__(
        self,
        settings: Settings,
        conversation_repo: ConversationRepository | None = None,
        message_repo: MessageRepository | None = None,
        repo_repo: RepositoryRepository | None = None,
        retrieval_service: RetrievalService | None = None,
        llm_provider: LLMProvider | None = None,
        answer_cache: AnswerCache | None = None,
    ) -> None:
        self.settings = settings
        self.conv_repo = conversation_repo or ConversationRepository()
        self.msg_repo = message_repo or MessageRepository()
        self.repo_repo = repo_repo or RepositoryRepository()
        self.retrieval = retrieval_service or RetrievalService(
            settings, repo_repository=self.repo_repo
        )
        self.llm = llm_provider or get_llm_provider(settings)
        self.cache = answer_cache or AnswerCache(
            _redis_or_none(), ttl_seconds=settings.ANSWER_CACHE_TTL_SECONDS
        )
        self.qa_runner = QAGraphRunner(settings, self.retrieval, self.llm)

    async def stream_message(
        self,
        conversation_id: str,
        user_id: str,
        content: str,
        strategy: str = "auto",
        regenerate_of: str | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Executes QA agentic workflow and yields SSE events according to the protocol (§9.8)."""
        conv = await self.conv_repo.get_by_id(conversation_id)
        if not conv or conv["user_id"] != user_id:
            yield {
                "event": "error",
                "data": json.dumps({"code": "NOT_FOUND", "message": "Conversation not found."}),
            }
            return

        repo_id = conv["repo_id"]
        repo = await self.repo_repo.get_by_id(repo_id)
        if not repo:
            yield {
                "event": "error",
                "data": json.dumps({"code": "NOT_FOUND", "message": "Repository not found."}),
            }
            return

        commit_sha = repo.get("commit_sha", "main")
        embedding_model = repo_embedding_model(repo, self.settings)
        repo_full_name = (
            repo.get("display_name") or repo.get("source", {}).get("name") or "repository"
        )
        languages_dict = repo.get("stats", {}).get("languages", {})
        languages_str = ", ".join(languages_dict.keys()) if languages_dict else "code"

        # 1. Persist user message
        user_msg = await self.msg_repo.create(
            conversation_id=conversation_id,
            user_id=user_id,
            role="user",
            content=content,
        )
        await self.conv_repo.increment_message_count(conversation_id, 1)

        # Auto-update conversation title on first message
        if conv.get("message_count", 0) == 0 and (
            not conv.get("title") or conv["title"] == "New Conversation"
        ):
            first_title = content.strip().replace("\n", " ")[:60]
            await self.conv_repo.update_title(conversation_id, first_title)

        # 2. Emit meta event
        # Pre-create assistant placeholder doc to obtain message_id
        asst_msg = await self.msg_repo.create(
            conversation_id=conversation_id,
            user_id=user_id,
            role="assistant",
            content="",
            status="streaming",
        )
        asst_msg_id = str(asst_msg["_id"])

        yield {
            "event": "meta",
            "data": json.dumps(
                {
                    "message_id": asst_msg_id,
                    "conversation_id": conversation_id,
                    "user_message_id": str(user_msg["_id"]),
                }
            ),
        }

        # 3. Check answer cache if first turn and not regenerate
        is_first_turn = conv.get("message_count", 0) <= 1 and not regenerate_of
        cache_key = build_answer_cache_key(
            repo_id=repo_id,
            commit_sha=commit_sha,
            embedding_model=embedding_model,
            strategy=strategy,
            prompt_version=PROMPT_VERSION,
            question=content,
            llm_model=f"{self.llm.name}:{self.qa_runner.primary_model}",
        )

        if is_first_turn:
            cached_data = await self.cache.get(cache_key)
            if cached_data:
                # Replay cached answer sequence
                yield {
                    "event": "status",
                    "data": json.dumps({"stage": "routing", "detail": "Cached answer found"}),
                }
                yield {"event": "route", "data": json.dumps(cached_data.get("route", {}))}
                yield {"event": "sources", "data": json.dumps(cached_data.get("sources", []))}
                # Stream cached answer in chunks
                cached_text = cached_data.get("text", "")
                words = cached_text.split(" ")
                for i, w in enumerate(words):
                    token_text = w if i == len(words) - 1 else w + " "
                    yield {"event": "token", "data": json.dumps({"text": token_text})}
                    await asyncio.sleep(0.005)

                yield {"event": "citations", "data": json.dumps(cached_data.get("citations", {}))}
                yield {"event": "confidence", "data": json.dumps(cached_data.get("confidence", {}))}
                yield {
                    "event": "done",
                    "data": json.dumps(
                        {
                            "usage": cached_data.get("usage", {}),
                            "latency_ms": cached_data.get("latency_ms", {"total": 5.0}),
                            "cached": True,
                        }
                    ),
                }

                # Update assistant message
                await self.msg_repo.save_assistant_result(
                    asst_msg_id,
                    cached_text,
                    route=cached_data.get("route"),
                    sources=cached_data.get("sources", []),
                    citations=(cached_data.get("citations") or {}).get("valid", []),
                    confidence=cached_data.get("confidence"),
                    usage=cached_data.get("usage"),
                    latency_ms=cached_data.get("latency_ms", {}),
                    trace=None,
                    cached=True,
                )
                await self.conv_repo.increment_message_count(conversation_id, 1)
                return

        # 4. Fetch recent conversation history
        past_msgs = await self.msg_repo.list_by_conversation(conversation_id, limit=8)
        history: list[dict[str, str]] = []
        for pm in past_msgs:
            if str(pm["_id"]) not in (str(user_msg["_id"]), asst_msg_id) and pm.get("content"):
                history.append({"role": pm["role"], "content": pm["content"]})

        # 5. Run the QA graph, forwarding live events (status, route, sources, token) as they
        # happen; citations, confidence and done follow from the final state (§9.8).
        t_start = time.perf_counter()
        initial_state: QAState = {
            "repo_id": repo_id,
            "commit_sha": commit_sha,
            "embedding_model": embedding_model,
            "user_id": user_id,
            "repo_full_name": repo_full_name,
            "languages": languages_str,
            "question": content,
            "history": history,
            "strategy_override": strategy if strategy != "auto" else None,
            "attempt": 1,
            "timings": {},
        }

        partial: list[str] = []
        first_token_ms: float | None = None
        try:
            final_state: QAState = initial_state
            route_dict: dict[str, Any] = {}
            sources_list: list[dict[str, Any]] = []
            async for event, data in self.qa_runner.stream(initial_state):
                if event == "final":
                    final_state = data
                    continue
                if event == "token":
                    if first_token_ms is None:
                        first_token_ms = round((time.perf_counter() - t_start) * 1000, 2)
                    partial.append(data.get("text", ""))
                elif event == "route":
                    route_dict = data
                elif event == "sources":
                    sources_list = data
                yield {"event": event, "data": json.dumps(data)}

            full_text = final_state.get("cleaned_answer") or final_state.get("answer", "")

            valid_citations: list[dict[str, Any]] = final_state.get("citations", [])
            citations_data = {
                "valid": valid_citations,
                "removed": final_state.get("removed_citations", []),
            }
            # The verified text replaces the streamed one: verification may add or drop [S#] tags.
            yield {"event": "citations", "data": json.dumps({**citations_data, "text": full_text})}

            conf_data = final_state.get("confidence", {})
            yield {"event": "confidence", "data": json.dumps(conf_data)}

            latency_ms = dict(final_state.get("timings", {}))
            if first_token_ms is not None:
                latency_ms["first_token"] = first_token_ms
            latency_ms["total"] = round((time.perf_counter() - t_start) * 1000, 2)
            usage_data = final_state.get("usage", {})
            yield {
                "event": "done",
                "data": json.dumps(
                    {"usage": usage_data, "latency_ms": latency_ms, "cached": False}
                ),
            }

            # Persist the complete answer, including evidence, for reloads and live metrics
            await self.msg_repo.save_assistant_result(
                asst_msg_id,
                full_text,
                route=route_dict,
                sources=sources_list,
                citations=valid_citations,
                confidence=conf_data,
                usage=usage_data,
                latency_ms=latency_ms,
                trace=final_state.get("trace"),
                cached=False,
            )
            await self.conv_repo.increment_message_count(conversation_id, 1)

            tokens_used = int((usage_data or {}).get("total_tokens") or 0)
            if tokens_used:
                # Counted after the fact; an answer that crosses the limit is still delivered and
                # the next question is refused by ensure_quota_left.
                with contextlib.suppress(QuotaExceededError):
                    await check_and_consume_quota(user_id, "tokens", amount=tokens_used)

            # Populate answer cache for first-turn questions
            if is_first_turn:
                to_cache = {
                    "text": full_text,
                    "route": route_dict,
                    "sources": sources_list,
                    "citations": citations_data,
                    "confidence": conf_data,
                    "usage": usage_data,
                    "latency_ms": latency_ms,
                }
                await self.cache.set(cache_key, to_cache)

        except asyncio.CancelledError:
            # Client pressed Stop or disconnected: keep what was generated so far (§9.8).
            logger.info("sse_client_disconnected", conversation_id=conversation_id)
            await asyncio.shield(
                self.msg_repo.update_status(asst_msg_id, "stopped", content="".join(partial))
            )
            raise
        except Exception as exc:
            logger.exception("qa_workflow_failed", conversation_id=conversation_id)
            code, message = describe_llm_error(exc) or (
                "GENERATION_FAILED",
                "The answer could not be generated. Please try again.",
            )
            yield {"event": "error", "data": json.dumps({"code": code, "message": message})}
            await self.msg_repo.update_status(asst_msg_id, "error", content="".join(partial))

    async def export_markdown(self, conversation_id: str, user_id: str) -> tuple[str, str]:
        """Exports full conversation as clean Markdown format with citations (§9.9)."""
        conv = await self.conv_repo.get_by_id(conversation_id)
        if not conv or conv["user_id"] != user_id:
            raise NotFoundError("Conversation not found.")

        repo = await self.repo_repo.get_by_id(conv["repo_id"])
        repo_name = repo.get("display_name") if repo else "Repository"

        messages = await self.msg_repo.list_by_conversation(conversation_id)

        lines: list[str] = [
            f"# Conversation: {conv.get('title', 'RepoGPT Chat')}",
            f"**Repository:** {repo_name}  ",
            f"**Exported:** {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime())}  \n",
            "---",
        ]

        for m in messages:
            role_header = "### You" if m["role"] == "user" else "### RepoGPT"
            lines.append(f"\n{role_header}\n")
            lines.append(m.get("content", ""))

            # If assistant with citations, append citation references
            citations = m.get("citations", [])
            if citations:
                lines.append("\n**Sources Cited:**")
                for c in citations:
                    s_id = c.get("source_id", "S#")
                    path = c.get("path", "")
                    start = c.get("start_line", 1)
                    end = c.get("end_line", 1)
                    lines.append(f"- `[{s_id}]` `{path}:{start}-{end}`")

            lines.append("\n---")

        md_content = "\n".join(lines)
        clean_title = (
            "".join(c for c in conv.get("title", "chat") if c.isalnum() or c in "-_ ")
            .strip()
            .replace(" ", "_")
        )
        filename = f"{clean_title or 'repogpt_chat'}.md"
        return md_content, filename
