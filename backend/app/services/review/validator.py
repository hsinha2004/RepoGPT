"""
Review finding validation, deduplication, and risk scoring engine (§10.2, §10.3).
"""

from __future__ import annotations

import re
import uuid
from typing import Any

import structlog

logger = structlog.get_logger(__name__)

SEVERITY_WEIGHTS = {
    "critical": 5,
    "high": 4,
    "medium": 3,
    "low": 2,
    "info": 1,
}

VALID_CATEGORIES = {
    "bug",
    "security",
    "performance",
    "error_handling",
    "concurrency",
    "api_contract",
    "testing",
    "maintainability",
    "documentation",
}


def _text(value: Any) -> str | None:
    """The AI sometimes answers with a list of lines where text is expected."""
    if isinstance(value, list):
        value = "\n".join(str(v) for v in value)
    return str(value) if value else None


class ReviewValidator:
    """
    Validates, filters, dedupes, and ranks code review findings (§10.2).
    """

    def __init__(self, min_confidence: float = 0.65, max_findings: int = 30) -> None:
        self.min_confidence = min_confidence
        self.max_findings = max_findings

    def _normalize(
        self,
        item: dict[str, Any],
        changed_lines: set[int],
        hunks: list[tuple[int, int]],
        contexts: dict[str, dict[str, Any]],
    ) -> tuple[dict[str, Any], bool] | None:
        """One raw finding in the stored shape, and whether it touches a changed line.

        Returns None below the confidence threshold. Raises ValueError or TypeError when the
        finding cannot be used, for example because it has no line number.
        """
        first, last = int(item["start_line"]), int(item.get("end_line") or item["start_line"])
        start_line, end_line = min(first, last), max(first, last)
        confidence = min(1.0, max(0.0, float(item.get("confidence") or 0.8)))
        if confidence < self.min_confidence:
            return None

        anchored = any(ln in changed_lines for ln in range(start_line, end_line + 1))
        exact_lines = True
        for hunk_start, hunk_end in hunks if anchored else []:
            # GitHub only accepts comments inside one hunk of the diff.
            if start_line <= hunk_end and end_line >= hunk_start:
                exact_lines = hunk_start <= start_line and end_line <= hunk_end
                start_line, end_line = max(start_line, hunk_start), min(end_line, hunk_end)
                break

        category = str(item.get("category") or "bug").lower()
        if category not in VALID_CATEGORIES:
            category = "bug"
        severity = str(item.get("severity") or "medium").lower()
        if severity not in SEVERITY_WEIGHTS:
            severity = "medium"

        explanation = str(item.get("explanation") or "")
        cited = list(dict.fromkeys(re.findall(r"\[(C\d+)\]", explanation)))
        finding = {
            "id": str(uuid.uuid4())[:8],
            "path": item.get("path", ""),
            "start_line": start_line,
            "end_line": end_line,
            "exact_lines": exact_lines,
            "side": "RIGHT",
            "category": category,
            "severity": severity,
            "title": str(item.get("title") or "")[:80] or f"Potential {category} issue",
            "explanation": explanation,
            "suggestion": _text(item.get("suggestion")),
            "suggested_code": _text(item.get("suggested_code")),
            "evidence": [
                {k: contexts[c][k] for k in ("source_id", "path", "start_line", "end_line")}
                for c in cited
                if c in contexts
            ],
            "confidence": round(confidence, 2),
            "origin": "static" if item.get("origin") == "static" else "llm",
            "status": "pending",
            "user_note": None,
        }
        return finding, anchored

    def validate_and_rank(
        self,
        raw_findings: list[dict[str, Any]],
        file_changed_lines: dict[str, set[int]],
        file_hunks: dict[str, list[tuple[int, int]]] | None = None,
        file_contexts: dict[str, list[dict[str, Any]]] | None = None,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str, dict[str, int]]:
        """
        Validates findings against changed hunk lines and ranks them.
        Returns:
            (validated_findings, general_comments, risk_level, stats)
        """
        validated: list[dict[str, Any]] = []
        general_comments: list[dict[str, Any]] = []

        for item in raw_findings:
            path = item.get("path", "")
            try:
                normalized = self._normalize(
                    item,
                    file_changed_lines.get(path, set()),
                    (file_hunks or {}).get(path, []),
                    {c["source_id"]: c for c in (file_contexts or {}).get(path, [])},
                )
            except (KeyError, TypeError, ValueError) as exc:
                logger.warning("review_finding_skipped", path=path, error=str(exc))
                continue
            if normalized is None:
                continue
            finding, anchored = normalized
            if anchored:
                validated.append(finding)
            else:
                general_comments.append(
                    {
                        "path": path,
                        "title": finding["title"],
                        "comment": finding["explanation"],
                        "category": finding["category"],
                    }
                )

        # Deduplicate near-duplicates (same file, overlapping lines, similar title)
        deduped: list[dict[str, Any]] = []
        for f in validated:
            is_duplicate = False
            for d in deduped:
                if d["path"] == f["path"]:
                    # Line overlap
                    lines_overlap = not (
                        f["end_line"] < d["start_line"] or f["start_line"] > d["end_line"]
                    )
                    if lines_overlap and (
                        f["category"] == d["category"] or f["title"].lower() == d["title"].lower()
                    ):
                        is_duplicate = True
                        break
            if not is_duplicate:
                deduped.append(f)

        # Sort by (severity_weight * confidence) descending
        deduped.sort(
            key=lambda x: SEVERITY_WEIGHTS.get(x["severity"], 1) * x["confidence"],
            reverse=True,
        )

        # Cap at max_findings
        final_findings = deduped[: self.max_findings]

        # Calculate risk level
        risk_level = "low"
        severities = [f["severity"] for f in final_findings]
        if "critical" in severities:
            risk_level = "critical"
        elif "high" in severities or severities.count("medium") >= 4:
            risk_level = "high"
        elif "medium" in severities:
            risk_level = "medium"

        stats = {
            "findings_count": len(final_findings),
            "critical_count": severities.count("critical"),
            "high_count": severities.count("high"),
            "medium_count": severities.count("medium"),
            "low_count": severities.count("low"),
            "info_count": severities.count("info"),
        }

        return final_findings, general_comments, risk_level, stats
