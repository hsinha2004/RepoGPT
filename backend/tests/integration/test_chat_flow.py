"""Chat from question to saved answer: real search code, in-memory database, offline AI."""

# ruff: noqa: F811  (the db fixture is imported and used as an argument)
from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app.core import deps
from app.core.config import get_settings
from app.core.deps import get_current_user
from app.db.repositories.conversations import ConversationRepository
from app.db.repositories.messages import MessageRepository
from app.main import create_app
from app.services.chat.cache import AnswerCache
from app.services.chat.service import ChatService
from app.services.indexing.vector.factory import get_vector_store
from app.services.llm.fake import FakeProvider
from app.services.retrieval.candidates import WARNINGS, files_under
from app.services.retrieval.embedding_model import repo_embedding_model
from app.services.retrieval.service import RetrievalService
from tests.fake_mongo import FakeDatabase
from tests.integration.test_import_and_sync import FILES, db, imported  # noqa: F401

OTHER = {
    "README.md": "# Billing\n",
    "billing/invoice.py": "def create_invoice(total):\n    return total\n",
}


class MemoryCache(AnswerCache):
    def __init__(self) -> None:
        super().__init__(None)
        self.data: dict[str, Any] = {}

    async def get(self, cache_key: str) -> dict[str, Any] | None:
        return self.data.get(cache_key)

    async def set(self, cache_key: str, data: dict[str, Any]) -> None:
        self.data[cache_key] = json.loads(json.dumps(data))


def service(llm: Any = None) -> ChatService:
    settings = get_settings()
    return ChatService(
        settings,
        retrieval_service=RetrievalService(settings),
        llm_provider=llm or FakeProvider(),
        answer_cache=MemoryCache(),
    )


async def ask(chat: ChatService, conv_id: str, text: str, **kwargs: Any) -> dict[str, Any]:
    """Send a message and return the last data of each kind of event."""
    events: dict[str, Any] = {"status": []}
    async for e in chat.stream_message(conv_id, "u1", text, **kwargs):
        data = json.loads(e["data"])
        if e["event"] == "status":
            events["status"].append(data["detail"])
        else:
            events[e["event"]] = data
    return events


async def new_conversation(repo_id: str, extra: list[str] | None = None) -> str:
    conv = await ConversationRepository().create(repo_id, "u1", "New Conversation", extra)
    return str(conv["_id"])


@pytest.mark.asyncio
async def test_answer_is_saved_with_its_sources_and_cached(
    db: FakeDatabase,
    tmp_path: Path,
) -> None:
    repo_id = await imported(tmp_path)
    chat, conv_id = service(), await new_conversation(repo_id)

    events = await ask(chat, conv_id, "Where is start defined?")
    assert "error" not in events and events["done"]["cached"] is False
    question, answer = await MessageRepository().list_by_conversation(conv_id)
    assert (question["role"], answer["status"]) == ("user", "complete")
    assert answer["content"] == events["citations"]["text"]
    assert any(s["path"] == "app/main.py" for s in answer["sources"])
    assert answer["trace"]["warnings"] == []

    again = await ask(chat, await new_conversation(repo_id), "where is start defined")
    assert again["done"]["cached"] is True
    # An index built again must not replay answers of the old one.
    db["repositories"].docs[0]["last_indexed_at"] = "later"
    fresh = await ask(chat, await new_conversation(repo_id), "where is start defined")
    assert fresh["done"]["cached"] is False


@pytest.mark.asyncio
async def test_regenerate_replaces_the_answer_in_place(
    db: FakeDatabase,
    tmp_path: Path,
) -> None:
    repo_id = await imported(tmp_path)
    chat, conv_id = service(), await new_conversation(repo_id)
    await ask(chat, conv_id, "Where is start defined?")
    await ask(chat, conv_id, "And what does load do?")
    messages = await MessageRepository().list_by_conversation(conv_id)
    first_answer = str(messages[1]["_id"])
    await MessageRepository().update_feedback(first_answer, "down")

    events = await ask(chat, conv_id, "ignored", regenerate_of=first_answer)

    after = await MessageRepository().list_by_conversation(conv_id)
    assert [m["_id"] for m in after] == [m["_id"] for m in messages]
    assert after[0]["content"] == "Where is start defined?"
    assert events["meta"]["message_id"] == first_answer and after[1]["feedback"] is None
    assert after[2:] == messages[2:]
    conv = await ConversationRepository().get_by_id(conv_id)
    assert conv is not None and conv["message_count"] == 4

    # A question is not an answer, and another conversation's answer is not reachable.
    assert (await ask(chat, conv_id, "x", regenerate_of=str(messages[0]["_id"])))["error"]
    other = await new_conversation(repo_id)
    assert (await ask(chat, other, "x", regenerate_of=first_answer))["error"]


class BrokenProvider(FakeProvider):
    async def stream(self, messages: Any, **kwargs: Any) -> AsyncIterator[Any]:  # type: ignore[override]
        raise RuntimeError("model crashed")
        yield


@pytest.mark.asyncio
async def test_a_failed_regenerate_keeps_the_old_answer(
    db: FakeDatabase,
    tmp_path: Path,
) -> None:
    repo_id = await imported(tmp_path)
    conv_id = await new_conversation(repo_id)
    await ask(service(), conv_id, "Where is start defined?")
    before = await MessageRepository().list_by_conversation(conv_id)

    events = await ask(service(BrokenProvider()), conv_id, "x", regenerate_of=str(before[1]["_id"]))
    assert events["error"]["code"] == "GENERATION_FAILED"
    assert await MessageRepository().list_by_conversation(conv_id) == before


