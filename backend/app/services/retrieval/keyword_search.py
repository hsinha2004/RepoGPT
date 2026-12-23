from __future__ import annotations

import structlog

from app.core.config import Settings
from app.services.keyword.bm25_index import get_bm25_index_manager

logger = structlog.get_logger(__name__)


def _in_files(chunk_id: str, repo_id: str, paths: frozenset[str]) -> bool:
    """Whether a chunk id, ``<repo>:<path>:<part>``, belongs to one of ``paths``."""
    rest = chunk_id.removeprefix(f"{repo_id}:")
    return any(c == ":" and rest[:i] in paths for i, c in enumerate(rest))


class KeywordSearchService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.bm25_manager = get_bm25_index_manager()

    async def search(
        self,
        repo_id: str,
        commit_sha: str,
        query: str,
        k: int = 50,
        paths: frozenset[str] | None = None,
    ) -> list[tuple[str, int, float]]:
        """Performs BM25 keyword search against the repository snapshot index.

        ``paths`` limits the search to those files.

        Returns a list of (chunk_id, rank_1_indexed, bm25_score).
        """
        if not query.strip():
            return []

        index = self.bm25_manager.get_index(repo_id=repo_id, commit_sha=commit_sha)
        if index is None or index.doc_count == 0:
            logger.warning(
                "bm25_index_not_found_or_empty",
                repo_id=repo_id,
                commit_sha=commit_sha,
            )
            return []

        if paths is None:
            results = index.search(query=query, k=k)
        else:
            everything = index.search(query=query, k=index.doc_count)
            results = [r for r in everything if _in_files(r.chunk_id, repo_id, paths)][:k]
        ranked: list[tuple[str, int, float]] = []
        for i, item in enumerate(results, start=1):
            ranked.append((item.chunk_id, i, item.score))
        return ranked
