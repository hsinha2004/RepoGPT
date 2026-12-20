from __future__ import annotations

from typing import Any

from app.db.repositories.chunks import ChunkRepository
from app.db.repositories.graph import GraphRepository


class GraphExpansionService:
    def __init__(
        self,
        graph_repo: GraphRepository,
        chunk_repo: ChunkRepository,
    ) -> None:
        self.graph_repo = graph_repo
        self.chunk_repo = chunk_repo

    async def expand(
        self,
        repo_id: str,
        top_file_paths: list[str],
        max_candidates: int = 10,
        hops: int = 1,
    ) -> list[tuple[str, int, dict[str, Any]]]:
        """Expands candidates via graph neighbors (imports and incoming imports/calls).

        hops=2 also follows the neighbors' edges: a page reaches the backend through its API
        module (page -imports-> api client -HTTP-> route file). Nearer files rank first.
        Returns a list of (chunk_id, rank, chunk_doc).
        """
        if not top_file_paths:
            return []

        # Take up to top 5 files
        seen: set[str] = set(top_file_paths[:5])
        frontier = list(seen)
        neighbor_order: list[str] = []
        for _ in range(hops):
            edges = await self.graph_repo.get_neighbors(repo_id=repo_id, paths=frontier)
            found: list[str] = []
            for edge in edges:
                src = edge.get("source", "")
                tgt = edge.get("target", "")
                # Seed was the source: add the internal target; seed was the target: add the source.
                for a, b in ((src, tgt), (tgt, src)):
                    if a in frontier and b and not b.startswith("ext:") and b not in seen:
                        seen.add(b)
                        found.append(b)
            neighbor_order.extend(found)
            frontier = found
            if not frontier:
                break

        if not neighbor_order:
            return []

        # Fetch chunks for these neighbor files (prioritize module_header, class_skeleton, and symbol chunks)
        neighbor_chunks = await self.chunk_repo.get_chunks_for_files(
            repo_id=repo_id,
            paths=neighbor_order,
        )
        rank_of = {p: i for i, p in enumerate(neighbor_order)}
        neighbor_chunks.sort(
            key=lambda c: (rank_of.get(c.get("path", ""), len(rank_of)), c.get("start_line", 0))
        )

        # At most 2 chunks per file, so the candidates cover several neighbors, not one big file.
        results: list[tuple[str, int, dict[str, Any]]] = []
        per_file: dict[str, int] = {}
        for c in neighbor_chunks:
            path = c.get("path", "")
            if per_file.get(path, 0) >= 2:
                continue
            per_file[path] = per_file.get(path, 0) + 1
            results.append((str(c.get("_id") or c.get("chunk_id")), len(results) + 1, c))
            if len(results) >= max_candidates:
                break

        return results
