"""Minimal in-memory stand-in for async Mongo collections.

Documents are copied on the way in and out, like a real database: a test cannot pass because two
places happen to share one dict.
"""

from __future__ import annotations

import re
from copy import deepcopy
from types import SimpleNamespace
from typing import Any

from bson import ObjectId

_MISSING = object()


def _get(doc: Any, path: str) -> Any:
    for i, part in enumerate(parts := path.split(".")):
        if isinstance(doc, list):  # "findings.id": the ids of all findings
            found = [_get(item, ".".join(parts[i:])) for item in doc]
            return [v for v in found if v is not _MISSING]
        if not isinstance(doc, dict) or part not in doc:
            return _MISSING
        doc = doc[part]
    return doc


def _set(doc: dict[str, Any], path: str, value: Any) -> None:
    *parents, last = path.split(".")
    for part in parents:
        doc = doc.setdefault(part, {})
    doc[last] = value


def _matches_one(value: Any, cond: Any) -> bool:
    if isinstance(cond, dict) and any(k.startswith("$") for k in cond):
        present = value is not _MISSING and value is not None
        for op, arg in cond.items():
            if op == "$in":
                ok = any(_matches_one(value, a) for a in arg)
            elif op == "$nin":
                ok = not any(_matches_one(value, a) for a in arg)
            elif op == "$all":
                ok = all(_matches_one(value, a) for a in arg)
            elif op == "$ne":
                ok = not _matches_one(value, arg)
            elif op == "$exists":
                ok = (value is not _MISSING) == arg
            elif op == "$gte":
                ok = present and value >= arg
            elif op == "$gt":
                ok = present and value > arg
            elif op == "$lt":
                ok = present and value < arg
            elif op == "$lte":
                ok = present and value <= arg
            elif op == "$regex":
                flags = re.IGNORECASE if "i" in cond.get("$options", "") else 0
                ok = present and re.search(arg, value, flags) is not None
            elif op == "$options":
                ok = True
            elif op == "$elemMatch":
                ok = present and any(matches(item, arg) for item in value)
            else:
                raise NotImplementedError(op)
            if not ok:
                return False
        return True
    if value is _MISSING:
        return cond is None
    return bool(value == cond or (isinstance(value, list) and cond in value))


def matches(doc: dict[str, Any], query: dict[str, Any]) -> bool:
    for key, cond in query.items():
        if key == "$and":
            ok = all(matches(doc, q) for q in cond)
        elif key == "$or":
            ok = any(matches(doc, q) for q in cond)
        else:
            ok = _matches_one(_get(doc, key), cond)
        if not ok:
            return False
    return True


class FakeCursor:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self.docs = docs

    def sort(self, key: Any, direction: int = 1) -> FakeCursor:
        for k, d in reversed(key if isinstance(key, list) else [(key, direction)]):
            present = [x for x in self.docs if _get(x, k) not in (_MISSING, None)]
            absent = [x for x in self.docs if _get(x, k) in (_MISSING, None)]
            present.sort(key=lambda x: _get(x, k), reverse=d < 0)
            self.docs = present + absent if d < 0 else absent + present
        return self

    def skip(self, n: int) -> FakeCursor:
        self.docs = self.docs[n:]
        return self

    def limit(self, n: int) -> FakeCursor:
        self.docs = self.docs[:n] if n else self.docs
        return self

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        return [deepcopy(d) for d in self.docs[:length]]

    async def __aiter__(self) -> Any:
        for d in self.docs:
            yield deepcopy(d)


