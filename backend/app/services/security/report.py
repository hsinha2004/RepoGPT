"""Builds the security check report: scan the snapshot, then a plain-English AI summary."""

from __future__ import annotations

from datetime import UTC, datetime

import anyio
import structlog

from app.schemas.security import SecurityCheckResponse
from app.services.llm.base import ChatMessage, LLMProvider
from app.services.security.check import (
    findings_to_dicts,
    scan,
    template_summary,
    verdict,
    walk_snapshot,
)

logger = structlog.get_logger(__name__)

SUMMARY_PROMPT = (
    "You explain code security results to someone who builds apps with AI tools and does not "
    "read code. Using ONLY the check results below, write 3-4 short sentences in plain English: "
    "say whether it is safe to deploy, name the most important thing to fix first and why it "
    "matters in everyday terms. Only talk about results marked URGENT, SHOULD_FIX or TIP; if "
    "there are none, say the checks found nothing and do not invent problems or advice. "
    "No jargon, no code, no markdown, no headings."
)


async def build_report(
    repo_id: str,
    commit_sha: str | None,
    snapshot_dir: str,
    llm: LLMProvider | None,
    model: str,
    max_files: int,
    max_bytes: int,
) -> SecurityCheckResponse:
    # Disk reads and regexes over a whole repo take seconds: keep them off the event loop.
    files = await anyio.to_thread.run_sync(walk_snapshot, snapshot_dir, max_files, max_bytes)
    findings = await anyio.to_thread.run_sync(scan, files)
    v = verdict(findings)

    summary, by_ai = template_summary(findings), False
    if llm is not None:
        # Only titles and counts leave the server: no code, paths or secret values.
        results = "\n".join(
            f"- [{'OK' if f.passed else f.severity.upper()}] {f.title}" for f in findings
        )
        try:
            res = await llm.complete(
                [
                    ChatMessage(role="system", content=SUMMARY_PROMPT),
                    ChatMessage(role="user", content=f"Verdict: {v['headline']}\n{results}"),
                ],
                model=model,
                max_tokens=300,
                temperature=0.2,
                timeout=30,
            )
            if res.text.strip():
                summary, by_ai = res.text.strip(), True
        except Exception as exc:  # the checks stand on their own when the AI is offline
            logger.warning("security_summary_llm_failed", error=str(exc))

    return SecurityCheckResponse.model_validate(
        {
            "repo_id": repo_id,
            "commit_sha": commit_sha,
            "files_checked": len(files),
            "verdict": v,
            "summary": summary,
            "summary_by_ai": by_ai,
            "findings": findings_to_dicts(findings),
            "checked_at": datetime.now(UTC).isoformat(),
        }
    )
