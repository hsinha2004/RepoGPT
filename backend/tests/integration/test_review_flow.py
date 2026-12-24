"""Reviews from the pull request to GitHub and back, with a scripted AI and a fake GitHub."""

from __future__ import annotations

import asyncio
import json
import re
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
import respx
from bson import ObjectId

from app.agents.review_graph import ReviewGraphRunner, _local_tokens
from app.core.config import Settings
from app.core.errors import AppError
from app.db.repositories.files import FileRepository
from app.db.repositories.repos import RepositoryRepository
from app.db.repositories.reviews import ReviewRepository
from app.db.repositories.symbols import SymbolRepository
from app.services.review.context import ReviewContextBuilder
from app.services.review.github import GitHubReviewClient
from app.services.review.service import ReviewService
from tests.fake_mongo import FakeDatabase

REPO = "607f1f77bcf86cd799439011"
USER = "607f1f77bcf86cd799439022"
PR = "https://github.com/octocat/hello/pull/7"
API = "https://api.github.com/repos/octocat/hello"
SECRET = "ghp_" + "a1B2c3D4e5" * 3 + "f6G7h8"  # built here so secret scanners skip it

BASE = "import os\n\n\ndef add(a, b):\n    return a + b\n"
DIFF = """\
--- a/calc.py
+++ b/calc.py
@@ -1,5 +1,8 @@
 import os
{blank}
{blank}
 def add(a, b):
-    return a + b
+    if a is None:
+        return undefined_name
+    total = a + b
+    return total
--- a/other.py
+++ b/other.py
@@ -1,1 +1,1 @@
-x = 1
+x = 2
""".replace("{blank}", " ")


def finding(**changes: Any) -> dict[str, Any]:
    return {
        "start_line": 5,
        "end_line": 6,
        "category": "bug",
        "severity": "high",
        "title": "None is not handled",
        "explanation": "Callers pass None.",
        "confidence": 0.9,
        **changes,
    }


class ScriptedLLM:
    """Answers per file; a list is given one after the other."""

    name = "gemini"

    def __init__(self, answers: dict[str, Any]) -> None:
        self.answers = {k: list(v) if isinstance(v, list) else [v] for k, v in answers.items()}
        self.prompts: list[str] = []

    async def complete(self, messages: list[Any], **_: Any) -> Any:
        prompt = messages[1].content
        self.prompts.append(prompt)
        path = next(p for p in self.answers if p in prompt)
        queue = self.answers[path]
        answer = queue.pop(0) if len(queue) > 1 else queue[0]
        text, reason = answer if isinstance(answer, tuple) else (answer, "stop")
        return SimpleNamespace(text=text, finish_reason=reason)


