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
