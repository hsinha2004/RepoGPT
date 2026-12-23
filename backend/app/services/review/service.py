"""
Core Review Service coordinating diff parsing, symbol mapping, LangGraph execution,
finding persistence, and export/publishing (§10).
"""

from __future__ import annotations

import os
from typing import Any

import structlog

from app.agents.review_graph import ReviewGraphRunner, ReviewGraphState
from app.core.config import Settings, get_settings
from app.core.errors import (
    AppError,
    BadRequestError,
    ConflictError,
    NotFoundError,
    PayloadTooLargeError,
)
from app.core.security import decrypt_secret, encrypt_secret
from app.db.repositories.chunks import ChunkRepository
from app.db.repositories.files import FileRepository
from app.db.repositories.graph import GraphRepository
from app.db.repositories.repos import RepositoryRepository
from app.db.repositories.reviews import ReviewRepository
from app.db.repositories.symbols import SymbolRepository
from app.services.llm.retry import describe_llm_error
from app.services.redaction.redactor import SecretRedactor
from app.services.review.context import ReviewContextBuilder
from app.services.review.diff_parser import apply_patch_to_text, parse_unified_diff, patch_fits
from app.services.review.github import GitHubReviewClient, parse_github_pr_url
from app.services.review.static_analysis import StaticAnalyzer
from app.services.review.validator import ReviewValidator
from app.services.users.github_token import load_user_github_pat

logger = structlog.get_logger(__name__)


