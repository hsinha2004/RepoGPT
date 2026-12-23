from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from bson import ObjectId

from app.db.mongo import get_collection


class MessageRepository:
    """MongoDB repository for the messages collection (§6.2, §9.9)."""

    def __init__(self, collection: Any | None = None) -> None:
        self._col_raw = collection

    @property
    def _col(self) -> Any:
        if self._col_raw is not None:
            return self._col_raw
        return get_collection("messages")

    async def create(
        self,
        conversation_id: str,
        user_id: str,
        role: str,
        content: str,
        status: str = "complete",
        route: dict[str, Any] | None = None,
        sources: list[dict[str, Any]] | None = None,
        citations: list[dict[str, Any]] | None = None,
        confidence: dict[str, Any] | None = None,
        usage: dict[str, Any] | None = None,
        latency_ms: dict[str, float] | None = None,
        trace: dict[str, Any] | None = None,
        cached: bool = False,
        paths: list[str] | None = None,
    ) -> dict[str, Any]:
        now = datetime.now(UTC)
        doc: dict[str, Any] = {
            "conversation_id": conversation_id,
            "user_id": user_id,
            "role": role,
            "content": content,
            "status": status,
            "paths": paths or [],
            "route": route,
            "sources": sources or [],
            "citations": citations or [],
            "confidence": confidence,
            "usage": usage,
            "latency_ms": latency_ms or {},
            "trace": trace or {},
            "cached": cached,
            "feedback": None,
            "created_at": now,
        }
        res = await self._col.insert_one(doc)
        doc["_id"] = res.inserted_id
        return doc

    async def get_by_id(self, message_id: str) -> dict[str, Any] | None:
        try:
            return await self._col.find_one({"_id": ObjectId(message_id)})
        except Exception:
            return await self._col.find_one({"_id": message_id})

    async def list_by_conversation(
        self,
        conversation_id: str,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        """Messages oldest first; with ``limit``, only the most recent ``limit`` of them."""
        query = {"conversation_id": conversation_id}
        if limit is None:
            cursor = self._col.find(query).sort([("created_at", 1), ("_id", 1)])
            return await cursor.to_list(length=None)
        cursor = self._col.find(query).sort([("created_at", -1), ("_id", -1)]).limit(limit)
        latest = await cursor.to_list(length=limit)
        return latest[::-1]

    async def update_feedback(
        self,
        message_id: str,
        rating: str,
        comment: str | None = None,
        expected_files: list[str] | None = None,
    ) -> bool:
        now = datetime.now(UTC)
        feedback_doc = {
            "rating": rating,
            "comment": comment,
            "expected_files": expected_files or [],
            "at": now,
        }
        q: dict[str, Any]
        try:
            q = {"_id": ObjectId(message_id)}
        except Exception:
            q = {"_id": message_id}

        res = await self._col.update_one(q, {"$set": {"feedback": feedback_doc}})
        return res.modified_count > 0

    async def update_status(
        self,
        message_id: str,
        status: str,
        content: str | None = None,
    ) -> bool:
        q: dict[str, Any]
        try:
            q = {"_id": ObjectId(message_id)}
        except Exception:
            q = {"_id": message_id}

        upd: dict[str, Any] = {"status": status}
        if content is not None:
            upd["content"] = content

        res = await self._col.update_one(q, {"$set": upd})
        return res.modified_count > 0

    async def save_assistant_result(
        self,
        message_id: str,
        content: str,
        *,
        route: dict[str, Any] | None,
        sources: list[dict[str, Any]],
        citations: list[dict[str, Any]],
        confidence: dict[str, Any] | None,
        usage: dict[str, Any] | None,
        latency_ms: dict[str, float],
        trace: dict[str, Any] | None,
        cached: bool,
    ) -> bool:
        """Persist the full answer payload so a reloaded conversation keeps its evidence."""
        q: dict[str, Any]
        try:
            q = {"_id": ObjectId(message_id)}
        except Exception:
            q = {"_id": message_id}
        res = await self._col.update_one(
            q,
            {
                "$set": {
                    "status": "complete",
                    "content": content,
                    "route": route,
                    "sources": sources,
                    "citations": citations,
                    "confidence": confidence,
                    "usage": usage,
                    "latency_ms": latency_ms,
                    "trace": trace or {},
                    "cached": cached,
                    # A new answer in place of an old one starts without the old one's rating.
                    "feedback": None,
                }
            },
        )
        return res.modified_count > 0

    async def delete_by_conversation(self, conversation_id: str) -> int:
        res = await self._col.delete_many({"conversation_id": conversation_id})
        return res.deleted_count
