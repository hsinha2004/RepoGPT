from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import yaml

from app.core.config import get_settings
from app.db.repositories.benchmarks import BenchmarkRepository, feedback_benchmark
from app.db.repositories.eval_runs import EvalRunRepository
from app.db.repositories.repos import RepositoryRepository
from app.jobs.runtime import run_async_job
from app.services.eval.report import EvalReportExporter
from app.services.eval.runner import EvaluationRunner


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="RepoGPT Evaluation Runner CLI (§14.3)")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Run benchmark evaluation")
    run_parser.add_argument(
        "--benchmark",
        type=str,
        default="eval/benchmarks/sample_repo.yaml",
        help="Path to a benchmark YAML/JSON file, or 'feedback': the questions about this "
        "repository whose answers users marked down",
    )
    run_parser.add_argument(
        "--strategies",
        type=str,
        default="all",
        help="Comma-separated strategies or 'all' (keyword,vector,hybrid,hybrid_rerank,auto)",
    )
    run_parser.add_argument(
        "--generate",
        action="store_true",
        default=True,
        help="Generate answers and evaluate citations/correctness",
    )
    run_parser.add_argument(
        "--no-generate",
        dest="generate",
        action="store_false",
        help="Evaluate retrieval only without generating answers",
    )
    run_parser.add_argument(
        "--repo-id",
        type=str,
        required=True,
        help="ID of the indexed repository the benchmark is about (from its dashboard URL)",
    )
    run_parser.add_argument(
        "--out",
        type=str,
        default="results/",
        help="Output directory for reports and results",
    )

    report_parser = subparsers.add_parser("report", help="Export evaluation report")
    report_parser.add_argument(
        "--out",
        type=str,
        default="docs/report/results/",
        help="Output directory for reports",
    )
    report_parser.add_argument(
        "--run-id",
        type=str,
        default=None,
        help="Target evaluation run ID (defaults to latest run)",
    )
    reviews_parser = subparsers.add_parser("reviews", help="Review the patches in eval/patches")
    reviews_parser.add_argument(
        "--repo-id",
        type=str,
        default=None,
        help="ID of the imported TaskFlow sample: adds the context a real review gets",
    )
    return parser.parse_args()


async def execute_cli(args: argparse.Namespace) -> None:
    settings = get_settings()
    benchmark_repo = BenchmarkRepository()
    if args.benchmark == "feedback":
        b_id = feedback_benchmark(args.repo_id)
        found = await benchmark_repo.get_benchmark(b_id)
        if not found or not found["questions"]:
            raise SystemExit(
                "No questions yet. They come from answers marked with thumbs down where the user "
                "also chose the file with the right answer."
            )
        benchmark_data: dict[str, Any] = found
    else:
        benchmark_path = Path(args.benchmark)
        if not benchmark_path.exists():
            raise FileNotFoundError(f"Benchmark file {args.benchmark} not found.")
        with open(benchmark_path, encoding="utf-8") as f:
            benchmark_data = yaml.safe_load(f)
        b_id = f"builtin:{benchmark_data.get('name', 'benchmark')}"

    # Determine strategies
    if args.strategies == "all":
        strategies = ["keyword", "vector", "hybrid", "hybrid_rerank", "auto"]
    else:
        strategies = [s.strip() for s in args.strategies.split(",") if s.strip()]

    # Find repo
    repo_id = args.repo_id
    repo_repo = RepositoryRepository()
    repo = await repo_repo.get_by_id(repo_id)
    if not repo:
        raise SystemExit(f"No repository with id {repo_id}.")

    eval_repo = EvalRunRepository()

    run_doc = await eval_repo.create_run(
        repo_id=repo_id,
        benchmark_id=b_id,
        user_id="cli_user",
        repo_name=repo.get("display_name", ""),
        benchmark_name=benchmark_data.get("name", "Benchmark"),
        strategies=strategies,
        generate_answers=args.generate,
    )
    run_id = str(run_doc["id"])

    runner = EvaluationRunner(
        settings=settings,
        eval_repo=eval_repo,
        benchmark_repo=benchmark_repo,
        repo_repo=repo_repo,
    )

    print(f"Starting evaluation run {run_id} on {benchmark_data.get('name')}...")
    print(f"Strategies: {', '.join(strategies)} | Generate answers: {args.generate}")

    res = await runner.run_evaluation(
        run_id=run_id,
        repo_id=repo_id,
        benchmark_id=b_id,
        strategies=strategies,
        generate_answers=args.generate,
    )

    completed_run = await eval_repo.get_run(run_id) or run_doc
    q_results = await eval_repo.get_results_for_run(run_id)

    # Export results
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    md_report = EvalReportExporter.to_markdown(completed_run, q_results)
    csv_report = EvalReportExporter.to_csv(q_results)
    json_report = EvalReportExporter.to_json(completed_run, q_results)

    with open(out_dir / "report.md", "w", encoding="utf-8") as f:
        f.write(md_report)
    with open(out_dir / "results.csv", "w", encoding="utf-8") as f:
        f.write(csv_report)
    with open(out_dir / "results.json", "w", encoding="utf-8") as f:
        f.write(json_report)

    print(f"\nEvaluation finished! Reports generated in {out_dir.resolve()}/")
    print("\nStrategy Summary:")
    for strat, m in res.get("strategy_metrics", {}).items():
        print(
            f"  [{strat:14}] Hit@5: {m.get('hit_at_5', 0):.2f} | "
            f"MRR: {m.get('mrr', 0):.2f} | "
            f"nDCG@10: {m.get('ndcg_at_10', 0):.2f} | "
            f"Accuracy: {m.get('answer_correctness', 0):.2f} | "
            f"p50: {m.get('latency_p50_ms', 0):.0f}ms"
        )


async def execute_report(args: argparse.Namespace) -> None:
    eval_repo = EvalRunRepository()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    run = None
    if args.run_id:
        run = await eval_repo.get_run(args.run_id)
    else:
        runs = await eval_repo.list_runs(limit=1)
        if runs:
            run = runs[0]

    if not run:
        # Never write placeholder numbers: a report must come from a real run (§14.3).
        raise SystemExit(
            "No evaluation run found. Run `python -m app.services.eval.cli run ...` first, "
            "or pass --run-id."
        )
    run_data: dict[str, Any] = run
    q_results = await eval_repo.get_results_for_run(str(run["id"]))

    md_report = EvalReportExporter.to_markdown(run_data, q_results)
    csv_report = EvalReportExporter.to_csv(q_results)
    json_report = EvalReportExporter.to_json(run_data, q_results)

    with open(out_dir / "report.md", "w", encoding="utf-8") as f:
        f.write(md_report)
    with open(out_dir / "results.csv", "w", encoding="utf-8") as f:
        f.write(csv_report)
    with open(out_dir / "results.json", "w", encoding="utf-8") as f:
        f.write(json_report)

    print(f"Evaluation report successfully written to {out_dir.resolve()}/")


async def execute_reviews(args: argparse.Namespace) -> None:
    from app.services.review.eval import ReviewEvaluator

    metrics = await ReviewEvaluator().evaluate_suite(repo_id=args.repo_id)
    print(metrics.model_dump_json(indent=2))


def main() -> None:
    # The CLI runs outside the API, so it opens (and closes) its own Mongo, Redis and LLM
    # clients the way the Celery tasks do.
    args = parse_args()
    if args.command == "run":
        run_async_job(execute_cli, args)
    elif args.command == "report":
        run_async_job(execute_report, args)
    elif args.command == "reviews":
        run_async_job(execute_reviews, args)


if __name__ == "__main__":
    main()
