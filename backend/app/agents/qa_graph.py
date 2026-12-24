from __future__ import annotations

import time
from collections.abc import AsyncIterator
from typing import Any, cast

import structlog
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from app.agents.state import QAState
from app.core.config import Settings
from app.core.metrics import record_retrieval
from app.schemas.retrieval import RetrievalStrategy, RetrievedChunk, RouteResult
from app.services.chat.citations import verify_and_clean_citations
from app.services.chat.confidence import compute_confidence
from app.services.llm.base import ChatMessage, LLMProvider, LLMUsage
from app.services.llm.factory import get_llm_provider, resolve_model_name
from app.services.llm.prompts.templates import (
    CONTEXTUALIZE_SYSTEM_PROMPT,
    CONTEXTUALIZE_USER_PROMPT,
    GROUNDING_SYSTEM_PROMPT,
    QA_SYSTEM_PROMPT,
    QA_USER_PROMPT,
    REFORMULATE_SYSTEM_PROMPT,
    answer_notes,
)
from app.services.retrieval.call_tree import (
    CALL_TREE_INTENTS,
    CALL_TREE_TOKENS,
    add_call_tree,
)
from app.services.retrieval.candidates import (
    SearchTarget,
    add_graph_neighbours,
    arrange_for_intent,
    evidence_is_weak,
    find_candidates,
    rerank,
)
from app.services.retrieval.context_builder import ContextBuilder
from app.services.retrieval.router import route_query
from app.services.retrieval.service import RetrievalService

logger = structlog.get_logger(__name__)


class GroundingVerdict(BaseModel):
    """Grounding check output (GROUNDING_SYSTEM_PROMPT)."""

    verdict: str = "unsupported"


class Reformulation(BaseModel):
    """HyDE reformulation output (REFORMULATE_SYSTEM_PROMPT)."""

    search_queries: list[str] = Field(default_factory=list)
    hypothetical_snippet: str = ""


def emit(event: str, data: Any) -> None:
    """Send an SSE event to the client while the graph runs (§9.8).

    Inside ``graph.astream(stream_mode="custom")`` this reaches the chat stream; under
    ``ainvoke`` or when a node is called directly (tests, evaluation) it is a no-op.
    """
    try:
        writer = get_stream_writer()
    except RuntimeError:
        return
    writer({"event": event, "data": data})


def add_usage(so_far: dict[str, Any] | None, usage: LLMUsage) -> dict[str, Any]:
    """Tokens and cost of every AI call behind one answer; the cost is unknown if any part is."""
    total = LLMUsage(**(so_far or {"cost_usd": 0.0}))
    return LLMUsage(
        prompt_tokens=total.prompt_tokens + usage.prompt_tokens,
        completion_tokens=total.completion_tokens + usage.completion_tokens,
        total_tokens=total.total_tokens + usage.total_tokens,
        cost_usd=(
            None
            if total.cost_usd is None or usage.cost_usd is None
            else total.cost_usd + usage.cost_usd
        ),
    ).model_dump()


