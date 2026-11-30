"""
MongoDB repository for the reviews collection (§6.2, §10, §12.6).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from bson import ObjectId

from app.db.mongo import get_collection


class ReviewRepository:
    """MongoDB repository for the reviews collection."""

    def __init__(self, collection: Any | None = None) -> None:
        self._col_raw = collection

    @property
    def _col(self) -> Any:
        if self._col_raw is not None:
            return self._col_raw
        return get_collection("reviews")

    async def create_review(
        self,
        repo_id: str,
        user_id: str,
        source: dict[str, Any],
        indexed_commit_mismatch: bool = False,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Creates a pending review record.

        ``extra`` carries worker inputs that are not part of the API response, such as the
        uploaded ``diff_text`` or an encrypted one-off GitHub token.
        """
        now = datetime.now(UTC)
        doc: dict[str, Any] = {
            "repo_id": repo_id,
            "user_id": user_id,
            "source": source,
            "status": "pending",
            "risk_level": "low",
            "stats": {
                "files_changed": 0,
                "lines_added": 0,
                "lines_deleted": 0,
                "findings_count": 0,
                "accepted_count": 0,
                "rejected_count": 0,
            },
            "summary": "",
            "file_walkthrough": [],
            "findings": [],
            "general_comments": [],
            "published_to_github": False,
            "github_review_id": None,
            "github_review_url": None,
            "error": None,
            "indexed_commit_mismatch": indexed_commit_mismatch,
            "created_at": now,
            "updated_at": now,
            **(extra or {}),
        }
        res = await self._col.insert_one(doc)
        doc["_id"] = res.inserted_id
        return doc

    async def get_by_id(self, review_id: str) -> dict[str, Any] | None:
        """Fetch review document by ID."""
        try:
            return await self._col.find_one({"_id": ObjectId(review_id)})
        except Exception:
            return await self._col.find_one({"_id": review_id})

    async def list_for_repo(self, repo_id: str, limit: int = 50) -> list[dict[str, Any]]:
        """List reviews for a repository ordered by most recent."""
        cursor = self._col.find({"repo_id": str(repo_id)}).sort("created_at", -1).limit(limit)
        return await cursor.to_list(length=limit)

    async def update_results(
        self,
        review_id: str,
        status: str,
        risk_level: str,
        stats: dict[str, Any],
        summary: str,
        file_walkthrough: list[dict[str, Any]],
        findings: list[dict[str, Any]],
        general_comments: list[dict[str, Any]],
        error: str | None = None,
    ) -> dict[str, Any] | None:
        """Update review document with generated review findings."""
        now = datetime.now(UTC)
        oid = ObjectId(review_id) if ObjectId.is_valid(review_id) else review_id
        await self._col.update_one(
            {"_id": oid},
            {
                "$set": {
                    "status": status,
                    "risk_level": risk_level,
                    "stats": stats,
                    "summary": summary,
                    "file_walkthrough": file_walkthrough,
                    "findings": findings,
                    "general_comments": general_comments,
                    "error": error,
                    "updated_at": now,
                }
            },
        )
        return await self.get_by_id(review_id)

    @staticmethod
    def _oid(review_id: str) -> Any:
        return ObjectId(review_id) if ObjectId.is_valid(review_id) else review_id

    async def set_fields(
        self,
        review_id: str,
        fields: dict[str, Any],
        unset: list[str] | None = None,
    ) -> None:
        """Set (and optionally remove) top-level fields on a review."""
        update: dict[str, Any] = {"$set": {**fields, "updated_at": datetime.now(UTC)}}
        if unset:
            update["$unset"] = dict.fromkeys(unset, "")
        await self._col.update_one({"_id": self._oid(review_id)}, update)

    async def claim_publish(self, review_id: str) -> bool:
        """Atomically mark a review as being published; False if it already is or was."""
        res = await self._col.update_one(
            {
                "_id": self._oid(review_id),
                "published_to_github": {"$ne": True},
                "publishing": {"$ne": True},
            },
            {"$set": {"publishing": True}},
        )
        return bool(res.modified_count)

    async def release_publish(self, review_id: str) -> None:
        """Clear the publishing claim after a failed publish so the user can retry."""
        await self._col.update_one({"_id": self._oid(review_id)}, {"$set": {"publishing": False}})

    async def update_finding(
        self,
        review_id: str,
        finding_id: str,
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Update a specific finding's status, severity, title, or note."""
        return await self.update_findings(review_id, [finding_id], updates)

    async def update_findings(
        self,
        review_id: str,
        finding_ids: list[str],
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Apply the same update to several findings in one write (§10.5 bulk actions).

        Returns None when the review or any of the findings does not exist.
        """
        doc = await self.get_by_id(review_id)
        if not doc:
            return None

        findings = doc.get("findings", [])
        wanted = set(finding_ids)
        matched: set[str] = set()
        accepted_count = 0
        rejected_count = 0

        for f in findings:
            if f.get("id") in wanted:
                for k, v in updates.items():
                    if v is not None:
                        f[k] = v
                matched.add(f["id"])

            status = f.get("status", "pending")
            if status in {"accepted", "edited"}:
                accepted_count += 1
            elif status == "rejected":
                rejected_count += 1

        if matched != wanted:
            return None

        stats = doc.get("stats", {})
        stats["accepted_count"] = accepted_count
        stats["rejected_count"] = rejected_count

        now = datetime.now(UTC)
        oid = ObjectId(review_id) if ObjectId.is_valid(review_id) else review_id
        await self._col.update_one(
            {"_id": oid},
            {
                "$set": {
                    "findings": findings,
                    "stats": stats,
                    "updated_at": now,
                }
            },
        )
        return await self.get_by_id(review_id)

    async def mark_published(
        self,
        review_id: str,
        github_review_id: str,
        github_review_url: str,
    ) -> dict[str, Any] | None:
        """Mark review as published to GitHub."""
        now = datetime.now(UTC)
        oid = ObjectId(review_id) if ObjectId.is_valid(review_id) else review_id
        await self._col.update_one(
            {"_id": oid},
            {
                "$set": {
                    "publishing": False,
                    "published_to_github": True,
                    "github_review_id": github_review_id,
                    "github_review_url": github_review_url,
                    "updated_at": now,
                }
            },
        )
        return await self.get_by_id(review_id)
