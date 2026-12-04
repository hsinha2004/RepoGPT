"""
Tenant isolation (§7.5, §11.7) with resources that really exist.

The route-enumeration test only probes IDs that do not exist. This test creates a repository,
job and review owned by one user and checks that a second, unrelated user gets 404 on every
read and write, while the owner and a shared member keep their access.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from bson import ObjectId
from httpx import ASGITransport, AsyncClient

import app.db.mongo as mongo
from app.core.deps import get_current_user
from app.main import create_app

OWNER = "607f1f77bcf86cd799439101"
INTRUDER = "607f1f77bcf86cd799439102"
VIEWER = "607f1f77bcf86cd799439103"
REPO = "607f1f77bcf86cd799439201"
JOB = "607f1f77bcf86cd799439301"
REVIEW = "607f1f77bcf86cd799439401"
VIEWER_CHAT = "607f1f77bcf86cd799439501"
FORMER_CHAT = "607f1f77bcf86cd799439502"  # started by INTRUDER before being removed


class FakeCollection:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self.docs = docs

    @staticmethod
    def _matches(doc: dict[str, Any], query: dict[str, Any]) -> bool:
        return all(str(doc.get(k)) == str(v) for k, v in query.items())

    async def find_one(self, query: dict[str, Any], *args: Any, **kwargs: Any) -> Any:
        return next((d for d in self.docs if self._matches(d, query)), None)

    def find(self, query: dict[str, Any], *args: Any, **kwargs: Any) -> Any:
        items = [d for d in self.docs if self._matches(d, query)]

        class Cursor:
            def sort(self, *a: Any, **k: Any) -> Cursor:
                return self

            def skip(self, *a: Any, **k: Any) -> Cursor:
                return self

            def limit(self, *a: Any, **k: Any) -> Cursor:
                return self

            async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
                return items

        return Cursor()

    async def count_documents(self, query: dict[str, Any]) -> int:
        return len([d for d in self.docs if self._matches(d, query)])

    async def update_one(self, *args: Any, **kwargs: Any) -> Any:
        return type("Res", (), {"modified_count": 0})()


class FakeDB:
    def __init__(self) -> None:
        now = datetime.now(UTC)
        self.collections: dict[str, FakeCollection] = {
            "repositories": FakeCollection(
                [
                    {
                        "_id": ObjectId(REPO),
                        "owner_id": OWNER,
                        "source": {"type": "upload", "name": "private"},
                        "display_name": "private",
                        "status": "ready",
                        "created_at": now,
                        "updated_at": now,
                    }
                ]
            ),
            "repo_members": FakeCollection(
                [{"repo_id": REPO, "user_id": VIEWER, "role": "viewer"}]
            ),
            "jobs": FakeCollection(
                [
                    {
                        "_id": ObjectId(JOB),
                        "type": "ingest",
                        "repo_id": REPO,
                        "user_id": OWNER,
                        "status": "running",
                        "created_at": now,
                    }
                ]
            ),
            "conversations": FakeCollection(
                [
                    {
                        "_id": ObjectId(chat_id),
                        "repo_id": REPO,
                        "user_id": user_id,
                        "title": "How does login work?",
                        "created_at": now,
                        "updated_at": now,
                    }
                    for chat_id, user_id in ((VIEWER_CHAT, VIEWER), (FORMER_CHAT, INTRUDER))
                ]
            ),
            "reviews": FakeCollection(
                [
                    {
                        "_id": ObjectId(REVIEW),
                        "repo_id": REPO,
                        "user_id": OWNER,
                        "source": {"type": "upload"},
                        "status": "completed",
                        "stats": {},
                        "findings": [],
                        "created_at": now,
                        "updated_at": now,
                    }
                ]
            ),
        }

    def get_collection(self, name: str) -> FakeCollection:
        return self.collections.setdefault(name, FakeCollection([]))

    def __getattr__(self, name: str) -> FakeCollection:
        return self.get_collection(name)

    def __getitem__(self, name: str) -> FakeCollection:
        return self.get_collection(name)


@pytest.fixture
def isolated_app(monkeypatch: pytest.MonkeyPatch) -> Any:
    db = FakeDB()
    monkeypatch.setattr(mongo, "get_collection", db.get_collection)
    monkeypatch.setattr(mongo, "get_database", lambda: db)
    monkeypatch.setattr("app.core.deps.get_database", lambda: db)
    monkeypatch.setattr("app.db.repositories.jobs.get_collection", db.get_collection, raising=False)
    monkeypatch.setattr(
        "app.db.repositories.repos.get_collection", db.get_collection, raising=False
    )
    monkeypatch.setattr(
        "app.db.repositories.reviews.get_collection", db.get_collection, raising=False
    )
    monkeypatch.setattr("app.db.repositories.conversations.get_collection", db.get_collection)
    monkeypatch.setattr("app.db.repositories.messages.get_collection", db.get_collection)
    return create_app()


def as_user(app: Any, user_id: str) -> None:
    app.dependency_overrides[get_current_user] = lambda: {
        "_id": user_id,
        "email": f"{user_id}@example.com",
        "role": "user",
    }


FOREIGN_REQUESTS = [
    ("GET", f"/api/v1/repos/{REPO}"),
    ("GET", f"/api/v1/repos/{REPO}/files"),
    ("GET", f"/api/v1/repos/{REPO}/members"),
    ("PATCH", f"/api/v1/repos/{REPO}"),
    ("DELETE", f"/api/v1/repos/{REPO}"),
    ("GET", f"/api/v1/repos/{REPO}/conversations"),
    ("POST", f"/api/v1/repos/{REPO}/conversations"),
    ("GET", f"/api/v1/jobs/{JOB}"),
    ("POST", f"/api/v1/jobs/{JOB}/cancel"),
    ("GET", f"/api/v1/reviews/{REVIEW}"),
    ("GET", f"/api/v1/reviews/{REVIEW}/export"),
    ("PATCH", f"/api/v1/reviews/{REVIEW}/findings/abc"),
]


@pytest.mark.asyncio
@pytest.mark.parametrize(("method", "path"), FOREIGN_REQUESTS)
async def test_non_member_gets_404_on_existing_resources(
    isolated_app: Any, method: str, path: str
) -> None:
    as_user(isolated_app, INTRUDER)
    async with AsyncClient(transport=ASGITransport(app=isolated_app), base_url="http://t") as c:
        res = await c.request(method, path, json={})
    assert res.status_code == 404, f"{method} {path} -> {res.status_code}: {res.text}"


@pytest.mark.asyncio
async def test_owner_and_viewer_keep_read_access(isolated_app: Any) -> None:
    async with AsyncClient(transport=ASGITransport(app=isolated_app), base_url="http://t") as c:
        for user in (OWNER, VIEWER):
            as_user(isolated_app, user)
            assert (await c.get(f"/api/v1/repos/{REPO}")).status_code == 200
            assert (await c.get(f"/api/v1/reviews/{REVIEW}")).status_code == 200
            assert (await c.get(f"/api/v1/jobs/{JOB}")).status_code == 200


@pytest.mark.asyncio
async def test_viewer_cannot_modify(isolated_app: Any) -> None:
    as_user(isolated_app, VIEWER)
    async with AsyncClient(transport=ASGITransport(app=isolated_app), base_url="http://t") as c:
        assert (await c.patch(f"/api/v1/repos/{REPO}", json={})).status_code == 404
        assert (await c.post(f"/api/v1/jobs/{JOB}/cancel")).status_code == 404
        assert (await c.delete(f"/api/v1/repos/{REPO}")).status_code == 404


@pytest.mark.asyncio
async def test_removed_member_loses_their_old_chats(isolated_app: Any) -> None:
    """Answers quote the repo's code, so a chat must not outlive access to its repo."""
    async with AsyncClient(transport=ASGITransport(app=isolated_app), base_url="http://t") as c:
        as_user(isolated_app, VIEWER)
        assert (await c.get(f"/api/v1/conversations/{VIEWER_CHAT}")).status_code == 200
        assert (await c.get(f"/api/v1/conversations/{VIEWER_CHAT}/export")).status_code == 200

        as_user(isolated_app, INTRUDER)
        for path in (
            f"/api/v1/conversations/{FORMER_CHAT}",
            f"/api/v1/conversations/{FORMER_CHAT}/export",
        ):
            assert (await c.get(path)).status_code == 404, path
