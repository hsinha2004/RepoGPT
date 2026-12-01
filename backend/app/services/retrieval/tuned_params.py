"""Search settings and confidence calibration learned from evaluation data.

``python -m app.services.eval.tune`` writes a JSON file; ``TUNED_PARAMS_PATH`` points at it:

    {"rrf_k": 60, "rerank_top_n": 30, "weight_shift": 0.15,
     "calibration": {"x": [0.1, 0.4, ...], "y": [0.0, 0.3, ...]}, ...}

- ``rrf_k`` and ``rerank_top_n`` are applied to Settings when it loads (core/config.py).
- ``weight_shift`` moves every question type's word/meaning balance towards meaning (+) or
  exact words (-), keeping the per-type pattern; 20 tuning questions are too few to tune each
  type on its own.
- ``calibration`` maps a raw confidence score to the share of answers that were actually right.
"""

from __future__ import annotations

import bisect
import functools
import json
from pathlib import Path
from typing import Any

from app.core.config import get_settings

_override: dict[str, Any] | None = None  # set by the tuner while it tries candidate values


@functools.cache
def _load(path: str) -> dict[str, Any]:
    file = Path(path)
    if not file.is_file():
        return {}
    data = json.loads(file.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def current() -> dict[str, Any]:
    if _override is not None:
        return _override
    path = get_settings().TUNED_PARAMS_PATH
    return _load(path) if path else {}


def set_override(params: dict[str, Any] | None) -> None:
    global _override
    _override = params


def weight_shift() -> float:
    return float(current().get("weight_shift") or 0.0)


def calibrate(score: float) -> float:
    """Calibrated confidence for a raw score (unchanged when no calibration is loaded)."""
    cal = current().get("calibration") or {}
    xs, ys = cal.get("x") or [], cal.get("y") or []
    if len(xs) < 2 or len(xs) != len(ys):
        return score
    if score <= xs[0]:
        return float(ys[0])
    if score >= xs[-1]:
        return float(ys[-1])
    i = bisect.bisect_right(xs, score)
    x0, x1, y0, y1 = xs[i - 1], xs[i], ys[i - 1], ys[i]
    return float(y0 + (y1 - y0) * (score - x0) / (x1 - x0)) if x1 > x0 else float(y1)


def fit_isotonic(confidences: list[float], correct: list[bool]) -> dict[str, list[float]]:
    """Isotonic regression (pool adjacent violators): a non-decreasing map score -> accuracy."""
    pairs = sorted(zip(confidences, (1.0 if c else 0.0 for c in correct), strict=True))
    blocks: list[list[float]] = []  # [sum_x, sum_y, count]
    for x, y in pairs:
        blocks.append([x, y, 1.0])
        while len(blocks) > 1 and blocks[-2][1] / blocks[-2][2] > blocks[-1][1] / blocks[-1][2]:
            b = blocks.pop()
            blocks[-1] = [blocks[-1][0] + b[0], blocks[-1][1] + b[1], blocks[-1][2] + b[2]]
    xs = [round(b[0] / b[2], 4) for b in blocks]
    ys = [round(b[1] / b[2], 4) for b in blocks]
    # Merge equal x positions so interpolation is well defined.
    out_x: list[float] = []
    out_y: list[float] = []
    for x, y in zip(xs, ys, strict=True):
        if out_x and x == out_x[-1]:
            out_y[-1] = max(out_y[-1], y)
        else:
            out_x.append(x)
            out_y.append(y)
    return {"x": out_x, "y": out_y}
