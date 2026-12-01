"""Learn search settings and confidence calibration from the benchmark questions.

Run inside the api container (it needs the indexed repository):

    # 1. Search settings: grid search on questions 1-20, check on the rest.
    python -m app.services.eval.tune search --repo-id <taskflow id> --benchmark builtin:taskflow-sample

    # 2. Confidence calibration from an evaluation run that generated answers.
    python -m app.services.eval.tune calibrate --run-id <run id>

Both write (and merge into) the file at --out, default /models/finetuned/tuned_params.json; set
TUNED_PARAMS_PATH to that path to use it. Only the first --tune-count questions are used to pick
values; the scores reported for the rest are what the report should quote (no peeking).
"""

from __future__ import annotations

import argparse
import asyncio
import itertools
import json
from pathlib import Path
from typing import Any, cast

from app.core.config import get_settings
from app.db import mongo
from app.db.repositories.benchmarks import BenchmarkRepository
from app.db.repositories.eval_runs import EvalRunRepository
from app.schemas.retrieval import RetrievalStrategy, SearchRequest
from app.services.eval.metrics import compute_ece_and_bins, compute_mrr, compute_recall_at_k
from app.services.retrieval import tuned_params
from app.services.retrieval.service import RetrievalService

WEIGHT_SHIFTS = (-0.3, -0.15, 0.0, 0.15, 0.3)
RRF_KS = (20, 60, 100)
RERANK_TOP_NS = (15, 30)


def read_out(path: Path) -> dict[str, Any]:
    if path.is_file():
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    return {}


def write_out(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


async def score(
    service: RetrievalService,
    repo_id: str,
    questions: list[dict[str, Any]],
    strategy: str,
) -> dict[str, float]:
    """MRR and Recall@5 (by file) of one strategy on ``questions`` with the current settings."""
    mrrs, recalls = [], []
    for q in questions:
        res = await service.search(
            repo_id,
            SearchRequest(
                query=q["question"], strategy=cast(RetrievalStrategy, strategy), top_k=10
            ),
        )
        files = [r.path for r in res.results]
        expected = q.get("expected_files", [])
        mrrs.append(compute_mrr(files, expected))
        recalls.append(compute_recall_at_k(files, expected, 5))
    n = len(questions) or 1
    return {"mrr": round(sum(mrrs) / n, 4), "recall@5": round(sum(recalls) / n, 4)}


async def tune_search(args: argparse.Namespace) -> dict[str, Any]:
    await mongo.init_mongo()
    settings = get_settings()
    benchmark = await BenchmarkRepository().get_benchmark(args.benchmark)
    if not benchmark:
        raise SystemExit(f"Benchmark {args.benchmark!r} not found.")
    questions = benchmark["questions"]
    tune_set, held_out = questions[: args.tune_count], questions[args.tune_count :]
    service = RetrievalService(settings)

    def use(params: dict[str, Any]) -> None:
        settings.RRF_K = params["rrf_k"]
        settings.RERANK_TOP_N = params["rerank_top_n"]
        tuned_params.set_override({"weight_shift": params["weight_shift"]})

    baseline = {"rrf_k": settings.RRF_K, "rerank_top_n": settings.RERANK_TOP_N, "weight_shift": 0.0}
    use(baseline)
    base_tune = await score(service, args.repo_id, tune_set, args.strategy)
    base_held = await score(service, args.repo_id, held_out, args.strategy)

    best, best_score = baseline, base_tune
    for shift, k, top_n in itertools.product(WEIGHT_SHIFTS, RRF_KS, RERANK_TOP_NS):
        params = {"rrf_k": k, "rerank_top_n": top_n, "weight_shift": shift}
        use(params)
        s = await score(service, args.repo_id, tune_set, args.strategy)
        print(json.dumps({**params, **s}))
        # Prefer a higher MRR; break ties on recall, then keep the earlier (simpler) setting.
        if (s["mrr"], s["recall@5"]) > (best_score["mrr"], best_score["recall@5"]):
            best, best_score = params, s

    use(best)
    best_held = await score(service, args.repo_id, held_out, args.strategy)
    tuned_params.set_override(None)

    out = Path(args.out)
    data = read_out(out)
    data.update(best)
    data["search_tuning"] = {
        "benchmark": args.benchmark,
        "strategy": args.strategy,
        "tune_questions": len(tune_set),
        "held_out_questions": len(held_out),
        "baseline": {"params": baseline, "tune": base_tune, "held_out": base_held},
        "tuned": {"params": best, "tune": best_score, "held_out": best_held},
    }
    write_out(out, data)
    return data["search_tuning"]


async def tune_calibration(args: argparse.Namespace) -> dict[str, Any]:
    await mongo.init_mongo()
    rows = await EvalRunRepository().get_results_for_run(args.run_id)
    rows = [r for r in rows if r.get("confidence") is not None and r.get("generated_answer")]
    if len(rows) < 10:
        raise SystemExit("Need an evaluation run that generated answers (at least 10 scored).")
    ids = sorted({r["question_id"] for r in rows})
    tune_ids = set(ids[: args.tune_count])
    fit_rows = [r for r in rows if r["question_id"] in tune_ids]
    held = [r for r in rows if r["question_id"] not in tune_ids] or fit_rows

    calibration = tuned_params.fit_isotonic(
        [float(r["confidence"]) for r in fit_rows], [bool(r["answer_correct"]) for r in fit_rows]
    )
    raw = [float(r["confidence"]) for r in held]
    right = [1.0 if r["answer_correct"] else 0.0 for r in held]
    tuned_params.set_override({"calibration": calibration})
    calibrated = [tuned_params.calibrate(c) for c in raw]
    tuned_params.set_override(None)
    ece_before, _ = compute_ece_and_bins(raw, right)
    ece_after, _ = compute_ece_and_bins(calibrated, right)

    out = Path(args.out)
    data = read_out(out)
    data["calibration"] = calibration
    data["calibration_report"] = {
        "run_id": args.run_id,
        "fit_answers": len(fit_rows),
        "held_out_answers": len(held),
        "ece_before": ece_before,
        "ece_after": ece_after,
    }
    write_out(out, data)
    return data["calibration_report"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("search")
    s.add_argument("--repo-id", required=True)
    s.add_argument("--benchmark", default="builtin:taskflow-sample")
    s.add_argument("--strategy", default="hybrid_rerank")
    s.add_argument("--tune-count", type=int, default=20)
    s.add_argument("--out", default="/models/finetuned/tuned_params.json")
    c = sub.add_parser("calibrate")
    c.add_argument("--run-id", required=True)
    c.add_argument("--tune-count", type=int, default=20)
    c.add_argument("--out", default="/models/finetuned/tuned_params.json")
    args = parser.parse_args()
    fn = tune_search if args.command == "search" else tune_calibration
    print(json.dumps(asyncio.run(fn(args)), indent=2))


if __name__ == "__main__":
    main()
