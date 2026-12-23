from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.schemas.retrieval import RankScores


@dataclass
class FusedCandidate:
    chunk_id: str
    rrf_score: float = 0.0
    # rrf_score divided by the best score possible from the retrievers that ran:
    # 1.0 = ranked first by every retriever, so it is comparable across strategies.
    norm_score: float = 0.0
    ranks: RankScores = field(default_factory=RankScores)


def reciprocal_rank_fusion(
    bm25_results: list[tuple[str, int, float]] | None = None,
    vector_results: list[tuple[str, int, float]] | None = None,
    symbol_results: list[tuple[Any, ...]] | None = None,
    *,
    rrf_k: int = 60,
    bm25_weight: float = 0.5,
    vector_weight: float = 0.5,
    symbol_weight: float = 1.0,
) -> list[FusedCandidate]:
    """Combines candidate lists, best first, using weighted Reciprocal Rank Fusion.

    Every list holds (chunk_id, rank, ...) tuples. score(d) = sum_s w_s / (rrf_k + rank_s(d))
    """
    lists = {
        "bm25": (bm25_results or [], bm25_weight),
        "vector": (vector_results or [], vector_weight),
        "symbol": (symbol_results or [], symbol_weight),
    }
    candidates: dict[str, FusedCandidate] = {}
    for source, (results, weight) in lists.items():
        for chunk_id, rank, *_ in results:
            c = candidates.setdefault(chunk_id, FusedCandidate(chunk_id))
            setattr(c.ranks, source, rank)
            c.rrf_score += weight / (rrf_k + rank)

    best_possible = sum(weight for results, weight in lists.values() if results) / (rrf_k + 1)
    for c in candidates.values():
        c.norm_score = min(1.0, c.rrf_score / best_possible) if best_possible else 0.0
    return sorted(candidates.values(), key=lambda c: c.rrf_score, reverse=True)