class ReviewService:
    """
    Coordinates end-to-end pull request and diff review processing.
    """

    def __init__(
        self,
        review_repo: ReviewRepository,
        repo_repo: RepositoryRepository,
        file_repo: FileRepository,
        symbol_repo: SymbolRepository,
        runner: ReviewGraphRunner | None = None,
        context_builder: ReviewContextBuilder | None = None,
        static_analyzer: StaticAnalyzer | None = None,
        github_client: GitHubReviewClient | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.review_repo = review_repo
        self.repo_repo = repo_repo
        self.file_repo = file_repo
        self.symbol_repo = symbol_repo
        self.settings = settings or get_settings()
        self.runner = runner or ReviewGraphRunner(
            settings=self.settings,
            validator=ReviewValidator(min_confidence=self.settings.REVIEW_MIN_CONFIDENCE),
        )
        self.context_builder = context_builder or ReviewContextBuilder(
            symbol_repo,
            file_repo,
            graph_repo=GraphRepository(),
            chunk_repo=ChunkRepository(),
        )
        self.static_analyzer = static_analyzer or StaticAnalyzer()
        self.github_client = github_client or GitHubReviewClient()

    def read_snapshot_file(self, repo_doc: dict[str, Any], path: str) -> str:
        """Read a file of the indexed snapshot from disk (file docs do not store content)."""
        commit_sha = repo_doc.get("commit_sha")
        if not commit_sha:
            return ""
        root = os.path.realpath(
            os.path.join(self.settings.DATA_DIR, "snapshots", str(repo_doc["_id"]), commit_sha)
        )
        disk_path = os.path.realpath(os.path.join(root, path))
        if not disk_path.startswith(root + os.sep) or not os.path.isfile(disk_path):
            return ""
        try:
            with open(disk_path, encoding="utf-8", errors="replace") as fh:
                return fh.read()
        except OSError:
            return ""

    def validate_diff(self, diff_text: str) -> list[Any]:
        """Parse a unified diff and enforce the review size limits (§10.2)."""
        parsed_diffs = parse_unified_diff(diff_text)
        if not parsed_diffs:
            raise BadRequestError("No valid file diffs or hunks found in the patch.")
        if len(parsed_diffs) > self.settings.REVIEW_MAX_FILES:
            raise PayloadTooLargeError(
                f"Diff touches {len(parsed_diffs)} files; the limit is {self.settings.REVIEW_MAX_FILES}."
            )
        changed_lines = sum(pd.added_line_count + pd.deleted_line_count for pd in parsed_diffs)
        if changed_lines > self.settings.REVIEW_MAX_DIFF_LINES:
            raise PayloadTooLargeError(
                f"Diff changes {changed_lines} lines; the limit is {self.settings.REVIEW_MAX_DIFF_LINES}."
            )
        return parsed_diffs

    async def _require_repo(self, repo_id: str) -> dict[str, Any]:
        repo_doc = await self.repo_repo.get_by_id(repo_id)
        if not repo_doc:
            raise NotFoundError(f"Repository {repo_id} not found.")
        return repo_doc

    async def prepare_review_from_diff(
        self,
        repo_id: str,
        user_id: str,
        diff_text: str,
        patch_filename: str = "uploaded.patch",
    ) -> dict[str, Any]:
        """Validate an uploaded diff and store it as a pending review for the worker (§10.1)."""
        await self._require_repo(repo_id)
        self.validate_diff(diff_text)
        return await self.review_repo.create_review(
            repo_id=repo_id,
            user_id=user_id,
            source={"type": "upload", "patch_filename": patch_filename},
            # Only until the worker has used it, and without the secrets it may contain.
            extra={"diff_text": SecretRedactor().redact(diff_text).redacted_text},
        )

    async def prepare_review_from_pr(
        self,
        repo_id: str,
        user_id: str,
        pr_url: str,
        custom_token: str | None = None,
    ) -> dict[str, Any]:
        """Validate a PR URL and store a pending review; the worker fetches the PR (§10.1).

        A token typed into the review dialog is stored encrypted on the review and removed
        once the worker has used it. Without one the worker uses the user's saved PAT.
        """
        parsed_pr = parse_github_pr_url(pr_url)
        if not parsed_pr:
            raise BadRequestError(
                "Invalid GitHub pull request URL. Must be https://github.com/{owner}/{repo}/pull/{number}"
            )
        await self._require_repo(repo_id)
        pr_num = parsed_pr[2]
        extra: dict[str, Any] = {}
        if custom_token:
            extra["github_token_encrypted"] = encrypt_secret(custom_token)
        return await self.review_repo.create_review(
            repo_id=repo_id,
            user_id=user_id,
            source={
                "type": "github",
                "pr_number": pr_num,
                "pr_url": pr_url,
                "patch_filename": f"pr_{pr_num}.diff",
            },
            extra=extra,
        )

    async def _fetch_pr_input(
        self, review_doc: dict[str, Any], repo_doc: dict[str, Any]
    ) -> tuple[str, str, str, dict[str, Any]]:
        """Fetch a PR's diff and metadata.

        Returns (diff, title, description, where to report the commit status).
        """
        source = review_doc.get("source", {})
        parsed_pr = parse_github_pr_url(source.get("pr_url", ""))
        if not parsed_pr:
            raise BadRequestError("Could not parse the GitHub pull request URL.")
        owner, repo_name, pr_num = parsed_pr

        token: str | None = None
        if review_doc.get("github_token_encrypted"):
            try:
                token = decrypt_secret(review_doc["github_token_encrypted"]) or None
            except Exception:
                token = None
        if token is None:
            token = await load_user_github_pat(str(review_doc.get("user_id")))

        pr_details = await self.github_client.fetch_pr_details(owner, repo_name, pr_num, token)
        diff_text = await self.github_client.fetch_pr_diff(owner, repo_name, pr_num, token)

        indexed_commit = repo_doc.get("commit_sha")
        base_sha = pr_details.get("base", {}).get("sha")
        head_sha = pr_details.get("head", {}).get("sha")
        mismatch = bool(indexed_commit and base_sha and indexed_commit != base_sha)
        title = pr_details.get("title") or f"Pull request #{pr_num}"
        await self.review_repo.set_fields(
            str(review_doc["_id"]),
            {
                "source": {
                    **source,
                    "base_sha": base_sha,
                    "head_sha": head_sha,
                    "title": title,
                    "author": (pr_details.get("user") or {}).get("login"),
                },
                "indexed_commit_mismatch": mismatch,
            },
        )
        report_to = {"owner": owner, "repo": repo_name, "sha": head_sha, "custom_token": token}
        return diff_text, title, pr_details.get("body") or "", report_to

    async def _report_status(
        self,
        review_id: str,
        repo_doc: dict[str, Any],
        report_to: dict[str, Any],
        state: str,
        description: str,
    ) -> None:
        """Show the review next to the commit on GitHub when the repository asks for it."""
        wanted = (repo_doc.get("settings") or {}).get("commit_status")
        if not (wanted and report_to.get("sha") and report_to.get("custom_token")):
            return
        base_url = self.settings.APP_BASE_URL.rstrip("/")
        try:
            await self.github_client.set_commit_status(
                **report_to,
                state=state,
                description=description,
                target_url=f"{base_url}/app/repos/{repo_doc['_id']}/reviews?review={review_id}",
            )
        except AppError as exc:
            # The review itself is fine; the page says why GitHub does not show it.
            await self.review_repo.set_fields(review_id, {"commit_status_error": exc.message})

    async def execute_review(self, review_id: str) -> dict[str, Any]:
        """Run the review pipeline for a pending review (Celery ``review`` queue).

        Idempotent: a review that already finished is returned unchanged. Failures are
        recorded on the review with a readable message instead of propagating, so the UI
        always reaches a final state.
        """
        review_doc = await self.review_repo.get_by_id(review_id)
        if not review_doc:
            raise NotFoundError(f"Review {review_id} not found.")
        if review_doc.get("status") in {"completed", "failed"}:
            return review_doc

        await self.review_repo.set_fields(review_id, {"status": "running"})
        source = review_doc.get("source", {})
        repo_doc: dict[str, Any] = {}
        report_to: dict[str, Any] = {}
        try:
            repo_doc = await self._require_repo(str(review_doc["repo_id"]))
            if source.get("type") == "github":
                diff_text, title, description, report_to = await self._fetch_pr_input(
                    review_doc, repo_doc
                )
                await self._report_status(
                    review_id, repo_doc, report_to, "pending", "Review in progress"
                )
            else:
                diff_text = review_doc.get("diff_text", "")
                title = f"Review {source.get('patch_filename', 'uploaded.patch')}"
                description = ""
            parsed_diffs = self.validate_diff(SecretRedactor().redact(diff_text).redacted_text)
            result_state = await self._run_pipeline(
                review_id, repo_doc, parsed_diffs, title, description
            )
            risk_level = result_state.get("risk_level", "low")
            findings = result_state.get("validated_findings", [])
            updated = await self.review_repo.update_results(
                review_id=review_id,
                status="completed",
                risk_level=risk_level,
                stats=result_state.get("stats", {}),
                summary=result_state.get("summary", ""),
                file_walkthrough=result_state.get("file_walkthrough", []),
                findings=findings,
                general_comments=result_state.get("general_comments", []),
            )
            await self._report_status(
                review_id,
                repo_doc,
                report_to,
                "failure" if risk_level in ("high", "critical") else "success",
                f"Risk {risk_level}, {len(findings)} finding(s)",
            )
            return updated or review_doc
        except Exception as exc:
            llm_error = describe_llm_error(exc)
            if isinstance(exc, AppError):
                message = exc.message
            elif llm_error:
                message = llm_error[1]
            else:
                message = "The review failed unexpectedly."
            logger.error("review_execution_failed", review_id=review_id, error=str(exc))
            updated = await self.review_repo.update_results(
                review_id=review_id,
                status="failed",
                risk_level="low",
                stats={},
                summary="",
                file_walkthrough=[],
                findings=[],
                general_comments=[],
                error=message,
            )
            await self._report_status(
                review_id, repo_doc, report_to, "error", "The review could not be completed"
            )
            return updated or review_doc
        finally:
            await self.review_repo.set_fields(
                review_id, {}, unset=["github_token_encrypted", "diff_text"]
            )

    async def _run_pipeline(
        self,
        review_id: str,
        repo_doc: dict[str, Any],
        parsed_diffs: list[Any],
        title: str,
        description: str,
    ) -> dict[str, Any]:
        """Map hunks to symbols, gather context and static analysis, then run the review graph."""
        repo_id = str(repo_doc["_id"])
        diff_dicts: list[dict[str, Any]] = []
        file_contexts: dict[str, list[dict[str, Any]]] = {}
        file_symbols: dict[str, list[dict[str, Any]]] = {}
        static_results: dict[str, list[dict[str, Any]]] = {}
        redactor = SecretRedactor()

        for pd in parsed_diffs:
            path = pd.path
            # Redacted like the diff, so that the unchanged lines of both can be compared.
            base_content = (
                ""
                if pd.is_added
                else redactor.redact(
                    self.read_snapshot_file(repo_doc, pd.old_path or path)
                ).redacted_text
            )

            # Compute head content by applying patch (pure Python, §10.2). Empty when the patch
            # was made for another version of the file than the indexed one.
            head_content = (
                apply_patch_to_text(base_content, pd) if patch_fits(base_content, pd) else ""
            )

            # Map hunks to symbols via tree-sitter
            mapped_syms = await self.context_builder.map_symbols(
                repo_id=repo_id,
                path=path,
                head_content=head_content,
                file_diff=pd,
            )
            file_symbols[path] = mapped_syms

            # Retrieve context (callers, related tests, conventions)
            file_contexts[path] = await self.context_builder.retrieve_file_context(
                repo_id=repo_id,
                path=path,
                changed_symbols=mapped_syms,
            )

            # Run isolated static analysis on changed lines
            static_results[path] = (
                self.static_analyzer.analyze_python_file(
                    path=path,
                    head_content=head_content,
                    changed_lines=pd.changed_new_lines,
                )
                if self.settings.ENABLE_STATIC_ANALYSIS
                else []
            )

            diff_dicts.append(
                {
                    "path": path,
                    "old_path": pd.old_path,
                    "is_added": pd.is_added,
                    "is_deleted": pd.is_deleted,
                    "is_modified": pd.is_modified,
                    "added_line_count": pd.added_line_count,
                    "deleted_line_count": pd.deleted_line_count,
                    "changed_new_lines": pd.changed_new_lines,
                    "hunks": [
                        {
                            "old_start": h.old_start,
                            "old_length": h.old_length,
                            "new_start": h.new_start,
                            "new_length": h.new_length,
                            "raw_lines": h.raw_lines,
                            "added_lines": h.added_lines,
                            "deleted_lines": h.deleted_lines,
                        }
                        for h in pd.hunks
                    ],
                }
            )

        state: ReviewGraphState = {
            "repo_id": repo_id,
            "pr_title": title,
            "pr_description": description or f"Diff review of {len(parsed_diffs)} file(s)",
            "file_diffs": diff_dicts,
            "file_contexts": file_contexts,
            "file_symbols": file_symbols,
            "static_analysis_results": static_results,
        }
        logger.info("review_graph_started", review_id=review_id, files=len(diff_dicts))
        return dict(await self.runner.run(state))

    async def create_review_from_diff(
        self,
        repo_id: str,
        user_id: str,
        diff_text: str,
        patch_filename: str = "uploaded.patch",
    ) -> dict[str, Any]:
        """Create and run a diff review in-process (CLI, evaluation and tests)."""
        doc = await self.prepare_review_from_diff(repo_id, user_id, diff_text, patch_filename)
        return await self.execute_review(str(doc["_id"]))

    async def create_review_from_pr(
        self,
        repo_id: str,
        user_id: str,
        pr_url: str,
        custom_token: str | None = None,
    ) -> dict[str, Any]:
        """Create and run a PR review in-process (CLI, evaluation and tests)."""
        doc = await self.prepare_review_from_pr(repo_id, user_id, pr_url, custom_token)
        return await self.execute_review(str(doc["_id"]))

    async def publish_to_github(
        self,
        review_id: str,
        user_id: str,
        custom_token: str | None = None,
    ) -> dict[str, Any]:
        """
        Publishes accepted review findings to GitHub as a COMMENT review (§10.5).
        """
        review_doc = await self.review_repo.get_by_id(review_id)
        if not review_doc:
            raise NotFoundError(f"Review {review_id} not found.")

        source = review_doc.get("source", {})
        if source.get("type") != "github" or not source.get("pr_url"):
            raise BadRequestError(
                "Only reviews created from GitHub PRs can be published to GitHub."
            )

        parsed_pr = parse_github_pr_url(source["pr_url"])
        if not parsed_pr:
            raise BadRequestError("Could not parse GitHub PR URL.")

        owner, repo_name, pr_num = parsed_pr
        findings = review_doc.get("findings", [])
        accepted_findings = [f for f in findings if f.get("status") in {"accepted", "edited"}]

        if not accepted_findings:
            raise BadRequestError(
                "At least one accepted finding is required to publish review to GitHub."
            )

        if review_doc.get("published_to_github") or not await self.review_repo.claim_publish(
            review_id
        ):
            raise ConflictError(
                "This review has already been published to GitHub.", code="ALREADY_PUBLISHED"
            )
        try:
            res = await self.github_client.publish_review_comments(
                owner=owner,
                repo=repo_name,
                pull_number=pr_num,
                summary=review_doc.get("summary", ""),
                accepted_findings=accepted_findings,
                custom_token=custom_token,
                commit_id=source.get("head_sha"),
            )
        except Exception:
            await self.review_repo.release_publish(review_id)
            raise

        logger.info("review_published", review_id=review_id, user_id=user_id)
        gh_id = str(res.get("id", ""))
        gh_url = res.get("html_url", "")
        updated = await self.review_repo.mark_published(review_id, gh_id, gh_url)
        return updated or review_doc

    def export_markdown(self, review_doc: dict[str, Any]) -> str:
        """
        Exports a comprehensive markdown report for human sharing (§10.5).
        """
        lines = [
            f"# Code Review Report — {review_doc.get('source', {}).get('patch_filename', 'Pull Request')}",
            "",
            f"**Status:** `{review_doc.get('status', '').upper()}`  ",
            f"**Risk Level:** `{review_doc.get('risk_level', '').upper()}`  ",
            "",
            "## Summary",
            review_doc.get("summary", "No summary provided."),
            "",
            "## File Walkthrough",
        ]

        for item in review_doc.get("file_walkthrough", []):
            lines.append(
                f"- **`{item.get('path')}`**: +{item.get('added_lines', 0)} / -{item.get('deleted_lines', 0)} ({item.get('findings_count', 0)} findings)"
            )

        lines.extend(["", "## Actionable Findings", ""])
        for f in review_doc.get("findings", []):
            lines.extend(
                [
                    f"### [{f.get('severity', '').upper()}] {f.get('title')} ({f.get('category')})",
                    f"**File:** `{f.get('path')}` (Lines {f.get('start_line')}–{f.get('end_line')})  ",
                    f"**Status:** `{f.get('status', 'pending')}` | **Confidence:** {f.get('confidence', 0.8):.2f}",
                    "",
                    f.get("explanation", ""),
                    "",
                ]
            )
            if f.get("suggestion"):
                lines.extend([f"> **Suggestion:** {f.get('suggestion')}", ""])
            if f.get("suggested_code"):
                lines.extend(["```", f.get("suggested_code"), "```", ""])

        return "\n".join(lines)
