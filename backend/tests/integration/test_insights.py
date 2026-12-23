"""Impact of a change, what the last sync changed, package check, and feedback questions."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.deps import get_current_user
from app.db.repositories.benchmarks import BenchmarkRepository
from app.db.repositories.jobs import JobRepository
from app.jobs import tasks
from app.main import create_app
from app.schemas.security import PackageCheckResponse
from app.services.graph.analyzer import impact_of
from app.services.indexing import sync as sync_module
from tests.fake_mongo import FakeDatabase
from tests.integration.test_import_and_sync import FILES, db, imported, make_zip  # noqa: F401

USER = {"_id": "u1", "email": "a@example.com", "role": "user"}


@pytest.fixture
async def http(db: FakeDatabase, monkeypatch: pytest.MonkeyPatch) -> Any:  # noqa: F811
    monkeypatch.setattr("app.core.deps.get_database", lambda: db)
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: USER
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test/api/v1") as client:
        yield client


def test_impact_goes_through_other_files_and_prefers_certain_links() -> None:
    def edge(source: str, target: str, symbol: str | None = None, guess: bool = False) -> Any:
        return {"source": source, "target": target, "symbol": symbol, "heuristic": guess}

    edges = [
        edge("service", "db"),
        edge("service", "db", "connect", guess=True),  # the same pair: still an import
        edge("api", "service"),
        edge("web", "api", "HTTP /tasks", guess=True),
        edge("web", "service", guess=True),
        edge("page", "web"),
        edge("db", "page"),  # a loop back to the start
        edge("other", "unrelated"),
    ]
    found = {f["path"]: f for f in impact_of(edges, "db")}
    assert set(found) == {"service", "api", "web", "page"}
    assert found["service"] | {"symbols": 0} == {
        "path": "service", "distance": 1, "via": "db", "certain": True, "symbols": 0,
    }  # fmt: skip
    assert found["service"]["symbols"] == ["connect"]
    assert (found["api"]["distance"], found["api"]["certain"]) == (2, True)
    assert (found["web"]["distance"], found["web"]["certain"]) == (2, False)
    assert (found["page"]["distance"], found["page"]["certain"]) == (3, False)
    assert impact_of(edges, "page")[0]["path"] == "db"
    assert impact_of([], "db") == []


async def test_impact_of_an_imported_repository(http: Any, tmp_path: Path) -> None:
    files = {
        **FILES,
        "tests/test_main.py": "from app.main import start\n\n\ndef test_it():\n    start()\n",
    }
    repo_id = await imported(tmp_path, files)
    res = await http.get(f"/repos/{repo_id}/impact", params={"path": "app/settings.py"})
    assert res.status_code == 200, res.text
    assert [(f["path"], f["distance"], f["is_test"]) for f in res.json()["files"]] == [
        ("app/main.py", 1, False),
        ("tests/test_main.py", 2, True),
    ]
    assert res.json()["files"][0]["symbols"] == ["load"]
    missing = await http.get(f"/repos/{repo_id}/impact", params={"path": "nope.py"})
    assert missing.status_code == 404


async def test_changes_of_the_last_sync(
    http: Any,
    db: FakeDatabase,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo_id = await imported(tmp_path)
    assert (await http.get(f"/repos/{repo_id}/changes")).json() is None
    real_sync = sync_module.IncrementalSyncService.sync_repository

    async def sync(files: dict[str, str]) -> dict[str, Any]:
        archive = make_zip(tmp_path / "next.zip", files)

        async def from_zip(self: Any, rid: str, **_: Any) -> Any:
            return await real_sync(self, rid, archive_path=archive)

        monkeypatch.setattr(sync_module.IncrementalSyncService, "sync_repository", from_zip)
        job = await JobRepository().create_job("sync", repo_id, "u1")
        await tasks._async_sync_runner(str(job["_id"]), repo_id)
        return (await http.get(f"/repos/{repo_id}/changes")).json()

    async def free(*_: Any) -> None: ...

    monkeypatch.setattr(tasks, "_acquire_repo_lock", free)
    monkeypatch.setattr(tasks, "_release_repo_lock", free)

    new_main = FILES["app/main.py"].replace("start(port=8000)", "start(port=9000, debug=False)")
    new = {**FILES, "app/main.py": new_main, "app/extra.py": "def helper():\n    pass\n"}
    del new["app/settings.py"]
    changes = await sync(new)
    assert changes["files_added"] == ["app/extra.py"]
    assert changes["files_changed"] == ["app/main.py"]
    assert changes["files_removed"] == ["app/settings.py"]
    assert [s["name"] for s in changes["symbols_added"]] == ["helper"]
    assert [s["name"] for s in changes["symbols_removed"]] == ["load"]
    [signature] = changes["signatures_changed"]
    assert (signature["name"], "8000" in signature["before"], "9000" in signature["after"]) == (
        "start",
        True,
        True,
    )
    assert changes["totals"]["files_added"] == 1
    assert changes["compare_url"] is None  # an upload has no GitHub page

    # The same files again: the older, real changes stay visible.
    assert await sync(new) == changes

    # A new index format redoes every file, but nothing in the repository changed.
    await db.repositories.update_one({}, {"$set": {"indexed_with": {"version": 0}}})
    assert await sync(new) == changes
    assert "changes" not in db.jobs.docs[-1]

    await db.repositories.update_one(
        {}, {"$set": {"source": {"type": "github", "owner": "o", "name": "r"}}}
    )
    url = (await http.get(f"/repos/{repo_id}/changes")).json()["compare_url"]
    assert (
        url == f"https://github.com/o/r/compare/{changes['from_commit']}...{changes['to_commit']}"
    )


async def test_package_check_runs_on_request_and_is_remembered(
    http: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.api.v1 import insights

    repo_id = await imported(tmp_path)
    store: dict[str, str] = {}
    folders: list[str] = []

    class Redis:
        async def get(self, key: str) -> str | None:
            return store.get(key)

        async def set(self, key: str, value: str, ex: int) -> None:
            assert ex > 0
            store[key] = value

    async def check(folder: str, commit: str) -> PackageCheckResponse:
        folders.append(folder)
        return PackageCheckResponse(
            commit_sha=commit, checked_at=datetime.now(UTC), files=[], packages_checked=1,
            vulnerable=[],
        )  # fmt: skip

    monkeypatch.setattr(insights, "get_redis", Redis)
    monkeypatch.setattr(insights, "check_packages", check)
    url = f"/repos/{repo_id}/package-check"
    assert (await http.get(url)).json() is None
    ran = (await http.post(url)).json()
    assert ran["packages_checked"] == 1
    assert (Path(folders[0]) / "requirements.txt").is_file()
    assert (await http.get(url)).json() == ran
    assert len(folders) == 1


async def test_marked_down_answer_becomes_a_benchmark_question(
    http: Any,
    db: FakeDatabase,  # noqa: F811
    tmp_path: Path,
) -> None:
    repo_id = await imported(tmp_path)
    chat = (await http.post(f"/repos/{repo_id}/conversations", json={})).json()
    ids = []
    for role, text in (("user", "Where is load?"), ("assistant", "In main.py"), ("user", "Sure?")):
        doc = {"conversation_id": chat["id"], "user_id": "u1", "role": role, "content": text}
        ids.append(
            str(
                (await db.messages.insert_one({**doc, "created_at": datetime.now(UTC)})).inserted_id
            )
        )

    async def rate(rating: str, files: list[str], message: str = ids[1]) -> Any:
        body = {"rating": rating, "expected_files": files}
        return await http.post(f"/messages/{message}/feedback", json=body)

    async def questions() -> list[Any]:
        found = await BenchmarkRepository().get_benchmark(f"feedback:{repo_id}")
        return found["questions"] if found else []

    assert (await rate("down", [])).status_code == 200
    assert await questions() == []  # without the right file nothing can be measured
    assert (await rate("down", ["no/such.py"])).status_code == 422
    for _ in range(2):
        res = await rate("down", ["app/settings.py", "app/settings.py"])
    assert res.json()["expected_files"] == ["app/settings.py", "app/settings.py"]
    [question] = await questions()
    assert (question["question"], question["expected_files"], question["id"]) == (
        "Where is load?",
        ["app/settings.py"],
        ids[1],
    )

    await rate("up", ["app/settings.py"])
    assert await questions() == []
    await rate("down", ["app/settings.py"])
    await BenchmarkRepository().delete_questions_of_user("u1")
    assert await questions() == []
    await BenchmarkRepository().delete_for_repo(repo_id)
    assert db.benchmarks.docs == []


async def test_feedback_benchmark_runs_from_the_command_line(
    db: FakeDatabase,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from argparse import Namespace

    from app.services.eval.cli import execute_cli

    repo_id = await imported(tmp_path)
    args = Namespace(
        benchmark="feedback", repo_id=repo_id, strategies="keyword", generate=False,
        out=str(tmp_path / "out"),
    )  # fmt: skip
    with pytest.raises(SystemExit, match="No questions yet"):
        await execute_cli(args)
    question = {"id": "m1", "question": "where is load", "category": "feedback",
                "expected_files": ["app/settings.py"]}  # fmt: skip
    await BenchmarkRepository().add_feedback_question(repo_id, "Demo", "u1", question)
    await execute_cli(args)
    report = (tmp_path / "out" / "report.md").read_text(encoding="utf-8")
    assert "keyword" in report
    assert db.eval_runs.docs[0]["status"] == "completed", db.eval_runs.docs[0]
