"""
FastAPI endpoints for Phase 2: Pull Request Code Review (§10, §12.6).

Every review endpoint is scoped to the review's repository: reading needs viewer access,
changing findings or publishing needs editor access. Foreign and missing reviews both return
404 so review IDs cannot be enumerated (§7.5).
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response, status
from starlette.datastructures import UploadFile

from app.core.config import get_settings
from app.core.deps import get_accessible_repo, get_current_user, require_repo_access
from app.core.errors import BadRequestError, NotFoundError, PayloadTooLargeError
from app.core.quotas import check_and_consume_quota
from app.db.repositories.files import FileRepository
from app.db.repositories.repos import RepositoryRepository
from app.db.repositories.reviews import ReviewRepository
from app.db.repositories.symbols import SymbolRepository
from app.jobs.dispatch import enqueue
from app.schemas.review import (
    PublishReviewRequest,
    ReviewFindingBulkUpdate,
    ReviewFindingUpdate,
    ReviewResponse,
)
from app.services.review.github import parse_github_pr_url
from app.services.review.service import ReviewService
from app.services.users.github_token import decrypt_user_pat


async def require_review_feature() -> None:
    """Hide all Phase 2 routes when FEATURE_PR_REVIEW is disabled."""
    if not get_settings().FEATURE_PR_REVIEW:
        raise NotFoundError("Code review is disabled on this server.", code="FEATURE_DISABLED")


router = APIRouter(tags=["reviews"], dependencies=[Depends(require_review_feature)])

MAX_DIFF_UPLOAD_BYTES = 5 * 1024 * 1024


def get_review_repository() -> ReviewRepository:
    return ReviewRepository()


def get_review_service(
    review_repo: ReviewRepository = Depends(get_review_repository),
) -> ReviewService:
    return ReviewService(
        review_repo=review_repo,
        repo_repo=RepositoryRepository(),
        file_repo=FileRepository(),
        symbol_repo=SymbolRepository(),
    )


def user_github_token(user: dict[str, Any]) -> str | None:
    """Decrypt the user's stored GitHub PAT, if any."""
    return decrypt_user_pat(user)


async def start_review(review_service: ReviewService, review_id: str) -> dict[str, Any]:
    """Queue the review on the ``review`` worker queue and return its current document."""
    from app.jobs.tasks import review_task

    async def mark_failed(message: str) -> None:
        await review_service.review_repo.set_fields(
            review_id, {"status": "failed", "error": message}
        )

    await enqueue(
        review_task,
        inline=lambda: review_service.execute_review(review_id),
        on_dispatch_failure=mark_failed,
        review_id=review_id,
    )
    doc = await review_service.review_repo.get_by_id(review_id)
    if not doc:
        raise NotFoundError("Review not found", code="REVIEW_NOT_FOUND")
    return doc


async def get_review_for_user(
    review_id: str,
    user: dict[str, Any],
    review_repo: ReviewRepository,
    min_role: str = "viewer",
) -> dict[str, Any]:
    """Load a review the user may access through its repository; 404 otherwise."""
    doc = await review_repo.get_by_id(review_id)
    if not doc:
        raise NotFoundError("Review not found", code="REVIEW_NOT_FOUND")
    try:
        await get_accessible_repo(str(doc["repo_id"]), user, min_role)
    except NotFoundError:
        raise NotFoundError("Review not found", code="REVIEW_NOT_FOUND") from None
    return doc


