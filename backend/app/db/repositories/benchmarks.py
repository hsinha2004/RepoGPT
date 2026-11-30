from __future__ import annotations

import copy
import functools
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from bson import ObjectId
from pymongo.asynchronous.collection import AsyncCollection

from app.db.mongo import get_collection


@functools.cache
def _load_builtin_benchmarks() -> tuple[dict[str, Any], ...]:
    """Built-in benchmarks from eval/benchmarks/*.yaml, read once per process.

    They ship with the deploy and never change at runtime.
    """
    possible_dirs = [
        Path("eval/benchmarks"),
        Path("../eval/benchmarks"),
        Path(__file__).resolve().parent.parent.parent.parent / "eval" / "benchmarks",
        Path(os.getcwd()) / "eval" / "benchmarks",
    ]
    target_dir = next((d for d in possible_dirs if d.exists()), None)
    if not target_dir:
        return ()

    benchmarks: list[dict[str, Any]] = []
    for yf in sorted(target_dir.glob("*.yaml")):
        try:
            with open(yf, encoding="utf-8") as f:
                data = yaml.safe_load(f)
        except (OSError, yaml.YAMLError):
            continue
        if not isinstance(data, dict) or "name" not in data:
            continue
        b_id = f"builtin:{data['name']}"
        questions = data.get("questions", [])
        benchmarks.append(
            {
                "_id": b_id,
                "id": b_id,
                "name": data["name"],
                "description": data.get("description", ""),
                "repo": data.get("repo", {}),
                "questions": questions,
                "question_count": len(questions),
                "is_builtin": True,
                "created_at": datetime(2026, 1, 1, tzinfo=UTC).isoformat(),
            }
        )
    return tuple(benchmarks)


def _builtins() -> list[dict[str, Any]]:
    # Copies, so callers can annotate results without changing the cache.
    return copy.deepcopy(list(_load_builtin_benchmarks()))


def _format(doc: dict[str, Any]) -> dict[str, Any]:
    doc["id"] = str(doc["_id"])
    doc["question_count"] = len(doc.get("questions", []))
    return doc


class BenchmarkRepository:
    """Evaluation benchmarks (§14.1): built-ins from disk plus uploads in MongoDB."""

    def __init__(self, collection: AsyncCollection | None = None) -> None:
        self._col_raw = collection

    @property
    def _col(self) -> AsyncCollection:
        return self._col_raw if self._col_raw is not None else get_collection("benchmarks")

    async def list_benchmarks(self, owner_id: str | None = None) -> list[dict[str, Any]]:
        """Built-in benchmarks plus the ones ``owner_id`` uploaded."""
        uploaded: list[dict[str, Any]] = []
        if owner_id:
            uploaded = await self._col.find({"owner_id": owner_id}).to_list(length=100)
        return _builtins() + [_format(d) for d in uploaded]

    async def get_benchmark(
        self, benchmark_id: str, owner_id: str | None = None
    ) -> dict[str, Any] | None:
        """A built-in benchmark (by id or name) or an uploaded one by its id.

        With ``owner_id`` an uploaded benchmark is returned only to its owner. Uploaded
        benchmarks are never looked up by name: names are guessable and not unique.
        """
        for b in _builtins():
            if benchmark_id in (b["id"], b["name"]):
                return b
        if not ObjectId.is_valid(benchmark_id):
            return None
        query: dict[str, Any] = {"_id": ObjectId(benchmark_id)}
        if owner_id is not None:
            query["owner_id"] = owner_id
        doc = await self._col.find_one(query)
        return _format(doc) if doc else None

    async def create_benchmark(
        self,
        name: str,
        description: str,
        repo: dict[str, Any],
        questions: list[dict[str, Any]],
        owner_id: str,
    ) -> dict[str, Any]:
        """Stores an uploaded benchmark owned by ``owner_id``."""
        doc: dict[str, Any] = {
            "name": name,
            "description": description,
            "repo": repo,
            "questions": questions,
            "question_count": len(questions),
            "is_builtin": False,
            "owner_id": owner_id,
            "created_at": datetime.now(UTC).isoformat(),
        }
        res = await self._col.insert_one(doc)
        doc["_id"] = res.inserted_id
        return _format(doc)

    async def delete_benchmark(self, benchmark_id: str, owner_id: str) -> bool:
        """Deletes an uploaded benchmark; built-ins and other users' uploads are refused."""
        if not ObjectId.is_valid(benchmark_id):
            return False
        res = await self._col.delete_one({"_id": ObjectId(benchmark_id), "owner_id": owner_id})
        return bool(res.deleted_count)
