"""Tuned search settings and confidence calibration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.core.config import Settings
from app.services.chat.confidence import compute_confidence
from app.services.retrieval import tuned_params
from app.services.retrieval.router.heuristic import route_heuristically


@pytest.fixture(autouse=True)
def _clear_override():
    yield
    tuned_params.set_override(None)


def test_isotonic_map_is_monotonic_and_fits_the_data() -> None:
    conf = [0.9, 0.85, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1]
    right = [True, True, False, True, False, True, False, False, False, False]
    cal = tuned_params.fit_isotonic(conf, right)
    assert cal["x"] == sorted(cal["x"])
    assert cal["y"] == sorted(cal["y"])  # never less confident for a higher raw score
    tuned_params.set_override({"calibration": cal})
    assert tuned_params.calibrate(0.95) == pytest.approx(cal["y"][-1])
    assert tuned_params.calibrate(0.05) == pytest.approx(cal["y"][0])

    # Calibrated scores are at least as honest as raw ones on the data they were fitted to.
    def ece(scores: list[float]) -> float:
        return sum(abs(s - (1.0 if r else 0.0)) for s, r in zip(scores, right, strict=True)) / len(
            scores
        )

    assert ece([tuned_params.calibrate(c) for c in conf]) <= ece(conf)


def test_calibration_changes_the_confidence_label() -> None:
    from app.services.chat.citations import ValidCitation

    sources = {"S1": {"path": "a.py", "start_line": 1, "end_line": 3, "norm_score": 0.95}}
    cites = [ValidCitation(source_id="S1", path="a.py", start_line=1, end_line=3)]
    raw = compute_confidence("Done in a.py [S1].", sources, cites, 1, "locate", "supported")
    assert raw.label == "High"
    tuned_params.set_override({"calibration": {"x": [0.0, 1.0], "y": [0.0, 0.4]}})
    calibrated = compute_confidence("Done in a.py [S1].", sources, cites, 1, "locate", "supported")
    assert calibrated.score == pytest.approx(raw.score * 0.4, abs=1e-3)
    assert calibrated.label == "Low"


def test_weight_shift_moves_every_route_towards_meaning() -> None:
    before = route_heuristically("Where is create_access_token defined?").weights
    tuned_params.set_override({"weight_shift": 0.2})
    after = route_heuristically("Where is create_access_token defined?").weights
    assert after.vector == pytest.approx(min(1.0, before.vector + 0.2))
    assert after.bm25 + after.vector == pytest.approx(1.0)


def test_settings_take_rrf_k_and_rerank_top_n_from_the_tuned_file(tmp_path: Path) -> None:
    f = tmp_path / "tuned_params.json"
    f.write_text(json.dumps({"rrf_k": 20, "rerank_top_n": 15, "weight_shift": 0.15}))
    s = Settings(TUNED_PARAMS_PATH=str(f))
    assert (s.RRF_K, s.RERANK_TOP_N) == (20, 15)
    assert Settings(TUNED_PARAMS_PATH=str(tmp_path / "missing.json")).RRF_K == 60
