"""Admin endpoints return raw Mongo documents; ObjectIds must become strings at any depth."""

import json

from bson import ObjectId

from app.api.v1.admin import plain


def test_object_ids_become_strings_at_any_depth() -> None:
    oid = ObjectId()
    doc = {"_id": oid, "user_id": oid, "meta": {"repo_id": oid}, "ids": [oid, "x"], "n": 3}
    out = plain(doc)
    assert out == {
        "_id": str(oid),
        "user_id": str(oid),
        "meta": {"repo_id": str(oid)},
        "ids": [str(oid), "x"],
        "n": 3,
    }
    json.dumps(out)  # serialisable