@pytest.fixture
async def db(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> FakeDatabase:
    db = FakeDatabase()
    monkeypatch.setattr("app.db.mongo.get_database", lambda: db)
    snapshot = tmp_path / "snapshots" / REPO / "base1"
    snapshot.mkdir(parents=True)
    (snapshot / "calc.py").write_text(BASE)
    (snapshot / "other.py").write_text("x = 1\n")
    await db.repositories.insert_one(
        {"_id": ObjectId(REPO), "owner_id": USER, "commit_sha": "base1", "status": "ready"}
    )
    return db


def service(tmp_path: Any, llm: Any) -> ReviewService:
    settings = Settings(DATA_DIR=str(tmp_path), APP_BASE_URL="https://repogpt.test/")
    files, symbols = FileRepository(), SymbolRepository()
    return ReviewService(
        review_repo=ReviewRepository(),
        repo_repo=RepositoryRepository(),
        file_repo=files,
        symbol_repo=symbols,
        runner=ReviewGraphRunner(settings=settings, llm_provider=llm),
        context_builder=ReviewContextBuilder(symbols, files),
        settings=settings,
    )


async def test_one_bad_finding_does_not_lose_the_others(db: FakeDatabase, tmp_path: Any) -> None:
    answer = json.dumps(
        [
            finding(
                start_line="5",
                end_line=5,
                confidence=95,
                suggested_code=["a", "b"],
                severity="URGENT",
            ),
            finding(start_line=None),
            finding(start_line="somewhere"),
            "not a finding",
        ]
    )
    llm = ScriptedLLM({"calc.py": f"Here you go:\n```json\n{answer}\n```", "other.py": "[]"})
    doc = await service(tmp_path, llm).create_review_from_diff(REPO, USER, DIFF)
    assert doc["status"] == "completed", doc["error"]
    by_ai = [f for f in doc["findings"] if f["origin"] == "llm"]
    assert [(f["start_line"], f["severity"], f["confidence"]) for f in by_ai] == [
        (5, "medium", 1.0)
    ]
    assert by_ai[0]["suggested_code"] == "a\nb"
    # Ruff's result is part of an AI review too, on the line of the new file.
    ruff = [f for f in doc["findings"] if f["origin"] == "static"]
    assert [(f["start_line"], f["severity"]) for f in ruff] == [(6, "high")]
    assert "undefined_name" in ruff[0]["title"]
    # The prompt numbers the new lines, so the model does not have to count.
    assert "    6 +        return undefined_name" in llm.prompts[0]


async def test_unreadable_answers_are_not_reported_as_clean(
    db: FakeDatabase, tmp_path: Any
) -> None:
    cut_off = ('[{"start_line": 5, "title": "Los', "length")
    llm = ScriptedLLM({"calc.py": cut_off, "other.py": ["I think it is fine!", "[]"]})
    doc = await service(tmp_path, llm).create_review_from_diff(REPO, USER, DIFF)
    assert doc["status"] == "completed"
    errors = {w["path"]: w.get("error") for w in doc["file_walkthrough"]}
    assert errors == {"calc.py": "Not reviewed: the AI's answer was cut off.", "other.py": None}
    assert "Not reviewed (1):** `calc.py`" in doc["summary"]

    broken = ScriptedLLM({"calc.py": "Sorry.", "other.py": "Sorry."})
    doc = await service(tmp_path, broken).create_review_from_diff(REPO, USER, DIFF)
    assert doc["status"] == "failed"
    assert "could not be read" in doc["error"]


class LocalLLM:
    """Like Ollama: reads ``room`` tokens and cuts a longer prompt without an error."""

    name = "ollama"

    def __init__(self, room: int = 8192, unreadable: str = "nothing") -> None:
        self.room, self.unreadable = room, unreadable
        self.read: list[str] = []

    async def complete(self, messages: list[Any], **_: Any) -> Any:
        prompt = messages[1].content
        size = _local_tokens(messages[0].content + prompt)
        if size > self.room:
            size = self.room // 2
        else:
            self.read.append(prompt)
        bug = re.search(r"^ *(\d+) \+.*letmein", prompt, re.M)
        found = [finding(start_line=int(bug[1]), end_line=int(bug[1]))] if bug else []
        text = "Sorry." if self.unreadable in prompt else json.dumps(found)
        return SimpleNamespace(
            text=text, finish_reason="stop", usage=SimpleNamespace(prompt_tokens=size)
        )


def long_diff(functions: int = 80) -> str:
    """A new file of 8 lines per function, with a bug in the first one."""
    lines = ['if password == "letmein": ok = True']
    for i in range(functions):
        lines += [f"def total_{i}(orders, month):", "    total = 0.0", "    for order in orders:"]
        lines += ['        if order["paid"] and order["month"] == month:']
        lines += ['            total += order["amount"]', "    return round(total, 2)", "", ""]
    added = "".join(f"+{line}\n" for line in lines)
    return f"--- /dev/null\n+++ b/long.py\n@@ -0,0 +1,{len(lines)} @@\n{added}"


async def test_a_long_file_is_reviewed_in_parts(db: FakeDatabase, tmp_path: Any) -> None:
    """Ollama cut a file of 725 lines to its last quarter; the review said low risk."""
    llm = LocalLLM()
    doc = await service(tmp_path, llm).create_review_from_diff(REPO, USER, long_diff())
    assert doc["status"] == "completed", doc["error"]
    assert [f["start_line"] for f in doc["findings"] if f["origin"] == "llm"] == [1]
    assert "Not reviewed" not in doc["summary"]
    assert len(llm.read) > 1
    # The model saw every line once, with its number in the whole file.
    seen = [int(n) for p in llm.read for n in re.findall(r"^ *(\d+) \+", p, re.M)]
    assert seen == list(range(1, 642))
    # A part starts with a function, not in the middle of one.
    assert all(re.search(r"@@\n +\d+ \+(def|if|$)", p, re.M) for p in llm.read)


async def test_a_part_that_was_not_reviewed_is_named(db: FakeDatabase, tmp_path: Any) -> None:
    llm = LocalLLM(unreadable="def total_79(")
    doc = await service(tmp_path, llm).create_review_from_diff(REPO, USER, long_diff())
    assert doc["status"] == "completed"
    assert [f["start_line"] for f in doc["findings"] if f["origin"] == "llm"] == [1]
    error = doc["file_walkthrough"][0]["error"]
    assert re.fullmatch(r"Not reviewed: lines \d+-641: the AI's answer was not .*", error), error
    assert "Not reviewed (1):** `long.py` (lines " in doc["summary"]


async def test_a_prompt_cut_by_the_model_is_not_reported_as_clean(
    db: FakeDatabase, tmp_path: Any
) -> None:
    too_long = "the change is too long for the AI model"
    # A model with less room than ours reads only the short last part.
    small = LocalLLM(room=2048)
    doc = await service(tmp_path, small).create_review_from_diff(REPO, USER, long_diff())
    error = doc["file_walkthrough"][0]["error"]
    assert error.startswith("Not reviewed: lines 1-"), error
    assert error.count(too_long) >= 3
    assert len(small.read) == 1

    # One line that is too long can not be split.
    huge = f"--- a/other.py\n+++ b/other.py\n@@ -1,1 +1,1 @@\n-x = 1\n+x = '{'ab ' * 9000}'\n"
    doc = await service(tmp_path, LocalLLM()).create_review_from_diff(REPO, USER, huge)
    assert doc["file_walkthrough"][0]["error"] == f"Not reviewed: lines 1-1: {too_long}."


async def test_uploaded_patch_is_stored_without_secrets_and_then_removed(
    db: FakeDatabase, tmp_path: Any
) -> None:
    diff = f'--- /dev/null\n+++ b/conf.py\n@@ -0,0 +1,1 @@\n+TOKEN = "{SECRET}"\n'
    svc = service(tmp_path, ScriptedLLM({"conf.py": "[]"}))
    pending = await svc.prepare_review_from_diff(REPO, USER, diff)
    assert "conf.py" in pending["diff_text"]
    assert SECRET not in str(db.reviews.docs)
    await svc.execute_review(str(pending["_id"]))
    assert "diff_text" not in db.reviews.docs[0]


async def test_patch_for_another_version_gets_no_invented_lint_errors(
    db: FakeDatabase, tmp_path: Any
) -> None:
    """The indexed file differs from the pull request's base: Ruff would see a jumbled file."""
    (tmp_path / "snapshots" / REPO / "base1" / "calc.py").write_text("def other():\n" + BASE)
    llm = ScriptedLLM({"calc.py": "[]", "other.py": "[]"})
    doc = await service(tmp_path, llm).create_review_from_diff(REPO, USER, DIFF)
    assert doc["status"] == "completed"
    assert doc["findings"] == []


async def test_decisions_made_at_the_same_time_are_both_kept(db: FakeDatabase) -> None:
    repo = ReviewRepository()
    doc = await repo.create_review(REPO, USER, {"type": "upload"})
    rid = str(doc["_id"])
    await repo.set_fields(
        rid, {"findings": [{"id": x, "status": "pending", "user_note": "n"} for x in "abc"]}
    )
    await asyncio.gather(
        repo.update_finding(rid, "a", {"status": "accepted", "user_note": None}),
        repo.update_finding(rid, "b", {"status": "rejected"}),
    )
    saved = (await repo.get_by_id(rid) or {})["findings"]
    assert [(f["id"], f["status"], f["user_note"]) for f in saved] == [
        ("a", "accepted", None),
        ("b", "rejected", "n"),
        ("c", "pending", "n"),
    ]
    assert await repo.update_findings(rid, ["a", "zzz"], {"status": "accepted"}) is None


def mock_pull_request(diff: str = DIFF) -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        if "diff" in request.headers["accept"]:
            return httpx.Response(200, text=diff)
        return httpx.Response(
            200, json={"title": "T", "base": {"sha": "base1"}, "head": {"sha": "h1"}}
        )

    respx.get(f"{API}/pulls/7").mock(side_effect=answer)


@respx.mock
async def test_commit_status_is_posted_only_when_switched_on(
    db: FakeDatabase, tmp_path: Any
) -> None:
    mock_pull_request()
    status = respx.post(f"{API}/statuses/h1").mock(return_value=httpx.Response(201, json={}))
    llm = ScriptedLLM({"calc.py": json.dumps([finding()]), "other.py": "[]"})
    svc = service(tmp_path, llm)
    await svc.create_review_from_pr(REPO, USER, PR, custom_token="tok")
    assert not status.called

    await RepositoryRepository().update_settings(REPO, {"commit_status": True})
    doc = await svc.create_review_from_pr(REPO, USER, PR, custom_token="tok")
    sent = [json.loads(c.request.content) for c in status.calls]
    assert [s["state"] for s in sent] == ["pending", "failure"]
    assert sent[1]["description"].startswith("Risk high, ")
    assert sent[1]["target_url"] == (
        f"https://repogpt.test/app/repos/{REPO}/reviews?review={doc['_id']}"
    )

    status.mock(return_value=httpx.Response(403, json={"message": "Resource not accessible"}))
    doc = await svc.create_review_from_pr(REPO, USER, PR, custom_token="tok")
    saved = await ReviewRepository().get_by_id(str(doc["_id"])) or {}
    assert saved["status"] == "completed"
    assert "commit statuses" in saved["commit_status_error"]


@respx.mock
@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (httpx.Response(401), "rejected the access token"),
        (httpx.Response(404), "could not find this pull request"),
        (httpx.Response(403, headers={"x-ratelimit-remaining": "0"}), "request limit"),
        (httpx.Response(403), "refused this action"),
        (httpx.Response(502, text="<html>secret internals"), "error (502)"),
        (httpx.ConnectError("no route"), "could not be reached"),
    ],
)
async def test_github_problems_are_explained(
    db: FakeDatabase, tmp_path: Any, answer: Any, expected: str
) -> None:
    kind = "side_effect" if isinstance(answer, Exception) else "return_value"
    respx.get(f"{API}/pulls/7").mock(**{kind: answer})
    doc = await service(tmp_path, ScriptedLLM({})).create_review_from_pr(REPO, USER, PR)
    assert doc["status"] == "failed"
    assert expected in doc["error"]
    assert "secret internals" not in doc["error"]


