"""Regression tests for the 2026-11 audit's must-fix bugs."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import bson
import pytest

from app.db.mongo import new_mongo_client
from app.db.repositories.benchmarks import BenchmarkRepository
from app.db.repositories.messages import MessageRepository


def test_mongo_dates_compare_with_aware_now() -> None:
    """Login lockout and refresh compare stored dates with datetime.now(UTC)."""
    client = new_mongo_client("mongodb://localhost:1/x")
    assert client.codec_options.tz_aware
    stored = bson.decode(bson.encode({"t": datetime.now(UTC)}), codec_options=client.codec_options)[
        "t"
    ]
    assert stored <= datetime.now(UTC)  # raised TypeError when dates came back naive


class _Cursor:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self.docs = docs

    def sort(self, key: str, direction: int) -> _Cursor:
        self.docs = sorted(self.docs, key=lambda d: d[key], reverse=direction < 0)
        return self

    def limit(self, n: int) -> _Cursor:
        self.docs = self.docs[:n]
        return self

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        return self.docs


class _Messages:
    def __init__(self, n: int) -> None:
        self.docs = [
            {"conversation_id": "c1", "created_at": i, "content": str(i)} for i in range(n)
        ]

    def find(self, query: dict[str, Any]) -> _Cursor:
        return _Cursor([d for d in self.docs if d["conversation_id"] == query["conversation_id"]])


@pytest.mark.asyncio
async def test_history_is_the_latest_messages_in_order() -> None:
    repo = MessageRepository(_Messages(20))  # type: ignore[arg-type]
    latest = await repo.list_by_conversation("c1", limit=8)
    assert [m["content"] for m in latest] == [str(i) for i in range(12, 20)]
    everything = await repo.list_by_conversation("c1")
    assert len(everything) == 20 and everything[-1]["content"] == "19"


def _matches(doc: dict[str, Any], query: dict[str, Any]) -> bool:
    for key, value in query.items():
        if key == "$and":
            if not all(_matches(doc, q) for q in value):
                return False
        elif key == "$or":
            if not any(_matches(doc, q) for q in value):
                return False
        elif doc.get(key) != value:
            return False
    return True


class _Benchmarks:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self.docs = docs

    async def find_one(self, query: dict[str, Any]) -> dict[str, Any] | None:
        return next((dict(d) for d in self.docs if _matches(d, query)), None)


@pytest.mark.asyncio
async def test_uploaded_benchmark_is_private_to_its_owner() -> None:
    oid = bson.ObjectId()
    repo = BenchmarkRepository(
        _Benchmarks(  # type: ignore[arg-type]
            [{"_id": oid, "name": "acme-internal", "owner_id": "alice", "is_builtin": False}]
        )
    )
    assert await repo.get_benchmark(str(oid), owner_id="alice") is not None
    assert await repo.get_benchmark(str(oid), owner_id="mallory") is None
    # Names are guessable: uploaded benchmarks are not found by name.
    assert await repo.get_benchmark("acme-internal", owner_id="alice") is None


# --- second audit -----------------------------------------------------------------------


def test_live_metrics_come_from_real_messages() -> None:
    from datetime import date

    from app.services.eval.metrics import summarize_live_metrics

    today = date(2026, 11, 30)
    at = datetime(2026, 11, 30, 10, tzinfo=UTC)
    out = summarize_live_metrics(
        [
            {
                "created_at": at,
                "latency_ms": {"total": 800.0},
                "usage": {"total_tokens": 100, "cost_usd": 0.002},
                "confidence": {"score": 0.95},
                "feedback": {"rating": "down"},
            },
            {"created_at": at, "usage": {"total_tokens": 50, "cost_usd": None}},  # unpriced model
            {"created_at": datetime(2026, 11, 1, tzinfo=UTC)},  # older than 7 days: ignored
        ],
        today,
    )
    assert sum(d["count"] for d in out["questions_per_day"]) == 2
    assert out["tokens_and_cost"][-1] == {"date": "2026-11-30", "tokens": 150, "cost_usd": None}
    assert out["satisfaction_gauge"] == {"positive_ratings": 0, "negative_ratings": 1, "ratio": 0.0}
    assert out["confidence_distribution"][9]["count"] == 1
    empty = summarize_live_metrics([], today)
    assert empty["satisfaction_gauge"]["ratio"] is None  # never an invented percentage


@pytest.mark.asyncio
async def test_login_with_unknown_email_still_runs_password_hashing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    from app.core.errors import UnauthorizedError
    from app.services.auth import service as auth_service

    calls: list[str] = []
    monkeypatch.setattr(
        auth_service, "verify_password", lambda pw, h: calls.append(h) or (False, False)
    )

    async def no_user(_email: str) -> None:
        return None

    svc = auth_service.AuthService(user_repo=SimpleNamespace(get_by_email=no_user))  # type: ignore[arg-type]
    with pytest.raises(UnauthorizedError):
        await svc.login("nobody@example.com", "whatever")
    assert len(calls) == 1  # same Argon2 cost as a wrong password for a real account


@pytest.mark.asyncio
async def test_password_change_signs_out_every_other_session() -> None:
    from app.services.auth.service import AuthService
    from tests.unit.test_auth_service import MockAuditRepo, MockSessionRepo, MockUserRepo

    sessions = MockSessionRepo()
    svc = AuthService(user_repo=MockUserRepo(), session_repo=sessions, audit_repo=MockAuditRepo())
    for i in range(2):
        await sessions.create_session("u1", f"fam{i}", f"old{i}", datetime.now(UTC))
    _, refresh, _ = await svc.replace_all_sessions("u1", "user")
    active = [s for s in sessions.sessions.values() if s.get("revoked_at") is None]
    assert len(active) == 1 and active[0]["token_hash"] != "old0"
    assert refresh


@pytest.mark.asyncio
async def test_deleting_a_repo_or_account_removes_everything_it_owns(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.db import mongo
    from app.services.indexing import sync
    from app.services.users.service import UserService
    from tests.fake_mongo import FakeCollection
    from tests.unit.test_auth_service import MockAuditRepo, MockSessionRepo, MockUserRepo

    cols = {
        "repositories": FakeCollection(
            [{"_id": "r1", "owner_id": "u1"}, {"_id": "r2", "owner_id": "u2"}]
        ),
        "conversations": FakeCollection(
            [
                {"_id": "c1", "repo_id": "r1", "user_id": "u1"},
                {"_id": "c2", "repo_id": "r2", "user_id": "u1"},
            ]
        ),
        "messages": FakeCollection(
            [{"conversation_id": "c1"}, {"conversation_id": "c2", "user_id": "u1"}]
        ),
        "eval_runs": FakeCollection([{"_id": "e1", "user_id": "u1", "repo_id": "r2"}]),
        "eval_results": FakeCollection([{"run_id": "e1"}]),
        "repo_members": FakeCollection([{"repo_id": "r2", "user_id": "u1"}]),
        "benchmarks": FakeCollection([{"_id": "b1", "owner_id": "u1"}]),
    }
    monkeypatch.setattr(
        mongo, "get_collection", lambda name: cols.setdefault(name, FakeCollection())
    )
    monkeypatch.setattr(
        sync, "get_collection", lambda name: cols.setdefault(name, FakeCollection())
    )
    deleted_repos: list[str] = []

    async def fake_delete(self: object, repo_id: str) -> None:
        deleted_repos.append(repo_id)
        await sync.delete_owned_children(
            "conversations", {"repo_id": repo_id}, "messages", "conversation_id"
        )

    monkeypatch.setattr(sync.RepoDeletionService, "__init__", lambda self: None)
    monkeypatch.setattr(sync.RepoDeletionService, "delete_repository_data", fake_delete)

    users = MockUserRepo()
    svc = UserService(user_repo=users, session_repo=MockSessionRepo(), audit_repo=MockAuditRepo())
    monkeypatch.setattr(users, "delete_user", lambda _uid: _noop(), raising=False)
    await svc.delete_account("u1")

    assert deleted_repos == ["r1"]  # owned repos go; r2 belongs to someone else
    for name in (
        "conversations",
        "messages",
        "eval_runs",
        "eval_results",
        "repo_members",
        "benchmarks",
    ):
        assert cols[name].docs == [], name


async def _noop() -> None:
    return None


@pytest.mark.asyncio
async def test_review_fails_instead_of_reporting_clean_when_the_llm_errors() -> None:
    """A 429 used to be swallowed, so an unreviewed patch showed 'low risk, 0 findings'."""
    from app.agents.review_graph import ReviewGraphRunner

    class RateLimited(Exception):
        status_code = 429

    class Llm:
        name = "gemini"

        async def complete(self, *args: Any, **kwargs: Any) -> Any:
            raise RateLimited("Error code: 429")

    runner = ReviewGraphRunner(llm_provider=Llm())  # type: ignore[arg-type]
    with pytest.raises(RateLimited):
        await runner._llm_review_file("app/x.py", {"hunks": []}, [], [], [])
