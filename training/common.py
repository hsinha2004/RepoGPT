"""Shared helpers for the training scripts: load the exported pairs, score retrieval."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_rows(path: Path) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def ranking_metrics(ranks: list[int | None]) -> dict[str, float]:
    """Recall@1/5 and MRR from the 1-based rank of the right answer (None = not found)."""
    n = len(ranks) or 1
    return {
        "recall@1": round(sum(1 for r in ranks if r == 1) / n, 4),
        "recall@5": round(sum(1 for r in ranks if r is not None and r <= 5) / n, 4),
        "mrr": round(sum(1.0 / r for r in ranks if r) / n, 4),
    }


def rank_of(scores: list[float], right: int) -> int:
    """1-based position of index ``right`` when ``scores`` are sorted high to low."""
    return 1 + sum(1 for i, s in enumerate(scores) if s > scores[right] and i != right)