def _format_review_response(doc: dict[str, Any]) -> dict[str, Any]:
    decisions = [f.get("status", "pending") for f in doc.get("findings", [])]
    return {
        "id": str(doc["_id"]),
        "repo_id": str(doc["repo_id"]),
        "user_id": str(doc["user_id"]),
        "source": doc.get("source", {}),
        "status": doc.get("status", "pending"),
        "risk_level": doc.get("risk_level", "low"),
        "stats": {
            **doc.get("stats", {}),
            "accepted_count": sum(d in ("accepted", "edited") for d in decisions),
            "rejected_count": decisions.count("rejected"),
        },
        "summary": doc.get("summary", ""),
        "file_walkthrough": doc.get("file_walkthrough", []),
        "findings": doc.get("findings", []),
        "general_comments": doc.get("general_comments", []),
        "published_to_github": doc.get("published_to_github", False),
        "github_review_id": doc.get("github_review_id"),
        "github_review_url": doc.get("github_review_url"),
        "error": doc.get("error"),
        "commit_status_error": doc.get("commit_status_error"),
        "indexed_commit_mismatch": doc.get("indexed_commit_mismatch", False),
        "created_at": doc.get("created_at", "").isoformat()
        if hasattr(doc.get("created_at"), "isoformat")
        else str(doc.get("created_at", "")),
        "updated_at": doc.get("updated_at", "").isoformat()
        if hasattr(doc.get("updated_at"), "isoformat")
        else str(doc.get("updated_at", "")),
    }


@router.post(
    "/repos/{repo_id}/reviews",
    response_model=ReviewResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a code review from a PR URL or diff upload",
)
async def create_review(
    repo_id: str,
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
    _repo_access: dict[str, Any] = Depends(require_repo_access("editor")),
    review_service: ReviewService = Depends(get_review_service),
) -> dict[str, Any]:
    """Validate the input, store a pending review and queue it (§10.1).

    The response is the pending review; poll ``GET /reviews/{review_id}`` until its status is
    ``completed`` or ``failed``.
    """
    user_id = str(current_user["_id"])
    content_type = request.headers.get("content-type", "")

    if "multipart/form-data" in content_type:
        form = await request.form()
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise BadRequestError("Patch file required for multipart diff review.")
        diff_bytes = await file.read(MAX_DIFF_UPLOAD_BYTES + 1)
        if len(diff_bytes) > MAX_DIFF_UPLOAD_BYTES:
            raise PayloadTooLargeError("Diff upload exceeds the 5 MB limit.")
        diff_text = diff_bytes.decode("utf-8", errors="replace")
        filename = file.filename or "uploaded.patch"

        # Validate first so a malformed patch does not use up a daily review.
        review_service.validate_diff(diff_text)
        await check_and_consume_quota(user_id, "reviews")
        review_doc = await review_service.prepare_review_from_diff(
            repo_id=repo_id,
            user_id=user_id,
            diff_text=diff_text,
            patch_filename=filename,
        )
    else:
        try:
            body = await request.json()
        except Exception:
            body = {}
        pr_url = body.get("pr_url") if isinstance(body, dict) else None
        if not pr_url:
            raise BadRequestError("pr_url string or multipart .diff file required.")

        if not parse_github_pr_url(pr_url):
            raise BadRequestError(
                "Invalid GitHub pull request URL. Must be https://github.com/{owner}/{repo}/pull/{number}"
            )
        await check_and_consume_quota(user_id, "reviews")
        # Only a token typed into the dialog is stored (encrypted) with the review; otherwise
        # the worker loads the user's saved PAT itself.
        review_doc = await review_service.prepare_review_from_pr(
            repo_id=repo_id,
            user_id=user_id,
            pr_url=pr_url,
            custom_token=body.get("github_token") or None,
        )

    started = await start_review(review_service, str(review_doc["_id"]))
    return _format_review_response(started)


@router.get(
    "/repos/{repo_id}/reviews",
    response_model=list[ReviewResponse],
    summary="List reviews for repository",
)
async def list_reviews(
    repo_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    _repo_access: dict[str, Any] = Depends(require_repo_access("viewer")),
    review_repo: ReviewRepository = Depends(get_review_repository),
) -> list[dict[str, Any]]:
    """Lists past code reviews for the repository."""
    docs = await review_repo.list_for_repo(repo_id, limit=limit)
    return [_format_review_response(d) for d in docs]


