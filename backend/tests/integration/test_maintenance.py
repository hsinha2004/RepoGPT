"""Work that died or was never started, retries by an administrator, and repository settings."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from bson import ObjectId

from app.jobs.tasks import _async_reap_stuck_work
from tests.integration.test_accounts import web  # noqa: F401

REPO, JOB = ObjectId(), ObjectId()


async def test_only_dead_and_lost_work_is_given_up(web: Any) -> None:  # noqa: F811
    now = datetime.now(UTC)
    hour, day = now - timedelta(hours=3), now - timedelta(days=2)
    await web.db.jobs.insert_many(
        [
            {"_id": "died", "status": "running", "started_at": day, "created_at": day},
            {"_id": "runs", "status": "running", "started_at": now, "created_at": day},
            {"_id": "waits", "status": "queued", "created_at": hour},
            {"_id": "lost", "status": "queued", "created_at": day},
            {"_id": "done", "status": "succeeded", "created_at": day},
        ]
    )
    await web.db.reviews.insert_many(
        [
            {"_id": "waits", "status": "pending", "created_at": hour, "updated_at": hour},
            {"_id": "lost", "status": "pending", "created_at": day, "updated_at": day},
        ]
    )
    await web.db.repositories.insert_many(
        [
            {"_id": "waits", "status": "queued", "updated_at": hour},
            {"_id": "lost", "status": "queued", "updated_at": day},
            {"_id": "synced", "status": "syncing", "updated_at": day},
        ]
    )
    await _async_reap_stuck_work()

    def states(collection: str) -> dict[str, str]:
        return {d["_id"]: d["status"] for d in web.db[collection].docs}

    assert states("jobs") == {
        "died": "failed",
        "runs": "running",
        "waits": "queued",
        "lost": "failed",
        "done": "succeeded",
    }
    assert states("reviews") == {"waits": "pending", "lost": "failed"}
    # The old index of a repository still works after a sync that died.
    assert states("repositories") == {"waits": "queued", "lost": "failed", "synced": "ready"}


async def _repo(web: Any, owner: str, **fields: Any) -> str:  # noqa: F811
    now = datetime.now(UTC)
    await web.db.repositories.insert_one(
        {
            "_id": REPO,
            "owner_id": owner,
            "display_name": "Demo",
            "source": {"type": "github", "url": "https://github.com/a/b"},
            "status": "ready",
            "settings": {"auto_review": True},
            "created_at": now,
            "updated_at": now,
            **fields,
        }
    )
    return str(REPO)


async def test_each_setting_changes_alone(web: Any) -> None:  # noqa: F811
    ann = await web.user("ann")
    repo_id = await _repo(web, str(web.db.users.docs[0]["_id"]))
    url = f"/api/v1/repos/{repo_id}"

    async def change(**fields: Any) -> dict[str, Any]:
        res = await web.http.patch(url, headers=ann, json=fields)
        assert res.status_code == 200, res.text
        return dict(res.json()["settings"])

    assert (await change(auto_sync=True))["auto_review"] is True
    assert (await change(commit_status=True))["auto_sync"] is True
    after = await change(auto_review=False)
    assert (after["auto_review"], after["auto_sync"], after["commit_status"]) == (False, True, True)
    after = await change(extra_ignore_patterns=["*.gen.ts"])
    assert (after["extra_ignore_patterns"], after["auto_sync"]) == (["*.gen.ts"], True)


@pytest.mark.parametrize("kind", ["ingest", "sync"])
async def test_admin_retry_starts_the_right_work(
    web: Any,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
) -> None:
    started: list[str] = []

    async def record(name: str) -> None:
        started.append(name)

    monkeypatch.setattr("app.api.v1.admin.start_sync", lambda *_: record("sync"))
    monkeypatch.setattr("app.api.v1.repos.start_ingestion", lambda *_: record("ingest"))
    root = await web.user("root", role="admin")
    owner = str(web.db.users.docs[0]["_id"])
    repo_id = await _repo(web, owner, status="failed")
    now = datetime.now(UTC)
    job = {"_id": JOB, "repo_id": repo_id, "user_id": owner, "type": kind, "status": "failed"}
    await web.db.jobs.insert_one({**job, "created_at": now, "updated_at": now})

    res = await web.http.post(f"/api/v1/admin/jobs/{JOB}/retry", headers=root)
    assert res.status_code == 200, res.text
    assert (res.json()["id"], res.json()["status"], started) == (str(JOB), "queued", [kind])

    again = await web.http.post(f"/api/v1/admin/jobs/{JOB}/retry", headers=root)
    assert (again.status_code, again.json()["error"]["code"]) == (409, "JOB_NOT_RETRYABLE")
