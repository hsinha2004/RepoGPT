"""
GitHub Webhook receiver for automated pull request events (§10.1, §11.13).

Validates the HMAC-SHA256 signature against the raw body, de-duplicates deliveries
(Redis, with a bounded in-memory fallback), and starts an automatic review for every
indexed repository that matches the PR's repository and has `settings.auto_review` on.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from collections import OrderedDict
from typing import Any

import structlog
from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request, status

from app.core.config import get_settings
from app.db.mongo import get_collection
from app.db.redis import get_redis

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


async def find_auto_review_repos(full_name: str) -> list[dict[str, Any]]:
    """Indexed GitHub repositories matching owner/name with automatic review enabled."""
    if "/" not in full_name:
        return []
    owner, name = full_name.split("/", 1)
    try:
        cursor = get_collection("repositories").find(
            {
                "source.type": "github",
                "source.owner": {"$regex": f"^{re.escape(owner)}$", "$options": "i"},
                "source.name": {"$regex": f"^{re.escape(name)}$", "$options": "i"},
                "settings.auto_review": True,
                "status": "ready",
            }
        )
        return list(await cursor.to_list(length=20))
    except Exception as exc:
        logger.warning("webhook_repo_lookup_failed", error=str(exc))
        return []


async def run_auto_review(repo: dict[str, Any], pr_url: str) -> None:
    """Queue a review of the PR owned by the repository owner (uses the owner's PAT).

    Results stay inside RepoGPT; nothing is posted to GitHub automatically (§10.1).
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
    try:
        doc = await service.prepare_review_from_pr(
            repo_id=str(repo["_id"]), user_id=str(repo["owner_id"]), pr_url=pr_url
        )
        await start_review(service, str(doc["_id"]))
        logger.info("webhook_auto_review_queued", repo_id=str(repo["_id"]), pr_url=pr_url)
    except Exception as exc:
        logger.warning("webhook_auto_review_failed", repo_id=str(repo["_id"]), error=str(exc))


@router.post("/github", status_code=status.HTTP_200_OK, summary="GitHub Pull Request Webhook")
async def github_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_hub_signature_256: str | None = Header(None, alias="X-Hub-Signature-256"),
    x_github_event: str | None = Header(None, alias="X-GitHub-Event"),
    x_github_delivery: str | None = Header(None, alias="X-GitHub-Delivery"),
) -> dict[str, Any]:
    """Receives, verifies, and dispatches GitHub pull request webhook events."""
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

    # 3. Handle pull_request events
    if x_github_event != "pull_request":
        return {"status": "ignored_event", "event": str(x_github_event)}

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON payload: {exc}") from exc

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
    repos = await find_auto_review_repos(full_name) if pr_in_repo else []

    for repo in repos:
        background_tasks.add_task(run_auto_review, repo, pr_url)

    logger.info(
        "github_pr_webhook_received",
        action=action,
        pr_url=pr_url,
        delivery=x_github_delivery,
        reviews_started=len(repos),
    )
    return {
        "status": "enqueued" if repos else "no_auto_review_repository",
        "action": action,
        "pr_url": pr_url,
        "reviews_started": len(repos),
    }