@respx.mock
async def test_published_comments_cover_the_right_lines() -> None:
    route = respx.post(f"{API}/pulls/7/reviews").mock(
        return_value=httpx.Response(200, json={"id": 1})
    )
    base = {"path": "a.py", "severity": "high", "category": "bug", "title": "T", "explanation": "E"}
    accepted = [
        {**base, "start_line": 3, "end_line": 5, "exact_lines": True, "suggested_code": "x"},
        {**base, "start_line": 8, "end_line": 8, "exact_lines": False, "suggested_code": "a```b"},
    ]
    client = GitHubReviewClient(token="tok")
    await client.publish_review_comments("octocat", "hello", 7, "S", accepted, commit_id="h1")
    sent = json.loads(route.calls[0].request.content)
    assert sent["commit_id"] == "h1"
    assert sent["event"] == "COMMENT"
    several, single = sent["comments"]
    assert (several["start_line"], several["line"], several["start_side"]) == (3, 5, "RIGHT")
    assert "```suggestion\nx\n```" in several["body"]
    assert "start_line" not in single
    # Not a one-click suggestion, because the lines were moved into the diff.
    assert "````\na```b\n````" in single["body"]

    # GitHub refuses a line: the findings are still delivered, as text.
    route.mock(side_effect=[httpx.Response(422, json={}), httpx.Response(200, json={"id": 2})])
    result = await client.publish_review_comments("octocat", "hello", 7, "S", accepted)
    assert result["id"] == 2
    retried = json.loads(route.calls[-1].request.content)
    assert "comments" not in retried
    assert "`a.py` lines 3-5" in retried["body"]
    assert "suggestion" not in retried["body"]

    with pytest.raises(AppError, match="token is needed"):
        await GitHubReviewClient().publish_review_comments("o", "r", 7, "S", accepted)
