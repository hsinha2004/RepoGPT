from __future__ import annotations

from typing import Any

import pytest

from app.services.retrieval.graph_expansion import GraphExpansionService

# page -imports-> api client -HTTP-> route file -imports-> service
EDGES = [
    {"source": "web/TasksPage.tsx", "target": "web/api/tasks.ts"},
    {"source": "web/api/tasks.ts", "target": "server/routes.py"},
    {"source": "server/routes.py", "target": "server/service.py"},
    {"source": "server/routes.py", "target": "ext:fastapi"},
]


class StubGraphRepo:
    async def get_neighbors(self, repo_id: str, paths: list[str]) -> list[dict[str, Any]]:
        return [e for e in EDGES if e["source"] in paths or e["target"] in paths]


class StubChunkRepo:
    async def get_chunks_for_files(self, repo_id: str, paths: list[str]) -> list[dict[str, Any]]:
        # Three chunks per file, returned in no useful order.
        chunks = [
            {"_id": f"{p}#{n}", "path": p, "start_line": n * 10}
            for p in sorted(paths, reverse=True)
            for n in (3, 1, 2)
        ]
        return chunks


def _service() -> GraphExpansionService:
    return GraphExpansionService(StubGraphRepo(), StubChunkRepo())  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_one_hop_stops_at_direct_neighbours() -> None:
    res = await _service().expand("r", ["web/TasksPage.tsx"], hops=1)
    assert {doc["path"] for _, _, doc in res} == {"web/api/tasks.ts"}


@pytest.mark.asyncio
async def test_two_hops_reach_the_backend_nearest_first_two_chunks_per_file() -> None:
    res = await _service().expand("r", ["web/TasksPage.tsx"], max_candidates=10, hops=2)
    paths = [doc["path"] for _, _, doc in res]
    assert paths == ["web/api/tasks.ts"] * 2 + ["server/routes.py"] * 2
    # Within a file, earlier chunks first; ranks are 1..n.
    assert [doc["start_line"] for _, _, doc in res[:2]] == [10, 20]
    assert [rank for _, rank, _ in res] == [1, 2, 3, 4]
