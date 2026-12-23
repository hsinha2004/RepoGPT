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
from app.core.errors import AppError, NotFoundError, QuotaExceededError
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
from app.services.retrieval.candidates import SearchTarget, files_under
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

    async def _question_of(
        self, conversation_id: str, answer_id: str
    ) -> tuple[dict[str, Any], list[dict[str, Any]]] | None:
        """The question an answer belongs to and the messages before it, for "Regenerate"."""
        messages = await self.msg_repo.list_by_conversation(conversation_id)
        ids = [str(m["_id"]) for m in messages]
        if answer_id not in ids or messages[ids.index(answer_id)]["role"] != "assistant":
            return None
        before = messages[: ids.index(answer_id)]
        for i in range(len(before) - 1, -1, -1):
            if before[i]["role"] == "user":
                return before[i], before[:i]
        return None

    async def stream_message(
        self,
        conversation_id: str,
        user_id: str,
        content: str,
        strategy: str = "auto",
        regenerate_of: str | None = None,
        paths: list[str] | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Executes QA agentic workflow and yields SSE events according to the protocol (§9.8).

        ``regenerate_of`` answers the question of that message again; the old answer stays until
        the new one is complete. ``paths`` limits the search to those files and folders.
        """

        def event(name: str, data: Any) -> dict[str, Any]:
            return {"event": name, "data": json.dumps(data)}

        conv = await self.conv_repo.get_by_id(conversation_id)
        if not conv or conv["user_id"] != user_id:
            yield event("error", {"code": "NOT_FOUND", "message": "Conversation not found."})
            return

        repo_id = conv["repo_id"]
        repo = await self.repo_repo.get_by_id(repo_id)
        if not repo:
            yield event("error", {"code": "NOT_FOUND", "message": "Repository not found."})
            return

        question: dict[str, Any] | None = None
        if regenerate_of:
            found = await self._question_of(conversation_id, regenerate_of)
            if found is None:
                yield event("error", {"code": "NOT_FOUND", "message": "Message not found."})
                return
            question, past = found
            content, paths = question["content"], question.get("paths") or []
        else:
            past = await self.msg_repo.list_by_conversation(conversation_id, limit=6)
        history = [
            {"role": m["role"], "content": m["content"]} for m in past[-6:] if m.get("content")
        ]

        files: list[str] | None = None
        if paths:
            indexed = [f["path"] for f in await self.retrieval.file_repo.list_paths(repo_id)]
            files = files_under(indexed, paths)
            if not files:
                message = "None of the chosen files is in the index. Pick other files or sync."
                yield event("error", {"code": "NO_FILES", "message": message})
                return

        # Other repositories of this conversation. Chosen files are always files of the main one.
        repos = [repo]
        if not files:
            for other_id in conv.get("extra_repo_ids") or []:
                other = await self.repo_repo.get_by_id(other_id)
                if other and other.get("commit_sha"):
                    repos.append(other)
        targets = [
            SearchTarget(
                repo_id=str(r["_id"]),
                commit_sha=r.get("commit_sha") or "main",
                embedding_model=repo_embedding_model(r, self.settings),
                name=r.get("display_name") or r.get("source", {}).get("name") or "repository",
            )
            for r in repos
        ]
        languages = dict.fromkeys(
            language for r in repos for language in (r.get("stats") or {}).get("languages") or {}
        )

        # 1. Persist the question and a placeholder for the answer (its id goes to the client)
        if regenerate_of and question:
            user_msg_id, asst_msg_id = str(question["_id"]), regenerate_of
        else:
            user_msg = await self.msg_repo.create(
                conversation_id=conversation_id,
                user_id=user_id,
                role="user",
                content=content,
                paths=paths or [],
            )
            await self.conv_repo.increment_message_count(conversation_id, 1)
            if conv.get("message_count", 0) == 0 and (
                not conv.get("title") or conv["title"] == "New Conversation"
            ):
                first_title = content.strip().replace("\n", " ")[:60]
                await self.conv_repo.update_title(conversation_id, first_title)
            asst_msg = await self.msg_repo.create(
                conversation_id=conversation_id,
                user_id=user_id,
                role="assistant",
                content="",
                status="streaming",
            )
            user_msg_id, asst_msg_id = str(user_msg["_id"]), str(asst_msg["_id"])

        yield event(
            "meta",
            {
                "message_id": asst_msg_id,
                "conversation_id": conversation_id,
                "user_message_id": user_msg_id,
            },
        )

        async def save(answer: dict[str, Any], trace: dict[str, Any] | None, cached: bool) -> None:
            await self.msg_repo.save_assistant_result(
                asst_msg_id,
                answer["text"],
                route=answer.get("route"),
                sources=answer.get("sources") or [],
                citations=(answer.get("citations") or {}).get("valid", []),
                confidence=answer.get("confidence"),
                usage=answer.get("usage"),
                latency_ms=answer.get("latency_ms") or {},
                trace=trace,
                cached=cached,
            )
            if not regenerate_of:
                await self.conv_repo.increment_message_count(conversation_id, 1)

        # 2. A first question may have been answered before
        cache_key = build_answer_cache_key(
            repo_id="|".join(t.repo_id for t in targets),
            commit_sha="|".join(t.commit_sha for t in targets),
            embedding_model=targets[0].embedding_model,
            strategy=strategy,
            prompt_version=PROMPT_VERSION,
            question=content,
            llm_model=f"{self.llm.name}:{self.qa_runner.primary_model}",
            scope=f"{[str(r.get('last_indexed_at')) for r in repos]}:{sorted(paths or [])}",
        )
        cached_data = await self.cache.get(cache_key) if not (history or regenerate_of) else None
        if cached_data:
            await save(cached_data, None, cached=True)
            yield event("status", {"stage": "routing", "detail": "Cached answer found"})
            yield event("route", cached_data.get("route", {}))
            yield event("sources", cached_data.get("sources", []))
            words = cached_data.get("text", "").split(" ")
            for i, word in enumerate(words):
                yield event("token", {"text": word if i == len(words) - 1 else word + " "})
                await asyncio.sleep(0.005)
            yield event("citations", cached_data.get("citations", {}))
            yield event("confidence", cached_data.get("confidence", {}))
            yield event(
                "done",
                {
                    "usage": cached_data.get("usage", {}),
                    "latency_ms": cached_data.get("latency_ms", {}),
                    "cached": True,
                },
            )
            return

        # 3. Run the QA graph, forwarding live events (status, route, sources, token) as they
        # happen; citations, confidence and done follow from the final state (§9.8).
        t_start = time.perf_counter()
        initial_state: QAState = {
            "repo_id": targets[0].repo_id,
            "commit_sha": targets[0].commit_sha,
            "embedding_model": targets[0].embedding_model,
            "user_id": user_id,
            "repo_full_name": targets[0].name,
            "languages": ", ".join(languages) or "code",
            "question": content,
            "history": history,
            "strategy_override": strategy if strategy != "auto" else None,
            "paths": files,
            "extra_targets": targets[1:],
            "attempt": 1,
            "timings": {},
        }

        partial: list[str] = []
        first_token_ms: float | None = None
        saved = False
        try:
            final_state: QAState = initial_state
            answer: dict[str, Any] = {"route": {}, "sources": []}
            async for name, data in self.qa_runner.stream(initial_state):
                if name == "final":
                    final_state = data
                    continue
                if name == "token":
                    if first_token_ms is None:
                        first_token_ms = round((time.perf_counter() - t_start) * 1000, 2)
                    partial.append(data.get("text", ""))
                elif name in ("route", "sources"):
                    answer[name] = data
                yield event(name, data)

            latency_ms = dict(final_state.get("timings", {}))
            if first_token_ms is not None:
                latency_ms["first_token"] = first_token_ms
            latency_ms["total"] = round((time.perf_counter() - t_start) * 1000, 2)
            # The verified text replaces the streamed one: verification may add or drop [S#] tags.
            answer["text"] = final_state.get("cleaned_answer") or final_state.get("answer", "")
            answer["citations"] = {
                "valid": final_state.get("citations", []),
                "removed": final_state.get("removed_citations", []),
            }
            answer["confidence"] = final_state.get("confidence", {})
            answer["usage"] = final_state.get("usage", {})
            answer["latency_ms"] = latency_ms

            # Saved before the client hears "done": it reloads the conversation right after.
            trace = final_state.get("trace") or {}
            await save(answer, trace, cached=False)
            saved = True
            if tokens_used := int((answer["usage"] or {}).get("total_tokens") or 0):
                # Counted after the fact; an answer that crosses the limit is still delivered and
                # the next question is refused by ensure_quota_left.
                with contextlib.suppress(QuotaExceededError):
                    await check_and_consume_quota(user_id, "tokens", amount=tokens_used)
            if not history and not trace.get("warnings"):
                await self.cache.set(cache_key, answer)

            yield event("citations", {**answer["citations"], "text": answer["text"]})
            yield event("confidence", answer["confidence"])
            yield event(
                "done", {"usage": answer["usage"], "latency_ms": latency_ms, "cached": False}
            )
        except asyncio.CancelledError:
            # Client pressed Stop or disconnected: keep what was generated so far (§9.8).
            logger.info("sse_client_disconnected", conversation_id=conversation_id)
            if not saved and not regenerate_of:
                await asyncio.shield(
                    self.msg_repo.update_status(asst_msg_id, "stopped", content="".join(partial))
                )
            raise
        except Exception as exc:
            logger.exception("qa_workflow_failed", conversation_id=conversation_id)
            code, message = describe_llm_error(exc) or (
                (exc.code, exc.message)
                if isinstance(exc, AppError)
                else ("GENERATION_FAILED", "The answer could not be generated. Please try again.")
            )
            if not saved and not regenerate_of:
                await self.msg_repo.update_status(asst_msg_id, "error", content="".join(partial))
            yield event("error", {"code": code, "message": message})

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
