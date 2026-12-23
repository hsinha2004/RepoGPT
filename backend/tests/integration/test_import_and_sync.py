"""The import, its retry and the sync, run end to end against an in-memory database."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Any

import pytest

from app.core.errors import AppError
from app.db import mongo
from app.db.repositories.jobs import JobRepository
from app.db.repositories.repos import RepositoryRepository
from app.jobs import tasks
from app.services.indexing.sync import IncrementalSyncService
from app.services.ingestion import pipeline as pipeline_module
from app.services.ingestion.pipeline import IngestionPipeline
from app.services.ingestion.stages import INDEX_VERSION, cap_chunks
from tests.fake_mongo import FakeDatabase

# Built here so secret scanners skip it.
SECRET = "Xk9" + "pLm2Qr7" + "vTz4Wb8"

FILES = {
    "README.md": "# Demo\n\nHow to run it.\n",
    "requirements.txt": "fastapi==0.115.0\nuvicorn\n",
    "app/__init__.py": "",
    "app/main.py": (
        '"""Starts the app."""\n'
        "from fastapi import FastAPI\n"
        "from app.settings import load\n\n"
        "app = FastAPI()\n\n\n"
        "def start(port=8000):\n    return load(port)\n"
    ),
    "app/settings.py": (
        f'"""Settings. password = "{SECRET}" """\n\n\n'
        f'def load(port, password="{SECRET}"):\n    return port\n'
    ),
}


def make_zip(path: Path, files: dict[str, str]) -> str:
    with zipfile.ZipFile(path, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return str(path)


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FakeDatabase:
    from app.core.config import get_settings

    fake = FakeDatabase()
    monkeypatch.setattr(mongo, "get_database", lambda: fake)
    monkeypatch.setattr(pipeline_module, "get_database", lambda: fake)
    monkeypatch.setattr(get_settings(), "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(get_settings(), "VECTOR_STORE", "faiss")
    return fake


async def new_repo(source: dict[str, Any] | None = None) -> tuple[str, str]:
    repo = await RepositoryRepository().create_repository(
        owner_id="u1",
        source=source or {"type": "upload", "upload_filename": "demo.zip"},
        display_name="Demo",
        embedding_config={"provider": "fake", "model": "fake-256d"},
    )
    job = await JobRepository().create_job("ingest", str(repo["_id"]), "u1")
    return str(repo["_id"]), str(job["_id"])


async def imported(tmp_path: Path, files: dict[str, str] = FILES) -> str:
    repo_id, job_id = await new_repo()
    archive = make_zip(tmp_path / "v1.zip", files)
    await IngestionPipeline(job_id, repo_id).run(archive_file_path=archive)
    return repo_id


@pytest.mark.asyncio
async def test_import_stores_no_secret_and_links_symbols_to_chunks(
    db: FakeDatabase, tmp_path: Path
) -> None:
    repo_id = await imported(tmp_path)

    for name, collection in db.collections.items():
        assert SECRET not in json.dumps(collection.docs, default=str), name
    keyword_index = next((tmp_path / "data" / "indexes" / repo_id).rglob("*.json"))
    assert keyword_index.exists()

    load = next(s for s in db.symbols.docs if s["name"] == "load")
    chunk_ids = {c["_id"] for c in db.chunks.docs}
    assert load["chunk_ids"] and set(load["chunk_ids"]) <= chunk_ids
    assert "REDACTED" in load["signature"]  # the function is still found, without its secret

    repo = await RepositoryRepository().get_by_id(repo_id)
    assert repo and repo["status"] == "ready"
    assert repo["indexed_with"] == {"version": INDEX_VERSION, "ignore_patterns": []}
    assert repo["stats"]["redactions"] == 2
    assert db.jobs.docs[0]["status"] == "succeeded"


@pytest.mark.asyncio
async def test_browser_hears_success_only_when_the_repository_is_ready(
    db: FakeDatabase, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[str, str, str]] = []

    class Redis:
        async def publish(self, _channel: str, payload: str) -> None:
            event = json.loads(payload)
            seen.append(
                (event["status"], db.repositories.docs[0]["status"], db.jobs.docs[0]["status"])
            )

    monkeypatch.setattr(pipeline_module, "get_redis_client", Redis)
    await imported(tmp_path)
    assert seen[-1] == ("succeeded", "ready", "succeeded")
    assert all(status == "running" for status, _, _ in seen[:-1])


@pytest.mark.asyncio
async def test_cancelled_import_stays_cancelled_and_can_be_retried_from_stored_files(
    db: FakeDatabase, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo_id, job_id = await new_repo()
    archive = make_zip(tmp_path / "v1.zip", FILES)
    real_parse = pipeline_module.parse_redacted

    def cancel_then_parse(*args: Any) -> Any:
        db.jobs.docs[0]["cancel_requested"] = True
        return real_parse(*args)

    monkeypatch.setattr(pipeline_module, "parse_redacted", cancel_then_parse)
    with pytest.raises(AppError):
        await IngestionPipeline(job_id, repo_id).run(archive_file_path=archive)
    assert db.jobs.docs[0]["status"] == "cancelled"
    assert db.repositories.docs[0]["status_message"] == "Import cancelled"

    monkeypatch.setattr(pipeline_module, "parse_redacted", real_parse)
    db.files.docs.append({"_id": "x", "repo_id": repo_id, "path": "left_over.py"})
    retry = await JobRepository().create_job("ingest", repo_id, "u1")
    await IngestionPipeline(str(retry["_id"]), repo_id).run(reuse_snapshot=True)
    assert db.repositories.docs[0]["status"] == "ready"
    assert {f["path"] for f in db.files.docs} == set(FILES)


@pytest.mark.asyncio
async def test_repository_deleted_during_its_import_leaves_nothing_behind(
    db: FakeDatabase, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo_id, job_id = await new_repo()
    archive = make_zip(tmp_path / "v1.zip", FILES)
    real_parse = pipeline_module.parse_redacted

    def delete_then_parse(*args: Any) -> Any:
        db.repositories.docs.clear()
        return real_parse(*args)

    class Redis:
        async def set(self, *_a: Any, **_k: Any) -> bool:
            return True

        async def get(self, _key: str) -> None:
            return None

    monkeypatch.setattr(tasks, "get_redis_client", Redis)
    monkeypatch.setattr(pipeline_module, "parse_redacted", delete_then_parse)
    with pytest.raises(AppError):
        await tasks._async_ingest_runner(job_id, repo_id, archive)
    for name in ("files", "symbols", "chunks", "graph_edges", "repositories"):
        assert db[name].docs == [], name
    assert not (tmp_path / "data" / "snapshots" / repo_id).exists()


@pytest.mark.asyncio
async def test_sync_updates_stats_overview_input_and_folder_summaries(
    db: FakeDatabase, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services.analysis.overview import OverviewService

    repo_id = await imported(tmp_path)
    seen: dict[str, Any] = {}
    real = OverviewService.generate_overview

    async def capture(self: OverviewService, **kwargs: Any) -> Any:
        seen.update(kwargs)
        return await real(self, **kwargs)

    monkeypatch.setattr(OverviewService, "generate_overview", capture)
    second = {k: v for k, v in FILES.items() if k != "app/settings.py"}
    second["app/tool.go"] = "package app\n\nfunc Tool() int {\n\treturn 1\n}\n"
    second["logo.png"] = "not really an image"
    result = await IncrementalSyncService().sync_repository(
        repo_id, archive_path=make_zip(tmp_path / "v2.zip", second)
    )
    assert (result["added_files"], result["changed_files"], result["removed_files"]) == (1, 0, 1)

    repo = await RepositoryRepository().get_by_id(repo_id)
    assert repo
    stats = repo["stats"]
    assert stats["languages"]["go"] == 5 and stats["languages"]["python"] > 0
    assert stats["symbols"] == len(db.symbols.docs) > 0
    assert stats["chunks"] == len(db.chunks.docs)
    assert stats["redactions"] == 0
    assert [f["path"] for f in db.skipped_files.docs] == ["logo.png"]

    # Found from the text of files that did not change.
    assert any("fastapi" in str(t).lower() for t in seen["tech_stack"])
    assert any(e.get("path") == "app/main.py" for e in seen["entry_points"])

    summary = next(c for c in db.chunks.docs if c["_id"] == f"{repo_id}:dir_summary:app")
    assert "app/tool.go" in summary["text"] and "settings.py" not in summary["text"]
    assert "Starts the app." in summary["text"]


@pytest.mark.asyncio
async def test_new_ignore_patterns_and_old_indexes_sync_on_the_same_commit(
    db: FakeDatabase, tmp_path: Path
) -> None:
    repo_id = await imported(tmp_path)
    archive = str(tmp_path / "v1.zip")
    make_zip(tmp_path / "v1.zip", FILES)
    sync = IncrementalSyncService()
    # zipfile stores the time, so the archive hash is pinned to make this the same commit.
    from app.services.indexing import sync as sync_module

    sha = db.repositories.docs[0]["commit_sha"].removeprefix("upload_")
    sync_module_hash = sync_module.file_sha256
    sync_module.file_sha256 = lambda _path: sha  # type: ignore[assignment]
    try:
        assert (await sync.sync_repository(repo_id, archive_path=archive))["status"] == "unchanged"

        db.repositories.docs[0]["settings"]["extra_ignore_patterns"] = ["app/settings.py"]
        result = await sync.sync_repository(repo_id, archive_path=archive)
        assert result["status"] == "synced" and result["removed_files"] == 1
        assert "app/settings.py" not in {c["path"] for c in db.chunks.docs}

        # An index written before an upgrade is built again completely.
        db.repositories.docs[0]["indexed_with"]["version"] = 1
        result = await sync.sync_repository(repo_id, archive_path=archive)
        assert result["changed_files"] == len(FILES) - 1
    finally:
        sync_module.file_sha256 = sync_module_hash


def test_chunk_limit_keeps_summaries_and_says_so() -> None:
    chunks = [{"chunk_type": "code"}] * 3 + [{"chunk_type": "dir_summary"}]
    assert cap_chunks(chunks, 4) == (chunks, None)
    kept, warning = cap_chunks(chunks, 2)
    assert [c["chunk_type"] for c in kept] == ["dir_summary", "code"]
    assert warning and "2 of 4" in warning
    assert cap_chunks(chunks, -5)[0] == []