@router.get(
    "/reviews/{review_id}",
    response_model=ReviewResponse,
    summary="Get code review details and findings",
)
async def get_review(
    review_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    review_repo: ReviewRepository = Depends(get_review_repository),
) -> dict[str, Any]:
    """Retrieves review walkthrough, findings, and risk scoring."""
    doc = await get_review_for_user(review_id, current_user, review_repo, "viewer")
    return _format_review_response(doc)


@router.patch(
    "/reviews/{review_id}/findings/{finding_id}",
    response_model=ReviewResponse,
    summary="Accept, reject, or edit review finding",
)
async def update_finding(
    review_id: str,
    finding_id: str,
    payload: ReviewFindingUpdate,
    current_user: dict[str, Any] = Depends(get_current_user),
    review_service: ReviewService = Depends(get_review_service),
) -> dict[str, Any]:
    """Updates finding acceptance status or modifies title, severity, or notes."""
    await get_review_for_user(review_id, current_user, review_service.review_repo, "editor")

    updated = await review_service.review_repo.update_finding(
        review_id=review_id,
        finding_id=finding_id,
        updates=payload.model_dump(exclude_unset=True),
    )
    if not updated:
        raise NotFoundError("Finding not found in review", code="FINDING_NOT_FOUND")

    return _format_review_response(updated)


@router.post(
    "/reviews/{review_id}/findings/bulk",
    response_model=ReviewResponse,
    summary="Accept or reject several findings at once",
)
async def bulk_update_findings(
    review_id: str,
    payload: ReviewFindingBulkUpdate,
    current_user: dict[str, Any] = Depends(get_current_user),
    review_service: ReviewService = Depends(get_review_service),
) -> dict[str, Any]:
    """Apply one status (and optional note) to a set of findings in a single write (§10.5)."""
    await get_review_for_user(review_id, current_user, review_service.review_repo, "editor")
    updates: dict[str, Any] = {"status": payload.status}
    if payload.note is not None:
        updates["user_note"] = payload.note
    updated = await review_service.review_repo.update_findings(
        review_id=review_id,
        finding_ids=list(dict.fromkeys(payload.finding_ids)),
        updates=updates,
    )
    if not updated:
        raise NotFoundError(
            "One or more findings were not found in this review", code="FINDING_NOT_FOUND"
        )
    return _format_review_response(updated)


@router.post(
    "/reviews/{review_id}/publish",
    response_model=ReviewResponse,
    summary="Publish accepted review comments to GitHub",
)
async def publish_review(
    review_id: str,
    payload: PublishReviewRequest = PublishReviewRequest(),
    current_user: dict[str, Any] = Depends(get_current_user),
    review_service: ReviewService = Depends(get_review_service),
) -> dict[str, Any]:
    """Publishes accepted review findings to GitHub as a COMMENT review (§10.5)."""
    await get_review_for_user(review_id, current_user, review_service.review_repo, "editor")

    # Comments are posted as the reviewing user: an explicitly supplied token or their saved PAT.
    # The server's GITHUB_TOKEN is never used, so nobody can post under the operator's account.
    token = payload.github_token or user_github_token(current_user)
    if not token:
        raise BadRequestError(
            "Add a GitHub personal access token in Settings (or enter one) to publish reviews."
        )
    published = await review_service.publish_to_github(
        review_id=review_id,
        user_id=str(current_user["_id"]),
        custom_token=token,
    )
    return _format_review_response(published)


@router.get(
    "/reviews/{review_id}/export",
    summary="Export review report as Markdown or JSON",
)
async def export_review(
    review_id: str,
    format: str = Query(default="markdown", pattern="^(markdown|json)$"),
    current_user: dict[str, Any] = Depends(get_current_user),
    review_service: ReviewService = Depends(get_review_service),
) -> Response:
    """Exports review report as downloadable Markdown or JSON."""
    doc = await get_review_for_user(review_id, current_user, review_service.review_repo, "viewer")

    if format == "json":
        return Response(
            content=json.dumps(_format_review_response(doc), indent=2, default=str),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="review_{review_id}.json"'},
        )

    md_content = review_service.export_markdown(doc)
    return Response(
        content=md_content,
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="review_{review_id}.md"'},
    )