class FakeCollection:
    def __init__(self, docs: list[dict[str, Any]] | None = None) -> None:
        self.docs = list(docs or [])

    def find(self, query: dict[str, Any] | None = None, _projection: Any = None) -> FakeCursor:
        return FakeCursor([d for d in self.docs if matches(d, query or {})])

    async def find_one(
        self, query: dict[str, Any], _projection: Any = None, sort: Any = None
    ) -> dict[str, Any] | None:
        cursor = self.find(query)
        found = await (cursor.sort(sort) if sort else cursor).to_list(1)
        return found[0] if found else None

    async def count_documents(self, query: dict[str, Any]) -> int:
        return len(self.find(query).docs)

    async def insert_one(self, doc: dict[str, Any]) -> Any:
        doc.setdefault("_id", ObjectId())
        self.docs.append(deepcopy(doc))
        return SimpleNamespace(inserted_id=doc["_id"])

    async def insert_many(self, docs: list[dict[str, Any]], ordered: bool = True) -> Any:
        _ = ordered
        ids = [(await self.insert_one(d)).inserted_id for d in docs]
        return SimpleNamespace(inserted_ids=ids)

    def _apply(self, doc: dict[str, Any], update: dict[str, Any], inserting: bool) -> None:
        for op, fields in deepcopy(update).items():
            for path, value in fields.items():
                if op == "$set" or (op == "$setOnInsert" and inserting):
                    _set(doc, path, value)
                elif op == "$inc":
                    current = _get(doc, path)
                    _set(doc, path, (0 if current is _MISSING else current) + value)
                elif op in ("$push", "$addToSet"):
                    items = (
                        value["$each"] if isinstance(value, dict) and "$each" in value else [value]
                    )
                    current = [] if _get(doc, path) is _MISSING else _get(doc, path)
                    new = [i for i in items if op == "$push" or i not in current]
                    _set(doc, path, current + new)
                elif op == "$pull":
                    kept = [i for i in _get(doc, path) or [] if not matches(i, value)]
                    _set(doc, path, kept)
                elif op == "$unset":
                    doc.pop(path, None)
                elif op != "$setOnInsert":
                    raise NotImplementedError(op)

    async def _update(
        self, query: dict[str, Any], update: dict[str, Any], upsert: bool, many: bool
    ) -> Any:
        found = [d for d in self.docs if matches(d, query)][: None if many else 1]
        changed = 0
        for doc in found:
            before = deepcopy(doc)
            self._apply(doc, update, inserting=False)
            changed += doc != before
        upserted = None
        if not found and upsert:
            doc = {k: v for k, v in query.items() if not isinstance(v, dict)}
            self._apply(doc, update, inserting=True)
            upserted = doc.setdefault("_id", ObjectId())
            self.docs.append(doc)
        return SimpleNamespace(
            matched_count=len(found), modified_count=changed, upserted_id=upserted
        )

    async def update_one(
        self,
        query: dict[str, Any],
        update: dict[str, Any],
        upsert: bool = False,
        array_filters: list[dict[str, Any]] | None = None,
    ) -> Any:
        if array_filters:
            return self._update_items(query, update, array_filters[0])
        return await self._update(query, update, upsert, many=False)

    def _update_items(
        self, query: dict[str, Any], update: dict[str, Any], item_filter: dict[str, Any]
    ) -> Any:
        """``findings.$[f].status`` with one array filter such as ``{"f.id": {"$in": [...]}}``."""
        doc = next((d for d in self.docs if matches(d, query)), None)
        wanted = {key.split(".", 1)[1]: cond for key, cond in item_filter.items()}
        for path, value in update["$set"].items() if doc else ():
            array, placeholder, field = (*path.split(".", 2), "", "")[:3]
            if not placeholder.startswith("$["):
                _set(doc, path, value)
                continue
            for item in doc[array]:
                if matches(item, wanted):
                    _set(item, field, deepcopy(value))
        return SimpleNamespace(matched_count=int(doc is not None), modified_count=1)

    async def update_many(
        self, query: dict[str, Any], update: dict[str, Any], upsert: bool = False
    ) -> Any:
        return await self._update(query, update, upsert, many=True)

    async def find_one_and_update(
        self,
        query: dict[str, Any],
        update: dict[str, Any],
        upsert: bool = False,
        return_document: bool = False,
    ) -> dict[str, Any] | None:
        before = await self.find_one(query)
        result = await self.update_one(query, update, upsert)
        if not return_document:
            return before
        return await self.find_one({"_id": before["_id"] if before else result.upserted_id})

    async def bulk_write(self, ops: list[Any], ordered: bool = True) -> Any:
        _ = ordered
        results = [await self.update_one(op._filter, op._doc, bool(op._upsert)) for op in ops]
        return SimpleNamespace(
            modified_count=sum(r.modified_count for r in results),
            upserted_count=sum(r.upserted_id is not None for r in results),
        )

    async def delete_one(self, query: dict[str, Any]) -> Any:
        for i, d in enumerate(self.docs):
            if matches(d, query):
                del self.docs[i]
                return SimpleNamespace(deleted_count=1)
        return SimpleNamespace(deleted_count=0)

    async def delete_many(self, query: dict[str, Any]) -> Any:
        before = len(self.docs)
        self.docs = [d for d in self.docs if not matches(d, query)]
        return SimpleNamespace(deleted_count=before - len(self.docs))


class FakeDatabase:
    """Patch ``app.db.mongo.get_database`` with ``lambda: db``; every repository class uses it."""

    def __init__(self) -> None:
        self.collections: dict[str, FakeCollection] = {}

    def __getitem__(self, name: str) -> FakeCollection:
        return self.collections.setdefault(name, FakeCollection())

    def __getattr__(self, name: str) -> FakeCollection:
        return self[name]
