from __future__ import annotations

import fnmatch
import time

from app.core.config import Settings
from app.core.errors import NotFoundError
from app.core.metrics import record_retrieval
from app.db.repositories.chunks import ChunkRepository
from app.db.repositories.files import FileRepository
from app.db.repositories.graph import GraphRepository
from app.db.repositories.repos import RepositoryRepository
from app.db.repositories.symbols import SymbolRepository
from app.schemas.retrieval import SearchRequest, SearchResponse
from app.services.retrieval.call_tree import (
    CALL_TREE_INTENTS,
    CALL_TREE_TOKENS,
    add_call_tree,
)
from app.services.retrieval.candidates import (
    SearchTarget,
    add_graph_neighbours,
    arrange_for_intent,
    find_candidates,
    rerank,
)
from app.services.retrieval.context_builder import ContextBuilder
from app.services.retrieval.embedding_model import repo_embedding_model
from app.services.retrieval.graph_expansion import GraphExpansionService
from app.services.retrieval.keyword_search import KeywordSearchService
from app.services.retrieval.reranker import get_reranker_provider
from app.services.retrieval.router import route_query
from app.services.retrieval.symbol_lookup import SymbolLookupService
from app.services.retrieval.vector_search import VectorSearchService


class RetrievalService:
    def __init__(
        self,
        settings: Settings,
        repo_repository: RepositoryRepository | None = None,
        chunk_repository: ChunkRepository | None = None,
        file_repository: FileRepository | None = None,
        symbol_repository: SymbolRepository | None = None,
        graph_repository: GraphRepository | None = None,
    ) -> None:
        self.settings = settings
        self.repo_repo = repo_repository or RepositoryRepository()
        self.chunk_repo = chunk_repository or ChunkRepository()
        self.file_repo = file_repository or FileRepository()
        self.symbol_repo = symbol_repository or SymbolRepository()
        self.graph_repo = graph_repository or GraphRepository()

        self.keyword_search = KeywordSearchService(settings)
        self.vector_search = VectorSearchService(settings)
        self.symbol_lookup = SymbolLookupService(self.symbol_repo, self.chunk_repo)
        self.graph_expansion = GraphExpansionService(self.graph_repo, self.chunk_repo)
        self.reranker = get_reranker_provider(settings)
        self.context_builder = ContextBuilder(
            max_tokens=settings.CONTEXT_MAX_TOKENS,
            max_chunks=settings.CONTEXT_TOP_K,
        )

    async def _files_in_scope(self, repo_id: str, request: SearchRequest) -> frozenset[str] | None:
        """Files that pass the request's filters, or None when it has none."""
        if not request.file_pattern and not request.language:
            return None
        files = await self.file_repo.list_paths(repo_id)
        return frozenset(
            f["path"]
            for f in files
            if (not request.file_pattern or fnmatch.fnmatch(f["path"], request.file_pattern))
            and (
                not request.language
                or (f.get("language") or "").lower() == request.language.lower()
            )
        )

    async def search(self, repo_id: str, request: SearchRequest) -> SearchResponse:
        """One question against one repository, found and ranked the way the chat does it."""
        t_start = time.perf_counter()
        latencies: dict[str, float] = {}

        def lap(stage: str, since: float) -> None:
            latencies[stage] = round((time.perf_counter() - since) * 1000, 2)

        repo = await self.repo_repo.get_by_id(repo_id)
        if not repo:
            raise NotFoundError("Repository not found")

        t = time.perf_counter()
        route = route_query(request.query, request.strategy)
        lap("route", t)

        t = time.perf_counter()
        target = SearchTarget(
            repo_id=repo_id,
            commit_sha=repo.get("commit_sha") or "HEAD",
            embedding_model=repo_embedding_model(repo, self.settings),
            paths=await self._files_in_scope(repo_id, request),
        )
        candidates, warnings = await find_candidates(
            self, self.settings, target, route, route.search_queries or [request.query]
        )
        lap("retrieve", t)
        record_retrieval(route.strategy, latencies["retrieve"])

        if route.enrich.graph_expand:
            t = time.perf_counter()
            candidates = await add_graph_neighbours(self, self.settings, target, route, candidates)
            lap("graph_expand", t)

        if route.strategy == "hybrid_rerank" and candidates:
            t = time.perf_counter()
            candidates, problems = await rerank(self, self.settings, request.query, candidates)
            warnings += problems
            for c in candidates:
                c.score = c.rerank_score if c.rerank_score is not None else c.score
            lap("rerank", t)

        t = time.perf_counter()
        candidates = await arrange_for_intent(self, [target], route, request.query, candidates)
        context_xml, selected = self.context_builder.build_context(
            candidates, reserve=CALL_TREE_TOKENS if route.intent in CALL_TREE_INTENTS else 0
        )
        context_xml = await add_call_tree(self, [target], route, context_xml, selected)
        lap("context", t)

        # The context's sources S1..Sn come first and in that order; the benchmark relies on it.
        used = {c.chunk_id for c in selected}
        results = selected + [c for c in candidates if c.chunk_id not in used]
        lap("total", t_start)
        return SearchResponse(
            query=request.query,
            route=route,
            results=results[: request.top_k],
            context=context_xml,
            total_candidates=len(candidates),
            latency_ms=latencies,
            warnings=warnings,
        )