def format_sources(sources_map: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """The ``sources`` SSE payload: one entry per [S#] in the prompt, in citation order."""
    sources: list[dict[str, Any]] = []
    for s_id, s_data in sources_map.items():
        ranks = s_data.get("ranks") or {}
        sources.append(
            {
                "id": s_id,
                "repo_id": s_data.get("repo_id", ""),
                "path": s_data.get("path", ""),
                "start_line": s_data.get("start_line", 1),
                "end_line": s_data.get("end_line", 1),
                "symbol": s_data.get("symbol_name"),
                "language": s_data.get("language", ""),
                "chunk_type": s_data.get("chunk_type", "code"),
                "snippet": s_data.get("text", "")[:200],
                "scores": {
                    "bm25_rank": ranks.get("bm25"),
                    "vector_rank": ranks.get("vector"),
                    "symbol_rank": ranks.get("symbol"),
                    "rrf": s_data.get("score", 0.0),
                    "rerank": s_data.get("rerank_score"),
                },
            }
        )
    return sources


class QAGraphRunner:
    """Orchestrates the 9-node LangGraph question-answering workflow (§9.3)."""

    def __init__(
        self,
        settings: Settings,
        retrieval_service: RetrievalService,
        llm_provider: LLMProvider | None = None,
    ) -> None:
        self.settings = settings
        self.retrieval = retrieval_service
        self.llm = llm_provider or get_llm_provider(settings)
        self.primary_model = resolve_model_name(settings, fast=False)
        self.fast_model = resolve_model_name(settings, fast=True)
        self.context_builder = ContextBuilder(
            max_tokens=settings.CONTEXT_MAX_TOKENS, max_chunks=settings.CONTEXT_TOP_K
        )
        self.graph = self._build_graph()

    def _build_graph(self):
        builder = StateGraph(QAState)

        builder.add_node("contextualize", self.node_contextualize)
        builder.add_node("route", self.node_route)
        builder.add_node("retrieve", self.node_retrieve)
        builder.add_node("graph_expand", self.node_graph_expand)
        builder.add_node("rerank", self.node_rerank)
        builder.add_node("assess", self.node_assess)
        builder.add_node("reformulate", self.node_reformulate)
        builder.add_node("generate", self.node_generate)
        builder.add_node("verify", self.node_verify)
        builder.add_node("finalize", self.node_finalize)

        builder.add_edge(START, "contextualize")
        builder.add_edge("contextualize", "route")

        # Routing decision
        builder.add_conditional_edges(
            "route",
            self._route_decision,
            {
                "retrieve": "retrieve",
                "generate": "generate",
            },
        )

        builder.add_edge("retrieve", "graph_expand")
        builder.add_edge("graph_expand", "rerank")
        builder.add_edge("rerank", "assess")

        # Assessment decision (HyDE reformulate loop or proceed)
        builder.add_conditional_edges(
            "assess",
            self._assess_decision,
            {
                "reformulate": "reformulate",
                "generate": "generate",
            },
        )

        builder.add_edge("reformulate", "retrieve")
        builder.add_edge("generate", "verify")
        builder.add_edge("verify", "finalize")
        builder.add_edge("finalize", END)

        return builder.compile()

    # --- Conditional Edge Selectors ---

    def _route_decision(self, state: QAState) -> str:
        intent = state.get("route", {}).get("intent", "locate")
        if intent in ("out_of_scope", "general"):
            return "generate"
        return "retrieve"

    def _assess_decision(self, state: QAState) -> str:
        attempt = state.get("attempt", 1)
        max_attempts = self.settings.MAX_RETRIEVAL_ATTEMPTS
        is_insufficient = state.get("insufficient", False)

        if is_insufficient and attempt < max_attempts:
            return "reformulate"
        return "generate"

    # --- Graph Nodes ---

    async def node_contextualize(self, state: QAState) -> dict[str, Any]:
        """Node 1: Rewrites follow-up questions using conversation history."""
        t0 = time.perf_counter()
        question = state["question"]
        history = state.get("history", [])

        if not history:
            return {
                "standalone_question": question,
                "timings": {
                    **state.get("timings", {}),
                    "contextualize": round((time.perf_counter() - t0) * 1000, 2),
                },
            }

        emit("status", {"stage": "contextualizing", "detail": "Reading the conversation so far"})
        history_lines: list[str] = []
        for msg in history[-6:]:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            history_lines.append(f"{role.capitalize()}: {content}")
        history_text = "\n".join(history_lines)

        user_content = CONTEXTUALIZE_USER_PROMPT.format(
            history_text=history_text,
            question=question,
        )

        usage = state.get("usage")
        try:
            res = await self.llm.complete(
                [
                    ChatMessage(role="system", content=CONTEXTUALIZE_SYSTEM_PROMPT),
                    ChatMessage(role="user", content=user_content),
                ],
                model=self.fast_model,
                max_tokens=250,
                temperature=0.1,
            )
            rewritten = res.text.strip() or question
            usage = add_usage(usage, res.usage)
        except Exception as e:
            logger.warning("contextualize_failed", error=str(e))
            rewritten = question

        t_ms = round((time.perf_counter() - t0) * 1000, 2)
        return {
            "standalone_question": rewritten,
            "usage": usage or {},
            "timings": {**state.get("timings", {}), "contextualize": t_ms},
        }

    async def node_route(self, state: QAState) -> dict[str, Any]:
        """Node 2: Classifies query intent, strategy, weights, and enrichments."""
        emit("status", {"stage": "routing", "detail": "Working out what kind of question this is"})
        t0 = time.perf_counter()
        q = state.get("standalone_question") or state["question"]
        route = route_query(q, cast("RetrievalStrategy | None", state.get("strategy_override")))
        route_dict = route.model_dump()
        t_ms = round((time.perf_counter() - t0) * 1000, 2)
        emit("route", route_dict)
        return {
            "route": route_dict,
            "queries": route.search_queries or [q],
            "attempt": state.get("attempt", 1),
            "timings": {**state.get("timings", {}), "route": t_ms},
        }

    def _targets(self, state: QAState) -> list[SearchTarget]:
        """What to search: the conversation's repository, then any others the user added."""
        paths = state.get("paths")
        main = SearchTarget(
            repo_id=state["repo_id"],
            commit_sha=state["commit_sha"],
            embedding_model=state.get("embedding_model") or self.settings.EMBEDDING_MODEL,
            name=state.get("repo_full_name", "repository"),
            paths=None if paths is None else frozenset(paths),
        )
        return [main, *state.get("extra_targets", [])]

    async def node_retrieve(self, state: QAState) -> dict[str, Any]:
        """Node 3: Executes multi-index candidate retrieval for search queries."""
        t0 = time.perf_counter()
        route = RouteResult(**state["route"])
        queries = state.get("queries") or [state["question"]]
        emit("status", {"stage": "retrieving", "detail": f"Searching the code ({route.strategy})"})

        candidates: list[RetrievedChunk] = []
        warnings: list[str] = []
        for target in self._targets(state):
            found, problems = await find_candidates(
                self.retrieval, self.settings, target, route, queries
            )
            candidates += found
            warnings += problems
        candidates.sort(key=lambda c: c.score, reverse=True)
        for text in dict.fromkeys(warnings):
            emit("status", {"stage": "retrieving", "detail": text})

        t_ms = round((time.perf_counter() - t0) * 1000, 2)
        record_retrieval(route.strategy, t_ms)
        return {
            "candidates": candidates,
            "warnings": warnings,
            "timings": {**state.get("timings", {}), "retrieve": t_ms},
        }

    async def node_graph_expand(self, state: QAState) -> dict[str, Any]:
        """Node 4: Expands candidates along import/call edges for flow queries."""
        t0 = time.perf_counter()
        candidates = state.get("candidates", [])
        route = RouteResult(**state["route"])
        if not route.enrich.graph_expand or not candidates:
            return {"timings": {**state.get("timings", {}), "graph_expand": 0.0}}

        emit("status", {"stage": "expanding", "detail": "Following imports from the top files"})
        expanded: list[RetrievedChunk] = []
        for target in self._targets(state):
            own = [c for c in candidates if c.repo_id == target.repo_id]
            expanded += await add_graph_neighbours(
                self.retrieval, self.settings, target, route, own
            )
        expanded.sort(key=lambda c: c.score, reverse=True)

        t_ms = round((time.perf_counter() - t0) * 1000, 2)
        return {
            "candidates": expanded,
            "timings": {**state.get("timings", {}), "graph_expand": t_ms},
        }

    async def node_rerank(self, state: QAState) -> dict[str, Any]:
        """Node 5: Cross-encoder reranks top candidate chunks."""
        t0 = time.perf_counter()
        candidates = state.get("candidates", [])
        if not candidates or state["route"].get("strategy") != "hybrid_rerank":
            return {"timings": {**state.get("timings", {}), "rerank": 0.0}}

        count = min(len(candidates), self.settings.RERANK_TOP_N)
        emit("status", {"stage": "reranking", "detail": f"Reranking the top {count} candidates"})
        q = state.get("standalone_question") or state["question"]
        candidates, problems = await rerank(self.retrieval, self.settings, q, candidates)
        for text in problems:
            emit("status", {"stage": "reranking", "detail": text})

        t_ms = round((time.perf_counter() - t0) * 1000, 2)
        return {
            "candidates": candidates,
            "warnings": state.get("warnings", []) + problems,
            "timings": {**state.get("timings", {}), "rerank": t_ms},
        }

    async def node_assess(self, state: QAState) -> dict[str, Any]:
        """Node 6: Assesses sufficiency of retrieved candidates (§9.3, §9.6)."""
        candidates = state.get("candidates", [])
        emit(
            "status",
            {"stage": "assessing", "detail": f"Checking {len(candidates)} candidates for evidence"},
        )
        targets = self._targets(state)
        chosen = [t.paths for t in targets]
        q = state.get("standalone_question") or state["question"]
        route = RouteResult(**state["route"])
        candidates = await arrange_for_intent(self.retrieval, targets, route, q, candidates)
        context, selected = self.context_builder.build_context(
            candidates,
            repo_names={t.repo_id: t.name for t in targets} if len(targets) > 1 else None,
            few_files=all(p is not None and len(p) < 3 for p in chosen),
            reserve=CALL_TREE_TOKENS if route.intent in CALL_TREE_INTENTS else 0,
        )
        context = await add_call_tree(self.retrieval, targets, route, context, selected)
        return {
            "insufficient": await evidence_is_weak(self.retrieval, self.settings, q, selected),
            "context": context.removeprefix("<sources>\n").removesuffix("\n</sources>"),
            "sources_map": {f"S{i}": c.model_dump() for i, c in enumerate(selected, start=1)},
        }

    async def node_reformulate(self, state: QAState) -> dict[str, Any]:
        """Node 7: HyDE reformulates queries when retrieval was weak."""
        attempt = state.get("attempt", 1) + 1
        q = state.get("standalone_question") or state["question"]
        emit("status", {"stage": "reformulating", "detail": "Evidence was weak, searching again"})

        usage = state.get("usage")
        try:
            res = await self.llm.complete(
                [
                    ChatMessage(role="system", content=REFORMULATE_SYSTEM_PROMPT),
                    ChatMessage(role="user", content=f"User Query: {q}"),
                ],
                model=self.fast_model,
                max_tokens=300,
                temperature=0.3,
                response_schema=Reformulation,
            )
            usage = add_usage(usage, res.usage)
            parsed = res.parsed if isinstance(res.parsed, Reformulation) else None
            new_queries = [
                x.strip() for x in (parsed.search_queries if parsed else []) if x.strip()
            ][:2]
            if parsed and parsed.hypothetical_snippet.strip():
                # HyDE: search with what the answer might look like, not only the question.
                new_queries.append(parsed.hypothetical_snippet.strip()[:300])
            if not new_queries:
                new_queries = [f"{q} implementation", f"{q} definition"]
        except Exception as e:
            logger.warning("reformulate_failed", error=str(e))
            new_queries = [f"{q} implementation", f"{q} definition"]

        return {
            "attempt": attempt,
            "queries": list(dict.fromkeys([q, *new_queries])),
            "usage": usage or {},
        }

    async def _complete_answer(
        self, messages: list[ChatMessage], *, max_tokens: int, temperature: float, stream: bool
    ) -> tuple[str, LLMUsage]:
        """Run the answer LLM call; when streaming, forward each delta as a ``token`` event."""
        if not stream:
            res = await self.llm.complete(
                messages, model=self.primary_model, max_tokens=max_tokens, temperature=temperature
            )
            return res.text, res.usage

        parts: list[str] = []
        usage = LLMUsage()
        async for delta in self.llm.stream(
            messages, model=self.primary_model, max_tokens=max_tokens, temperature=temperature
        ):
            if delta.text:
                parts.append(delta.text)
                emit("token", {"text": delta.text})
            if delta.usage is not None:
                usage = delta.usage
        return "".join(parts), usage

    async def node_generate(self, state: QAState) -> dict[str, Any]:
        """Node 8: Generates the answer from the packed context, streaming tokens to the client."""
        t0 = time.perf_counter()
        intent = state.get("route", {}).get("intent", "locate")
        standalone_q = state.get("standalone_question") or state["question"]
        stream = bool(state.get("stream_tokens"))

        def timings() -> dict[str, float]:
            return {
                **state.get("timings", {}),
                "generate": round((time.perf_counter() - t0) * 1000, 2),
            }

        emit("sources", format_sources(state.get("sources_map", {})))
        emit("status", {"stage": "generating", "detail": "Writing the answer"})

        if intent == "out_of_scope":
            ans = (
                "I am RepoGPT, an assistant designed to explain and navigate this software repository. "
                "Feel free to ask questions about code structure, modules, functions, or execution flows!"
            )
            emit("token", {"text": ans})
            return {"answer": ans, "timings": timings()}

        if intent == "general":
            note = "*(Note: This is a general programming answer and not based on this repository)*\n\n"
            emit("token", {"text": note})
            try:
                text, answer_usage = await self._complete_answer(
                    [
                        ChatMessage(
                            role="system",
                            content="You are a general software engineering assistant.",
                        ),
                        ChatMessage(role="user", content=standalone_q),
                    ],
                    max_tokens=600,
                    temperature=0.2,
                    stream=stream,
                )
            except Exception as e:
                logger.warning("general_answer_failed", error=str(e))
                text = "I could not generate an answer right now. Please try again."
                answer_usage = LLMUsage()
                emit("token", {"text": text})
            return {
                "answer": note + text,
                "usage": add_usage(state.get("usage"), answer_usage),
                "timings": timings(),
            }

        # Repository-grounded QA prompt
        commit_short = state.get("commit_sha", "main")[:7]
        sys_prompt = QA_SYSTEM_PROMPT.format(
            repo_full_name=state.get("repo_full_name", "repository"),
            commit_short=commit_short,
            languages=state.get("languages", "code"),
            intent=intent,
        )

        user_prompt = QA_USER_PROMPT.format(
            sources_xml=state.get("context", ""),
            conversation_summary="",
            standalone_question=standalone_q,
            insufficient_note=answer_notes(bool(state.get("insufficient")), intent),
        )

        text, answer_usage = await self._complete_answer(
            [
                ChatMessage(role="system", content=sys_prompt),
                ChatMessage(role="user", content=user_prompt),
            ],
            max_tokens=self.settings.LLM_MAX_OUTPUT_TOKENS,
            temperature=self.settings.LLM_TEMPERATURE,
            stream=stream,
        )
        return {
            "answer": text,
            "usage": add_usage(state.get("usage"), answer_usage),
            "timings": timings(),
        }

    async def node_verify(self, state: QAState) -> dict[str, Any]:
        """Node 9: Verifies citations, evaluates grounding, and computes confidence."""
        t0 = time.perf_counter()
        raw_answer = state.get("answer", "")
        sources_map = state.get("sources_map", {})
        intent = state.get("route", {}).get("intent", "locate")
        insufficient = state.get("insufficient", False)
        emit("status", {"stage": "verifying", "detail": "Checking citations"})

        # 1. Clean and verify [S#] citations
        verify_res = verify_and_clean_citations(raw_answer, sources_map, link_files=True)

        # 2. Grounding check if enabled
        grounding_verdict: str | None = None
        usage = state.get("usage")
        if (
            self.settings.ENABLE_GROUNDING_CHECK
            and self.llm.name != "fake"
            and intent not in ("general", "out_of_scope")
            and verify_res.valid
        ):
            try:
                g_res = await self.llm.complete(
                    [
                        ChatMessage(role="system", content=GROUNDING_SYSTEM_PROMPT),
                        ChatMessage(
                            role="user",
                            content=f"Answer:\n{verify_res.cleaned_text}\n\nSources:\n{state.get('context', '')}",
                        ),
                    ],
                    model=self.fast_model,
                    max_tokens=200,
                    temperature=0.1,
                    response_schema=GroundingVerdict,
                )
                usage = add_usage(usage, g_res.usage)
                # An unreadable reply is "unknown", never "supported".
                verdict = g_res.parsed if isinstance(g_res.parsed, GroundingVerdict) else None
                grounding_verdict = (
                    verdict.verdict.strip().lower()
                    if verdict
                    and verdict.verdict.strip().lower() in {"supported", "partial", "unsupported"}
                    else None
                )
            except Exception as e:
                logger.warning("grounding_check_failed", error=str(e))
                # Unknown, not "supported": the confidence score is renormalised without G.
                grounding_verdict = None
        elif self.llm.name == "fake" and verify_res.valid:
            grounding_verdict = "supported"

        # 3. Compute confidence score
        conf_res = compute_confidence(
            text=verify_res.cleaned_text,
            sources_map=sources_map,
            valid_citations=verify_res.valid,
            total_citations_found=verify_res.total_found,
            intent=intent,
            grounding_verdict=grounding_verdict,
            insufficient=insufficient,
        )

        t_ms = round((time.perf_counter() - t0) * 1000, 2)
        return {
            "cleaned_answer": verify_res.cleaned_text,
            "citations": [c.model_dump() for c in verify_res.valid],
            "removed_citations": verify_res.removed,
            "confidence": conf_res.model_dump(),
            "usage": usage or {},
            "timings": {**state.get("timings", {}), "verify": t_ms},
        }

    async def node_finalize(self, state: QAState) -> dict[str, Any]:
        """Node 10: Assembles trace details, candidates summary, and final latency."""
        timings = state.get("timings", {})
        total_ms = sum(timings.values())
        timings["total"] = round(total_ms, 2)

        trace = {
            "intent": state.get("route", {}).get("intent"),
            "strategy": state.get("route", {}).get("strategy"),
            "reason": state.get("route", {}).get("reason"),
            "attempts": state.get("attempt", 1),
            "total_candidates": len(state.get("candidates", [])),
            "insufficient": state.get("insufficient", False),
            "citations_valid": len(state.get("citations", [])),
            "citations_removed": len(state.get("removed_citations", [])),
            "warnings": list(dict.fromkeys(state.get("warnings", []))),
        }

        return {
            "trace": trace,
            "timings": timings,
        }

    async def execute(self, initial_state: QAState) -> QAState:
        """Runs the LangGraph QA state machine from START to END."""
        final_state = await self.graph.ainvoke(initial_state)
        return final_state

    async def stream(self, initial_state: QAState) -> AsyncIterator[tuple[str, Any]]:
        """Run the graph, yielding ``(event, data)`` as it happens and ``("final", state)`` last.

        These are the live part of the SSE protocol (§9.8): ``status``, ``route``, ``sources``
        and ``token``. The caller derives ``citations``, ``confidence`` and ``done`` from the
        final state.
        """
        final_state: QAState = initial_state
        async for mode, chunk in self.graph.astream(
            {**initial_state, "stream_tokens": True}, stream_mode=["custom", "values"]
        ):
            if mode == "custom":
                yield chunk["event"], chunk["data"]
            else:
                final_state = cast(QAState, chunk)
        yield "final", final_state
