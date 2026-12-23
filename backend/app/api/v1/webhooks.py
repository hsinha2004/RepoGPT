"""
GitHub Webhook receiver for pull request and push events (§10.1, §11.13).

Validates the HMAC-SHA256 signature against the raw body, de-duplicates deliveries
(Redis, with a bounded in-memory fallback), and acts on every imported repository that
matches: a pull request is reviewed when `settings.auto_review` is on, and a push to the
followed branch starts a sync when `settings.auto_sync` is on.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from collections import OrderedDict
from typing import Any

import structlog
from fastapi import APIRouter, Header, HTTPException, Request, status

from app.core.config import get_settings
from app.core.errors import QuotaExceededError
from app.core.quotas import check_and_consume_quota
from app.db.mongo import get_collection
from app.db.redis import get_redis
from app.jobs.dispatch import request_auto_sync

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])

DELIVERY_TTL_SECONDS = 30 * 86400
_MAX_LOCAL_DELIVERIES = 10_000
_LOCAL_DELIVERIES: OrderedDict[str, None] = OrderedDict()


async def claim_delivery(delivery_id: str) -> bool:
    """Return True the first time a delivery ID is seen, False for repeats."""
    try:
        redis = get_redis()
        return bool(
            await redis.set(
                f"webhook:delivery:{delivery_id}", "1", nx=True, ex=DELIVERY_TTL_SECONDS
            )
        )
    except Exception:
        if delivery_id in _LOCAL_DELIVERIES:
            return False
        _LOCAL_DELIVERIES[delivery_id] = None
        while len(_LOCAL_DELIVERIES) > _MAX_LOCAL_DELIVERIES:
            _LOCAL_DELIVERIES.popitem(last=False)
        return True


async def release_delivery(delivery_id: str) -> None:
    """Forget a delivery that could not be handled, so "Redeliver" on GitHub works."""
    _LOCAL_DELIVERIES.pop(delivery_id, None)
    try:
        await get_redis().delete(f"webhook:delivery:{delivery_id}")
    except Exception as exc:
        logger.warning("webhook_release_failed", delivery=delivery_id, error=str(exc))


async def find_repos(full_name: str, setting: str) -> list[dict[str, Any]]:
    """Imported GitHub repositories matching owner/name with ``setting`` switched on."""
    if "/" not in full_name:
        return []
    owner, name = full_name.split("/", 1)
    cursor = get_collection("repositories").find(
        {
            "source.type": "github",
            "source.owner": {"$regex": f"^{re.escape(owner)}$", "$options": "i"},
            "source.name": {"$regex": f"^{re.escape(name)}$", "$options": "i"},
            f"settings.{setting}": True,
        }
    )
    return list(await cursor.to_list(length=20))


async def run_auto_review(repo: dict[str, Any], pr_url: str) -> None:
    """Queue a review of the PR owned by the repository owner (uses the owner's PAT).

    Findings stay inside RepoGPT; only the commit status is posted, and only when the
    repository's ``commit_status`` setting is on (§10.1).
    """
    from app.api.v1.reviews import start_review
    from app.db.repositories.files import FileRepository
    from app.db.repositories.repos import RepositoryRepository
    from app.db.repositories.reviews import ReviewRepository
    from app.db.repositories.symbols import SymbolRepository
    from app.services.review.service import ReviewService

    service = ReviewService(
        review_repo=ReviewRepository(),
        repo_repo=RepositoryRepository(),
        file_repo=FileRepository(),
        symbol_repo=SymbolRepository(),
    )
    owner_id = str(repo["owner_id"])
    await check_and_consume_quota(owner_id, "reviews")
    doc = await service.prepare_review_from_pr(
        repo_id=str(repo["_id"]), user_id=owner_id, pr_url=pr_url
    )
    await start_review(service, str(doc["_id"]))
    logger.info("webhook_auto_review_queued", repo_id=str(repo["_id"]), pr_url=pr_url)


async def handle_pull_request(payload: dict[str, Any]) -> dict[str, Any]:
    """Review the pull request for every imported repository with automatic review on."""
    action = payload.get("action")
    if action not in {"opened", "synchronize", "reopened"}:
        return {"status": "action_ignored", "action": action}

    pr_url = str((payload.get("pull_request") or {}).get("html_url") or "")
    full_name = str((payload.get("repository") or {}).get("full_name") or "")
    # The PR must belong to the repository named in the payload; otherwise a forged payload
    # could make an owner's token fetch any pull request.
    pr_in_repo = bool(full_name) and pr_url.lower().startswith(
        f"https://github.com/{full_name.lower()}/pull/"
    )
    started = 0
    for repo in await find_repos(full_name, "auto_review") if pr_in_repo else []:
        if repo.get("status") not in ("ready", "syncing"):
            continue
        try:
            await run_auto_review(repo, pr_url)
            started += 1
        except QuotaExceededError as exc:
            logger.warning("webhook_quota_used_up", repo_id=str(repo["_id"]), error=exc.message)
    return {
        "status": "enqueued" if started else "no_auto_review_repository",
        "action": action,
        "pr_url": pr_url,
        "reviews_started": started,
    }


async def handle_push(payload: dict[str, Any]) -> dict[str, Any]:
    """Sync every imported copy of the pushed branch that has automatic sync on."""
    repository = payload.get("repository") or {}
    branch = str(payload.get("ref") or "").removeprefix("refs/heads/")
    if payload.get("deleted"):
        return {"status": "branch_deleted_ignored"}
    started = 0
    for repo in await find_repos(str(repository.get("full_name") or ""), "auto_sync"):
        source = repo["source"]
        followed = (
            source.get("ref") or source.get("default_branch") or repository.get("default_branch")
        )
        if branch != followed or repo.get("commit_sha") == payload.get("after"):
            continue
        try:
            await request_auto_sync(repo)
            started += 1
        except QuotaExceededError as exc:
            logger.warning("webhook_quota_used_up", repo_id=str(repo["_id"]), error=exc.message)
    return {
        "status": "enqueued" if started else "no_auto_sync_repository",
        "syncs_started": started,
    }


@router.post("/github", status_code=status.HTTP_200_OK, summary="GitHub webhook")
async def github_webhook(
    request: Request,
    x_hub_signature_256: str | None = Header(None, alias="X-Hub-Signature-256"),
    x_github_event: str | None = Header(None, alias="X-GitHub-Event"),
    x_github_delivery: str | None = Header(None, alias="X-GitHub-Delivery"),
) -> dict[str, Any]:
    """Receives, verifies, and dispatches GitHub pull request and push events."""
    settings = get_settings()
    webhook_secret = settings.GITHUB_WEBHOOK_SECRET

    if not webhook_secret:
        raise HTTPException(status_code=500, detail="GITHUB_WEBHOOK_SECRET not configured.")

    if not x_hub_signature_256:
        raise HTTPException(status_code=401, detail="Missing X-Hub-Signature-256 signature header.")

    # 1. Read raw body for HMAC-SHA256 verification before JSON parsing (§11.13)
    raw_body = await request.body()
    if len(raw_body) > 10 * 1024 * 1024:  # 10 MB payload size cap
        raise HTTPException(status_code=413, detail="Webhook payload exceeds limit.")

    computed_sig = (
        "sha256=" + hmac.new(webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    )

    # Constant-time comparison (§11.6, §11.13)
    if not hmac.compare_digest(computed_sig, x_hub_signature_256):
        logger.warning("github_webhook_hmac_mismatch", delivery=x_github_delivery)
        raise HTTPException(status_code=401, detail="Invalid HMAC-SHA256 webhook signature.")

    # 2. Delivery deduplication (§10.1, §11.13)
    if x_github_delivery and not await claim_delivery(x_github_delivery):
        logger.info("github_webhook_duplicate_delivery", delivery=x_github_delivery)
        return {"status": "duplicate_ignored"}

    # 3. Hand the event to its handler
    handler = {"pull_request": handle_pull_request, "push": handle_push}.get(x_github_event or "")
    if handler is None:
        return {"status": "ignored_event", "event": str(x_github_event)}

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON payload: {exc}") from exc

    try:
        result = await handler(payload)
    except Exception as exc:
        logger.error("github_webhook_failed", delivery=x_github_delivery, error=str(exc))
        if x_github_delivery:
            await release_delivery(x_github_delivery)
        raise
    logger.info(
        "github_webhook_handled", event_type=x_github_event, delivery=x_github_delivery, **result
    )
    return result
