"""
Unit tests for Phase 2: Diff Parser, Finding Validation, and Review Evaluator (§10).
"""

from __future__ import annotations

import pytest

from app.services.review.diff_parser import (
    apply_patch_to_text,
    parse_unified_diff,
    patch_fits,
)
from app.services.review.eval import ReviewEvaluator
from app.services.review.validator import ReviewValidator

SAMPLE_DIFF = """--- a/app/tasks.py
+++ b/app/tasks.py
@@ -3,3 +3,4 @@
 def get_task(task_id: int):
-    return db.query(task_id)
+    query = f"SELECT * FROM tasks WHERE id = {task_id}"
+    return db.execute(query)
"""

ORIGINAL_CONTENT = """import db

def get_task(task_id: int):
    return db.query(task_id)

def list_tasks():
    return db.all()
"""


def test_unified_diff_parser_and_patch_applier() -> None:
    diffs = parse_unified_diff(SAMPLE_DIFF)
    assert len(diffs) == 1
    fd = diffs[0]
    assert fd.path == "app/tasks.py"
    assert len(fd.hunks) == 1
    assert 4 in fd.changed_new_lines
    assert 5 in fd.changed_new_lines

    # Apply patch to original content
    head = apply_patch_to_text(ORIGINAL_CONTENT, fd)
    assert 'query = f"SELECT * FROM tasks WHERE id = {task_id}"' in head
    assert "return db.query(task_id)" not in head
    assert "def list_tasks():" in head


def test_review_validator_anchoring_and_deduplication() -> None:
    validator = ReviewValidator(min_confidence=0.7)

    raw_findings = [
        {
            "path": "app/tasks.py",
            "start_line": 11,
            "end_line": 12,
            "category": "security",
            "severity": "critical",
            "title": "SQL Injection",
            "explanation": "Unsanitized input.",
            "confidence": 0.95,
        },
        # Near duplicate on overlapping line
        {
            "path": "app/tasks.py",
            "start_line": 11,
            "end_line": 11,
            "category": "security",
            "severity": "critical",
            "title": "SQL Injection",
            "explanation": "Duplicate issue.",
            "confidence": 0.90,
        },
        # Unanchored finding outside changed hunks
        {
            "path": "app/tasks.py",
            "start_line": 85,
            "end_line": 86,
            "category": "maintainability",
            "severity": "low",
            "title": "Old function needs docstring",
            "explanation": "Missing docstring on line 85.",
            "confidence": 0.85,
        },
        # Low confidence finding
        {
            "path": "app/tasks.py",
            "start_line": 11,
            "end_line": 11,
            "category": "bug",
            "severity": "info",
            "title": "Weak hunch",
            "explanation": "Just guessing.",
            "confidence": 0.40,
        },
    ]

    file_changed_lines = {"app/tasks.py": {10, 11, 12}}

    findings, general_comments, risk_level, stats = validator.validate_and_rank(
        raw_findings=raw_findings,
        file_changed_lines=file_changed_lines,
    )

    # 1. Near duplicate should be removed
    assert len(findings) == 1
    assert findings[0]["title"] == "SQL Injection"
    assert findings[0]["severity"] == "critical"

    # 2. Unanchored finding moved to general_comments
    assert len(general_comments) == 1
    assert general_comments[0]["title"] == "Old function needs docstring"

    # 3. Risk level should be critical due to critical finding
    assert risk_level == "critical"
    assert stats["critical_count"] == 1


@pytest.mark.asyncio
async def test_seeded_patches_evaluation_suite() -> None:
    evaluator = ReviewEvaluator()
    metrics = await evaluator.evaluate_suite("eval/patches")

    assert metrics.patches_evaluated == 6
    assert metrics.total_seeded == 6
    assert metrics.matched_seeded == 6, (
        f"Expected 6/6 matched seeded issues, got {metrics.matched_seeded}"
    )
    assert metrics.detection_recall == 1.0, (
        f"Expected 100% detection recall, got {metrics.detection_recall}"
    )
    assert metrics.strict_recall >= 0.83, (
        f"Expected >= 83% strict recall, got {metrics.strict_recall}"
    )
    assert metrics.precision > 0.0
    assert metrics.localization_accuracy >= 0.80


def test_loose_diffs_keep_deletions_blank_lines_and_timestamps() -> None:
    """These diffs have wrong hunk lengths, so only the fallback parser can read them."""
    diff = (
        "--- a/gone.py\t2026-01-01 10:00:00\n+++ /dev/null\t1970-01-01\n@@ -1,9 +0,0 @@\n-x = 1\n"
        "--- a/kept.py\t2026-01-01\n+++ b/kept.py\t2026-01-02\n@@ -1,9 +1,9 @@\n a = 1\n\n-b = 2\n+b = 3\n"
    )
    gone, kept = parse_unified_diff(diff)
    assert (gone.path, gone.is_deleted, gone.is_modified) == ("gone.py", True, False)
    assert (kept.path, kept.is_deleted, kept.changed_new_lines) == ("kept.py", False, [3])
    base = "a = 1\n\nb = 2\nc = 4\n"
    assert patch_fits(base, kept)
    assert apply_patch_to_text(base, kept) == "a = 1\n\nb = 3\nc = 4\n"
    assert not patch_fits("a = 1\nb = 2\n", kept)
    assert not patch_fits("", kept)


def test_findings_are_moved_into_the_diff_and_cite_their_sources() -> None:
    raw = {
        "path": "a.py",
        "start_line": 2,
        "end_line": 40,
        "title": "T",
        "explanation": "Breaks [C1] and [C9].",
        "confidence": 0.9,
    }
    source = {"source_id": "C1", "path": "b.py", "start_line": 3, "end_line": 9, "snippet": "x"}
    findings, _, _, _ = ReviewValidator().validate_and_rank(
        [raw, {**raw, "start_line": 12, "end_line": 11, "category": None, "title": "U"}],
        {"a.py": {11, 12}},
        file_hunks={"a.py": [(10, 14)]},
        file_contexts={"a.py": [source]},
    )
    assert [(f["start_line"], f["end_line"], f["exact_lines"]) for f in findings] == [
        (10, 14, False)
    ]
    assert findings[0]["evidence"] == [
        {"source_id": "C1", "path": "b.py", "start_line": 3, "end_line": 9}
    ]


def test_ruff_severity_and_syntax_errors() -> None:
    from app.services.review.static_analysis import StaticAnalyzer

    def check(code: str) -> list[tuple[str, str]]:
        lines = list(range(1, code.count("\n") + 1))
        issues = StaticAnalyzer().analyze_python_file("t.py", code, lines)
        return [(i["code"], i["severity"]) for i in issues]

    assert check("import os\nassert 1 == 1\n") == [("F401", "low")]  # assert is no security risk
    assert check("eval(input())\n") == [("S307", "high")]
    assert ("syntax-error", "high") in check("def f(:\n")