@pytest.mark.asyncio
async def test_only_the_chosen_files_are_searched(
    db: FakeDatabase,
    tmp_path: Path,
) -> None:
    repo_id = await imported(tmp_path, {**FILES, "docs/start.md": "# Start\n\nHow start works.\n"})
    chat, conv_id = service(), await new_conversation(repo_id)

    events = await ask(chat, conv_id, "Where is start defined?", paths=["docs/"])
    assert {s["path"] for s in events["sources"]} == {"docs/start.md"}
    saved = await MessageRepository().list_by_conversation(conv_id)
    assert saved[0]["paths"] == ["docs/"]

    events = await ask(chat, conv_id, "Where is start defined?", paths=["nowhere"])
    assert events["error"]["code"] == "NO_FILES"
    assert len(await MessageRepository().list_by_conversation(conv_id)) == 2


def test_files_under() -> None:
    files = ["a/b.py", "a/c/d.py", "ab/e.py", "f.py"]
    assert files_under(files, ["a"]) == ["a/b.py", "a/c/d.py"]
    assert files_under(files, ["/a/c/", "f.py"]) == ["a/c/d.py", "f.py"]
    assert files_under(files, ["", "/"]) == []


@pytest.mark.asyncio
async def test_a_question_over_two_repositories(
    db: FakeDatabase,
    tmp_path: Path,
) -> None:
    main_id = await imported(tmp_path)
    other_id = await imported(tmp_path, OTHER)
    conv_id = await new_conversation(main_id, [other_id])

    events = await ask(service(), conv_id, "Where are create_invoice and start defined?")
    found = {(s["repo_id"], s["path"]) for s in events["sources"]}
    assert (other_id, "billing/invoice.py") in found
    assert (main_id, "app/main.py") in found


@pytest.mark.asyncio
async def test_a_dead_vector_store_is_reported_and_not_cached(
    db: FakeDatabase,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo_id = await imported(tmp_path)
    chat = service()

    async def down(**_: Any) -> list[Any]:
        raise ConnectionError("chroma is down")

    monkeypatch.setattr(chat.retrieval.vector_search, "search", down)
    events = await ask(chat, await new_conversation(repo_id), "Where is start defined?")
    assert WARNINGS["vector_results"] in events["status"]
    assert any(s["path"] == "app/main.py" for s in events["sources"])
    assert chat.cache.data == {}  # type: ignore[attr-defined]

    # Meaning search alone has nothing to fall back to.
    events = await ask(
        chat, await new_conversation(repo_id), "Where is start defined?", strategy="vector"
    )
    assert events["error"]["code"] == "GENERATION_FAILED"


@pytest.mark.asyncio
async def test_a_missing_vector_index_is_reported(db: FakeDatabase, tmp_path: Path) -> None:
    """After the Chroma server was replaced, search must not quietly get worse."""
    repo_id = await imported(tmp_path)
    model = repo_embedding_model(await db.repositories.find_one({}), get_settings())
    get_vector_store(repo_id, model).drop()
    events = await ask(service(), await new_conversation(repo_id), "Where is start defined?")
    assert WARNINGS["vector_results"] in events["status"]
    assert events["sources"]


@pytest.fixture
async def api(db: FakeDatabase, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncClient]:
    monkeypatch.setattr(deps, "get_database", lambda: db)
    app = create_app()
    await db.users.insert_many(
        [
            {"_id": "u1", "email": "owner@example.com", "is_active": True},
            {"_id": "u2", "email": "viewer@example.com", "is_active": True},
        ]
    )
    who = {"id": "u1"}
    app.dependency_overrides[get_current_user] = lambda: {"_id": who["id"], "role": "user"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test/api/v1") as c:
        c.who = who  # type: ignore[attr-defined]
        yield c


@pytest.mark.asyncio
async def test_share_link_shows_the_chat_until_it_is_turned_off(
    db: FakeDatabase,
    api: AsyncClient,
    tmp_path: Path,
) -> None:
    repo_id = await imported(tmp_path)
    conv_id = await new_conversation(repo_id)
    await ask(service(), conv_id, "Where is start defined?")

    token = (await api.post(f"/conversations/{conv_id}/share")).json()["share_token"]
    assert (await api.post(f"/conversations/{conv_id}/share")).json()["share_token"] == token
    shared = await api.get(f"/shared/{token}")
    assert shared.status_code == 200
    body = shared.json()
    assert [m["role"] for m in body["messages"]] == ["user", "assistant"]
    assert set(body["messages"][1]) == {"role", "content", "citations", "created_at"}
    assert "owner@example.com" not in shared.text and "u1" not in shared.text

    # The link dies with the access of the person who made it.
    db["repositories"].docs[0]["owner_id"] = "someone-else"
    assert (await api.get(f"/shared/{token}")).status_code == 404
    db["repositories"].docs[0]["owner_id"] = "u1"

    assert (await api.delete(f"/conversations/{conv_id}/share")).status_code == 204
    assert (await api.get(f"/shared/{token}")).status_code == 404


@pytest.mark.asyncio
async def test_viewers_cannot_share_and_extra_repositories_need_access(
    db: FakeDatabase,
    api: AsyncClient,
    tmp_path: Path,
) -> None:
    repo_id, private_id = await imported(tmp_path), await imported(tmp_path, OTHER)
    await db.repo_members.insert_one({"repo_id": repo_id, "user_id": "u2", "role": "viewer"})
    api.who["id"] = "u2"  # type: ignore[attr-defined]

    made = await api.post(f"/repos/{repo_id}/conversations", json={})
    assert made.status_code == 201
    assert (await api.post(f"/conversations/{made.json()['id']}/share")).status_code == 404

    both = await api.post(f"/repos/{repo_id}/conversations", json={"extra_repo_ids": [private_id]})
    assert both.status_code == 404
