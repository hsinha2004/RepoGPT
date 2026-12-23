"""
Benchmark of the code review: patches with one known bug each, and patches without a bug (§10.6).
"""

from __future__ import annotations

import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

import yaml

from app.agents.review_graph import ReviewGraphRunner, ReviewGraphState
from app.db.repositories.files import FileRepository
from app.db.repositories.repos import RepositoryRepository
from app.db.repositories.reviews import ReviewRepository
from app.db.repositories.symbols import SymbolRepository
from app.schemas.review import ReviewEvalMetrics
from app.services.review.diff_parser import parse_unified_diff
from app.services.review.service import ReviewService

LINE_TOLERANCE = 3  # a finding this close to the bug still points at it


class ReviewEvaluator:
    def __init__(self, runner: ReviewGraphRunner | None = None) -> None:
        self.runner = runner or ReviewGraphRunner()

    async def _review(self, diff_text: str, repo_id: str | None) -> list[dict[str, Any]]:
        parsed = parse_unified_diff(diff_text)
        if repo_id:
            # As in the product: with callers, tests, changed symbols and Ruff.
            repo_repo = RepositoryRepository()
            repo = await repo_repo.get_by_id(repo_id)
            if not repo:
                raise ValueError(f"No repository with id {repo_id}.")
            service = ReviewService(
                ReviewRepository(), repo_repo, FileRepository(), SymbolRepository(), self.runner
            )
            result = await service.run_pipeline("benchmark", repo, parsed, "", "")
        else:
            state: ReviewGraphState = {"file_diffs": [asdict(pd) for pd in parsed]}
            result = dict(await self.runner.run(state))
        return list(result.get("validated_findings", []))

    async def evaluate_suite(
        self, patches_dir: str = "eval/patches", repo_id: str | None = None
    ) -> ReviewEvalMetrics:
        """Reviews every patch of expected.yaml. With repo_id (TaskFlow), like the product does."""
        folder = next((p for p in (Path(patches_dir), Path("..", patches_dir)) if p.is_dir()), None)
        if folder is None:
            raise FileNotFoundError(f"No benchmark patches in {patches_dir}")
        patches = yaml.safe_load((folder / "expected.yaml").read_text(encoding="utf-8"))["patches"]

        details: list[dict[str, Any]] = []
        changed_lines = 0
        start_time = time.perf_counter()
        for patch in patches:
            diff_text = (folder / patch["file"]).read_text(encoding="utf-8")
            changed_lines += sum(
                pd.added_line_count + pd.deleted_line_count for pd in parse_unified_diff(diff_text)
            )
            findings = await self._review(diff_text, repo_id)
            seeded = "start_line" in patch
            hits = [
                f
                for f in findings
                if seeded
                and f["path"] == patch["target_file"]
                and f["end_line"] >= patch["start_line"] - LINE_TOLERANCE
                and f["start_line"] <= patch["end_line"] + LINE_TOLERANCE
            ]
            details.append(
                {
                    "id": patch["id"],
                    "seeded": seeded,
                    "found": bool(hits),
                    "right_category": any(f["category"] in patch["category"] for f in hits),
                    "line_error": abs(hits[0]["start_line"] - patch["start_line"])
                    if hits
                    else None,
                    "right_findings": len(hits),
                    # The titles are here for a person to check: a finding on the right line can
                    # still describe something else.
                    "findings": [
                        f"{f['start_line']}-{f['end_line']} {f['category']}: {f['title']}"
                        for f in findings
                    ],
                }
            )

        seeded_rows = [d for d in details if d["seeded"]]
        clean_rows = [d for d in details if not d["seeded"]]
        total_findings = sum(len(d["findings"]) for d in details)
        right_findings = sum(d["right_findings"] for d in details)
        line_errors = [d["line_error"] for d in details if d["line_error"] is not None]
        found = sum(d["found"] for d in seeded_rows)

        def share(part: float, whole: int, empty: float = 0.0) -> float:
            return round(part / whole, 4) if whole else empty

        return ReviewEvalMetrics(
            detection_recall=share(found, len(seeded_rows)),
            strict_recall=share(sum(d["right_category"] for d in seeded_rows), len(seeded_rows)),
            precision=share(right_findings, total_findings),
            localization_accuracy=share(
                sum(e <= LINE_TOLERANCE for e in line_errors), len(line_errors), empty=1.0
            ),
            false_positives_per_100_lines=round(
                (total_findings - right_findings) / max(1, changed_lines) * 100, 2
            ),
            total_seeded=len(seeded_rows),
            matched_seeded=found,
            clean_patches=len(clean_rows),
            clean_patches_flagged=sum(bool(d["findings"]) for d in clean_rows),
            total_findings=total_findings,
            latency_ms=round((time.perf_counter() - start_time) * 1000, 2),
            patches_evaluated=len(patches),
            details=details,
        )
