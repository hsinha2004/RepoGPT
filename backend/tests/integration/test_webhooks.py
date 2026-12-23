"""
Integration tests for GitHub webhook receiver (§10.1, §11.13).
Validates HMAC-SHA256 signature calculation, constant-time comparison,
delivery deduplication, and pull request event handling.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from bson import ObjectId
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.core.errors import QuotaExceededError
from app.main import create_app
from tests.fake_mongo import FakeDatabase

WEBHOOK_SECRET = "test-webhook-secret-key-12345"


def _calc_signature(secret: str, body: bytes) -> str:
    sig = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={sig}"


@pytest.mark.asyncio
async def test_github_webhook_hmac_and_deduplication(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(
        DATA_DIR=".",
        GITHUB_WEBHOOK_SECRET=WEBHOOK_SECRET,
    )
    monkeypatch.setattr("app.api.v1.webhooks.get_settings", lambda: settings)

    app = create_app()
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "action": "opened",
            "pull_request": {
                "number": 42,
                "html_url": "https://github.com/octocat/Hello-World/pull/42",
            },
        }
        body_bytes = json.dumps(payload).encode("utf-8")
        valid_sig = _calc_signature(WEBHOOK_SECRET, body_bytes)

        # 1. Missing signature header -> 401
        res = await client.post(
            "/api/v1/webhooks/github",
            content=body_bytes,
            headers={
                "Content-Type": "application/json",
                "X-GitHub-Event": "pull_request",
                "X-GitHub-Delivery": "delivery-001",
            },
        )
        assert res.status_code == 401
        assert "Missing" in res.json()["detail"]

        # 2. Invalid signature header -> 401
        res = await client.post(
            "/api/v1/webhooks/github",
            content=body_bytes,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": "sha256=invaliddeadbeef",
                "X-GitHub-Event": "pull_request",
                "X-GitHub-Delivery": "delivery-001",
            },
        )
        assert res.status_code == 401
        assert "Invalid" in res.json()["detail"]

        # 3. Valid signature, but no indexed repository has auto-review on -> nothing started
        res = await client.post(
            "/api/v1/webhooks/github",
            content=body_bytes,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": valid_sig,
                "X-GitHub-Event": "pull_request",
                "X-GitHub-Delivery": "delivery-001",
            },
        )
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "no_auto_review_repository"
        assert data["reviews_started"] == 0
        assert data["action"] == "opened"
        assert data["pr_url"] == "https://github.com/octocat/Hello-World/pull/42"

        # 4. Duplicate delivery ID -> ignored / duplicate_ignored
        res_dup = await client.post(
            "/api/v1/webhooks/github",
            content=body_bytes,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": valid_sig,
                "X-GitHub-Event": "pull_request",
                "X-GitHub-Delivery": "delivery-001",
            },
        )
        assert res_dup.status_code == 200
        assert res_dup.json()["status"] == "duplicate_ignored"

        # 5. Non-PR event -> ignored_event
        ping_payload = {"zen": "Keep it logically awesome."}
        ping_bytes = json.dumps(ping_payload).encode("utf-8")
        ping_sig = _calc_signature(WEBHOOK_SECRET, ping_bytes)

        res_ping = await client.post(
            "/api/v1/webhooks/github",
            content=ping_bytes,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": ping_sig,
                "X-GitHub-Event": "ping",
                "X-GitHub-Delivery": "delivery-002",
            },
        )
        assert res_ping.status_code == 200
        assert res_ping.json()["status"] == "ignored_event"


REPO = "607f1f77bcf86cd799439011"
OWNER = "607f1f77bcf86cd799439022"
PR_7 = "https://github.com/octocat/Hello-World/pull/7"


@pytest.fixture
async def hook(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Posts signed events; ``hook.db`` is the database, ``hook.reviews``/``syncs`` what started."""
    settings = Settings(DATA_DIR=".", GITHUB_WEBHOOK_SECRET=WEBHOOK_SECRET)
    monkeypatch.setattr("app.api.v1.webhooks.get_settings", lambda: settings)
    db = FakeDatabase()
    monkeypatch.setattr("app.db.mongo.get_database", lambda: db)
    await db.repositories.insert_one(
        {
            "_id": ObjectId(REPO),
            "owner_id": OWNER,
            "source": {"type": "github", "owner": "OctoCat", "name": "hello-world", "ref": None},
            "settings": {"auto_review": True, "auto_sync": True},
            "status": "ready",
            "commit_sha": "old",
        }
    )
    out = SimpleNamespace(db=db, reviews=[], syncs=[], quota=[], quota_left=99)

    async def start_review(_service: Any, review_id: str) -> None:
        out.reviews.append(review_id)

    async def start_sync(_job_id: str, repo_id: str, ref: Any, user_id: str) -> None:
        out.syncs.append((repo_id, ref, user_id))

    async def consume(user_id: str, kind: str, *_: Any) -> None:
        if out.quota_left <= 0:
            raise QuotaExceededError("used up")
        out.quota_left -= 1
        out.quota.append((user_id, kind))

    monkeypatch.setattr("app.api.v1.reviews.start_review", start_review)
    monkeypatch.setattr("app.jobs.dispatch.start_sync", start_sync)
    monkeypatch.setattr("app.api.v1.webhooks.check_and_consume_quota", consume)
    monkeypatch.setattr("app.core.quotas.check_and_consume_quota", consume)

    async def send(event: str, payload: dict[str, Any], delivery: str = "") -> Any:
        body = json.dumps({"repository": {"full_name": "octocat/Hello-World"}, **payload}).encode()
        transport = ASGITransport(app=create_app(), raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.post(
                "/api/v1/webhooks/github",
                content=body,
                headers={
                    "Content-Type": "application/json",
                    "X-Hub-Signature-256": _calc_signature(WEBHOOK_SECRET, body),
                    "X-GitHub-Event": event,
                    "X-GitHub-Delivery": delivery or uuid.uuid4().hex,
                },
            )

    out.send = send
    return out


async def test_pull_request_starts_a_review_paid_by_the_owner(hook: Any) -> None:
    event = {"action": "synchronize", "pull_request": {"html_url": PR_7}}
    res = await hook.send("pull_request", event)
    assert (res.status_code, res.json()["status"], res.json()["reviews_started"]) == (
        200,
        "enqueued",
        1,
    )
    [review] = hook.db.reviews.docs
    assert (review["user_id"], review["source"]["pr_url"]) == (OWNER, PR_7)
    assert hook.quota == [(OWNER, "reviews")]

    hook.quota_left = 0
    res = await hook.send("pull_request", event)
    assert res.json()["reviews_started"] == 0
    assert len(hook.db.reviews.docs) == 1

    await hook.db.repositories.update_one({}, {"$set": {"settings.auto_review": False}})
    hook.quota_left = 5
    assert (await hook.send("pull_request", event)).json()["reviews_started"] == 0


async def test_pull_request_of_another_repository_is_ignored(hook: Any) -> None:
    """A signed payload naming one repo but pointing at another repo's PR starts nothing."""
    other = {"html_url": "https://github.com/someone/private-repo/pull/1"}
    res = await hook.send("pull_request", {"action": "opened", "pull_request": other})
    assert res.json()["reviews_started"] == 0
    assert hook.reviews == []


async def test_failed_delivery_can_be_sent_again(hook: Any, monkeypatch: Any) -> None:
    async def database_down(*_: Any) -> Any:
        raise RuntimeError("no database")

    event = {"action": "opened", "pull_request": {"html_url": PR_7}}
    with monkeypatch.context() as patch:
        patch.setattr("app.api.v1.webhooks.find_repos", database_down)
        assert (await hook.send("pull_request", event, "same-id")).status_code == 500
    assert (await hook.send("pull_request", event, "same-id")).json()["status"] == "enqueued"
    assert (await hook.send("pull_request", event, "same-id")).json()["status"] == (
        "duplicate_ignored"
    )


async def test_push_syncs_the_followed_branch(hook: Any) -> None:
    main = {"full_name": "octocat/Hello-World", "default_branch": "main"}

    async def push(ref: str, **extra: Any) -> int:
        res = await hook.send("push", {"ref": ref, "after": "new", "repository": main, **extra})
        assert res.status_code == 200, res.text
        return int(res.json().get("syncs_started", 0))

    assert await push("refs/heads/main") == 1
    assert hook.syncs == [(REPO, None, OWNER)]
    assert hook.quota == [(OWNER, "syncs")]
    assert hook.db.jobs.docs[0]["type"] == "sync"

    assert await push("refs/heads/feature") == 0
    assert await push("refs/tags/main") == 0
    assert await push("refs/heads/main", deleted=True) == 0
    assert await push("refs/heads/main", after="old") == 0  # already has this commit

    await hook.db.repositories.update_one({}, {"$set": {"source.ref": "release"}})
    assert await push("refs/heads/main") == 0
    assert await push("refs/heads/release") == 1


async def test_push_during_a_sync_starts_another_one_afterwards(
    hook: Any, monkeypatch: Any
) -> None:
    from app.jobs import tasks

    await hook.db.repositories.update_one({}, {"$set": {"status": "syncing"}})
    await hook.send(
        "push",
        {
            "ref": "refs/heads/main",
            "after": "new",
            "repository": {"full_name": "octocat/Hello-World", "default_branch": "main"},
        },
    )
    assert hook.syncs == []

    await tasks._sync_again_if_asked(REPO)
    assert hook.syncs == []  # still running
    await hook.db.repositories.update_one({}, {"$set": {"status": "ready"}})
    await tasks._sync_again_if_asked(REPO)
    await tasks._sync_again_if_asked(REPO)
    assert hook.syncs == [(REPO, None, OWNER)]  # once
