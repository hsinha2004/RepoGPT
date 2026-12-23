"""Create the administrator (from .env) and import the TaskFlow sample repository for them.

    make seed

Prints the id of the sample repository, which ``make eval REPO_ID=...`` needs.
"""

from __future__ import annotations

import asyncio
import shutil
import sys
import tempfile
from pathlib import Path

from app.core.config import get_settings
from app.db.mongo import close_mongo, ensure_indexes, get_collection, init_mongo
from app.db.redis import close_redis, init_redis
from app.db.repositories.jobs import JobRepository
from app.db.repositories.members import RepoMemberRepository
from app.db.repositories.repos import RepositoryRepository
from app.jobs.tasks import _async_ingest_runner
from app.main import seed_initial_admin

NAME = "TaskFlow (sample)"


def sample_folder() -> Path | None:
    """``eval/`` is mounted at /app/eval in the container and sits next to ``backend/`` outside."""
    roots = [Path(__file__).resolve().parents[i] for i in (2, 3)]
    folders = [root / "eval" / "fixtures" / "sample-repo" for root in roots]
    return next((f for f in folders if f.is_dir()), None)


async def seed() -> int:
    await ensure_indexes()
    await seed_initial_admin()
    admin = await get_collection("users").find_one({"role": "admin"}, sort=[("created_at", 1)])
    if not admin:
        print(
            "No administrator exists: set ADMIN_EMAIL and ADMIN_PASSWORD in .env", file=sys.stderr
        )
        return 1
    print(f"Administrator: {admin['email']} (password: ADMIN_PASSWORD in .env, unless changed)")

    owner = str(admin["_id"])
    repos = get_collection("repositories")
    existing = await repos.find_one({"owner_id": owner, "display_name": NAME, "status": "ready"})
    if existing:
        print(f"Sample repository is already imported: {existing['_id']}")
        return 0
    folder = sample_folder()
    if not folder:
        print("The sample repository (eval/fixtures/sample-repo) was not found.", file=sys.stderr)
        return 1

    source = {"type": "upload", "name": "taskflow", "ref": "main", "upload_filename": "sample.zip"}
    repo = await RepositoryRepository().create_repository(
        owner_id=owner, source=source, display_name=NAME, description="Sample for the benchmark"
    )
    repo_id = str(repo["_id"])
    await RepoMemberRepository().add_member(repo_id, owner, role="owner", added_by=owner)
    job = await JobRepository().create_job("ingest", repo_id, owner)
    uploads = Path(get_settings().DATA_DIR) / "uploads" / "tmp"
    uploads.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=uploads) as tmp:
        archive = shutil.make_archive(str(Path(tmp) / "sample"), "zip", folder)
        result = await _async_ingest_runner(str(job["_id"]), repo_id, archive, owner)
    print(f"Imported {NAME}: {result['files_count']} files. Repository id: {repo_id}")
    return 0


async def _main() -> int:
    await init_mongo()
    await init_redis()
    try:
        return await seed()
    finally:
        await close_redis()
        await close_mongo()


if __name__ == "__main__":
    sys.exit(asyncio.run(_main()))
