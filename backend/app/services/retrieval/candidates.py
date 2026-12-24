"""Find, merge and rank candidates: the one search behind the chat, the search page and the benchmark."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Any

import structlog

from app.core.config import Settings
from app.schemas.retrieval import RankScores, RetrievedChunk, RouteResult
from app.services.chat.confidence import candidate_relevance
from app.services.ingestion.filter import classify_file_kind
from app.services.retrieval.fusion import FusedCandidate, reciprocal_rank_fusion

if TYPE_CHECKING:
    from app.services.retrieval.service import RetrievalService

logger = structlog.get_logger(__name__)

# The user's own question counts double against the extra queries made from it.
EXTRA_QUERY_WEIGHT = 0.5
GRAPH_WEIGHT = 0.8
# Architecture questions: overviews of this many main files follow the best candidates.
MAIN_FILES = 3
BEST_BEFORE_MAIN_FILES = 5
CHANGELOG_RE = re.compile(
    r"(changelog|changes|history|news|releases?|release[-_]notes)(\.(md|rst|txt))?$", re.I
)
ASKS_FOR_TESTS_OR_CHANGES_RE = re.compile(
    r"\b(tests?|tested|testing|changelog|changed|releases?|version)\b", re.I
)
WARNINGS = {
    "bm25_results": "Keyword search is not available right now, so results may be worse.",
    "vector_results": "Meaning search is not available right now, so only exact words were matched.",
    "symbol_results": "Symbol search is not available right now, so results may be worse.",
}
RERANK_WARNING = "The reranker is not available right now, so results are in their first order."


@dataclass(frozen=True)
class SearchTarget:
    """One indexed repository to search, or only some of its files."""

    repo_id: str
    commit_sha: str
    embedding_model: str
    name: str = ""
    paths: frozenset[str] | None = None  # None = every file

    def holds(self, path: str) -> bool:
        return self.paths is None or path in self.paths


def files_under(files: list[str], chosen: list[str]) -> list[str]:
    """The files that are, or sit below, one of the chosen files and folders."""
    picks = {c.strip().strip("/") for c in chosen}
    return [
        f for f in files if f in picks or any(f[:i] in picks for i, c in enumerate(f) if c == "/")
    ]


def _chunk(doc: dict[str, Any], target: SearchTarget, chunk_id: str) -> RetrievedChunk:
    text = doc.get("text", "")
    return RetrievedChunk(
        chunk_id=chunk_id,
        repo_id=target.repo_id,
        commit_sha=target.commit_sha,
        path=doc.get("path", ""),
        language=doc.get("language") or "",
        chunk_type=doc.get("chunk_type", "code"),
        symbol_name=doc.get("symbol_name"),
        symbol_kind=doc.get("symbol_kind"),
        parent_symbol=doc.get("parent_symbol"),
        start_line=doc.get("start_line", 1),
        end_line=doc.get("end_line", 1),
        part=doc.get("part", 1),
        parts=doc.get("parts", 1),
        text=text,
        embed_text=doc.get("embed_text") or text,
        token_count=doc.get("token_count", 0),
    )


async def _search_one(
    retrieval: RetrievalService,
    settings: Settings,
    target: SearchTarget,
    route: RouteResult,
    query: str,
    first: bool,
) -> tuple[dict[str, Any], list[str]]:
    """Run every search the route asks for. One that fails is reported, not fatal."""
    searches: dict[str, Awaitable[list[Any]]] = {}
    text_search: dict[str, Any] = {
        "repo_id": target.repo_id,
        "query": query,
        "k": settings.RETRIEVAL_CANDIDATES,
        "paths": target.paths,
    }
    if route.strategy != "vector":
        searches["bm25_results"] = retrieval.keyword_search.search(
            commit_sha=target.commit_sha, **text_search
        )
    if route.strategy != "keyword":
        searches["vector_results"] = retrieval.vector_search.search(
            embedding_model=target.embedding_model, **text_search
        )
    if first and route.enrich.symbol_lookup:
        searches["symbol_results"] = retrieval.symbol_lookup.lookup(
            repo_id=target.repo_id, query=query, identifiers=route.identifiers, max_results=20
        )

    results = await asyncio.gather(*searches.values(), return_exceptions=True)
    found: dict[str, Any] = {}
    failed: dict[str, BaseException] = {}
    for name, result in zip(searches, results, strict=True):
        if isinstance(result, BaseException):
            logger.warning("search_failed", search=name, repo_id=target.repo_id, error=str(result))
            failed[name] = result
        else:
            found[name] = result
    if failed and not found.keys() & {"bm25_results", "vector_results"}:
        raise next(iter(failed.values()))
    return found, [WARNINGS[name] for name in failed]


async def find_candidates(
    retrieval: RetrievalService,
    settings: Settings,
    target: SearchTarget,
    route: RouteResult,
    queries: list[str],
) -> tuple[list[RetrievedChunk], list[str]]:
    """Candidates of one repository, best first, and warnings for searches that failed."""
    merged: dict[str, FusedCandidate] = {}
    warnings: list[str] = []
    for i, query in enumerate(queries):
        lists, problems = await _search_one(retrieval, settings, target, route, query, i == 0)
        warnings += problems
        weight = 1.0 if i == 0 else EXTRA_QUERY_WEIGHT
        for c in reciprocal_rank_fusion(
            **lists,
            rrf_k=settings.RRF_K,
            bm25_weight=route.weights.bm25,
            vector_weight=route.weights.vector,
        ):
            known = merged.setdefault(
                c.chunk_id, FusedCandidate(chunk_id=c.chunk_id, ranks=c.ranks)
            )
            known.rrf_score += weight * c.rrf_score
            known.norm_score = max(known.norm_score, weight * c.norm_score)

    ranked = sorted(merged.values(), key=lambda c: c.rrf_score, reverse=True)
    ranked = ranked[: max(settings.RETRIEVAL_CANDIDATES, settings.RERANK_TOP_N)]
    docs = await retrieval.chunk_repo.get_by_ids([c.chunk_id for c in ranked])
    doc_by_id = {str(d["_id"]): d for d in docs}

    candidates: list[RetrievedChunk] = []
    for c in ranked:
        doc = doc_by_id.get(c.chunk_id)
        # Symbol matches are not limited to the chosen files, so check here.
        if doc and target.holds(doc.get("path", "")):
            chunk = _chunk(doc, target, c.chunk_id)
            chunk.score = round(c.rrf_score, 5)
            chunk.norm_score = round(c.norm_score, 4)
            chunk.ranks = c.ranks
            candidates.append(chunk)
    return candidates, list(dict.fromkeys(warnings))


async def add_graph_neighbours(
    retrieval: RetrievalService,
    settings: Settings,
    target: SearchTarget,
    route: RouteResult,
    candidates: list[RetrievedChunk],
) -> list[RetrievedChunk]:
    """Add code from files that import, or are imported by, the best files."""
    if not candidates:
        return candidates
    neighbours = await retrieval.graph_expansion.expand(
        repo_id=target.repo_id,
        top_file_paths=list(dict.fromkeys(c.path for c in candidates[:10])),
        max_candidates=10,
        hops=2 if route.intent == "flow" else 1,
    )
    best = candidates[0]
    scale = best.norm_score / best.score if best.score else 0.0
    by_id = {c.chunk_id: c for c in candidates}
    for chunk_id, rank, doc in neighbours:
        if not target.holds(doc.get("path", "")):
            continue
        chunk = by_id.setdefault(chunk_id, _chunk(doc, target, chunk_id))
        score = GRAPH_WEIGHT / (settings.RRF_K + rank)
        chunk.score = round(chunk.score + score, 5)
        chunk.norm_score = round(min(1.0, chunk.norm_score + score * scale), 4)
        chunk.ranks = RankScores(**{**chunk.ranks.model_dump(), "graph": rank})
    return sorted(by_id.values(), key=lambda c: c.score, reverse=True)


async def rerank(
    retrieval: RetrievalService,
    settings: Settings,
    query: str,
    candidates: list[RetrievedChunk],
) -> tuple[list[RetrievedChunk], list[str]]:
    """Let the cross-encoder model order the best candidates."""
    top, rest = candidates[: settings.RERANK_TOP_N], candidates[settings.RERANK_TOP_N :]
    if not top or settings.RERANKER_PROVIDER == "none":
        return candidates, []
    try:
        scores = await retrieval.reranker.rerank(query, [c.embed_text for c in top])
    except Exception as e:
        logger.warning("rerank_failed", error=str(e))
        return candidates, [RERANK_WARNING]
    for c, score in zip(top, scores, strict=False):
        c.rerank_score = round(float(score), 4)
    top.sort(key=lambda c: c.rerank_score or 0.0, reverse=True)
    return top + rest, []


def _is_side_file(chunk: RetrievedChunk) -> bool:
    """Tests and lists of changes mention everything and explain little."""
    return classify_file_kind(chunk.path, chunk.language) == "test" or bool(
        CHANGELOG_RE.match(PurePosixPath(chunk.path).name)
    )


async def arrange_for_intent(
    retrieval: RetrievalService,
    targets: list[SearchTarget],
    route: RouteResult,
    query: str,
    candidates: list[RetrievedChunk],
) -> list[RetrievedChunk]:
    """Flow and architecture questions: tests and changelogs last, unless the question is about them.

    For architecture, overviews of the longest source files follow the best candidates: the search
    often returns several pieces of one file and misses other main files.
    """
    if route.intent not in ("flow", "architecture") or not candidates:
        return candidates
    if not ASKS_FOR_TESTS_OR_CHANGES_RE.search(query):
        candidates = sorted(candidates, key=_is_side_file)
    if route.intent == "flow":
        return candidates

    best = candidates[:BEST_BEFORE_MAIN_FILES]
    have = {(c.repo_id, c.path) for c in best}
    cards: list[RetrievedChunk] = []
    for target in targets:
        cards += [
            _chunk(doc, target, str(doc["_id"]))
            for doc in await retrieval.chunk_repo.longest_file_cards(target.repo_id)
            if target.holds(doc["path"])
            and (target.repo_id, doc["path"]) not in have
            and classify_file_kind(doc["path"], doc.get("language") or "") == "code"
        ][: max(1, MAIN_FILES // len(targets))]
    cards = cards[:MAIN_FILES]
    added = {c.chunk_id for c in cards}
    return best + cards + [c for c in candidates[len(best) :] if c.chunk_id not in added]


async def evidence_is_weak(
    retrieval: RetrievalService, settings: Settings, query: str, sources: list[RetrievedChunk]
) -> bool:
    """True when the three best sources hardly match the question.

    Every source gets a reranker score for this, also where the reranker did not order them: a
    rank says which source is best, not whether it is any good.
    """
    unscored = [c for c in sources if c.rerank_score is None]
    if unscored:
        await rerank(retrieval, settings, query, unscored)
    top = [candidate_relevance(c.model_dump()) for c in sources[:3]]
    return not top or sum(top) / len(top) < settings.MIN_EVIDENCE_SCORE
