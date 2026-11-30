"""
Integration tests for GitHub webhook receiver (§10.1, §11.13).
Validates HMAC-SHA256 signature calculation, constant-time comparison,
delivery deduplication, and pull request event handling.
"""

from __future__ import annotations

import hashlib
import hmac
import json

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import create_app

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


@pytest.mark.asyncio
async def test_github_webhook_starts_auto_review(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(DATA_DIR=".", GITHUB_WEBHOOK_SECRET=WEBHOOK_SECRET)
    monkeypatch.setattr("app.api.v1.webhooks.get_settings", lambda: settings)

    repo = {"_id": "repo-1", "owner_id": "user-1"}
    seen_names: list[str] = []
    started: list[tuple[dict, str]] = []

    async def fake_find(full_name: str) -> list[dict]:
        seen_names.append(full_name)
        return [repo]

    async def fake_run(r: dict, pr_url: str) -> None:
        started.append((r, pr_url))

    monkeypatch.setattr("app.api.v1.webhooks.find_auto_review_repos", fake_find)
    monkeypatch.setattr("app.api.v1.webhooks.run_auto_review", fake_run)

    payload = {
        "action": "synchronize",
        "repository": {"full_name": "octocat/Hello-World"},
        "pull_request": {"html_url": "https://github.com/octocat/Hello-World/pull/7"},
    }
    body = json.dumps(payload).encode("utf-8")
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post(
            "/api/v1/webhooks/github",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": _calc_signature(WEBHOOK_SECRET, body),
                "X-GitHub-Event": "pull_request",
                "X-GitHub-Delivery": "delivery-auto-1",
            },
        )
    assert res.status_code == 200
    assert res.json()["status"] == "enqueued"
    assert res.json()["reviews_started"] == 1
    assert seen_names == ["octocat/Hello-World"]
    assert started == [(repo, "https://github.com/octocat/Hello-World/pull/7")]


@pytest.mark.asyncio
async def test_github_webhook_ignores_pr_from_another_repository(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A signed payload naming one repo but pointing at another repo's PR starts nothing."""
    settings = Settings(DATA_DIR=".", GITHUB_WEBHOOK_SECRET=WEBHOOK_SECRET)
    monkeypatch.setattr("app.api.v1.webhooks.get_settings", lambda: settings)
    started: list[str] = []

    async def fake_find(full_name: str) -> list[dict]:
        return [{"_id": "repo-1", "owner_id": "user-1"}]

    async def fake_run(r: dict, pr_url: str) -> None:
        started.append(pr_url)

    monkeypatch.setattr("app.api.v1.webhooks.find_auto_review_repos", fake_find)
    monkeypatch.setattr("app.api.v1.webhooks.run_auto_review", fake_run)

    payload = {
        "action": "opened",
        "repository": {"full_name": "octocat/Hello-World"},
        "pull_request": {"html_url": "https://github.com/someone/private-repo/pull/1"},
    }
    body = json.dumps(payload).encode("utf-8")
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post(
            "/api/v1/webhooks/github",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": _calc_signature(WEBHOOK_SECRET, body),
                "X-GitHub-Event": "pull_request",
                "X-GitHub-Delivery": "delivery-cross-repo",
            },
        )
    assert res.status_code == 200
    assert res.json()["reviews_started"] == 0
    assert started == []
