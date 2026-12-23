"""Build the search index again from the files already stored on this server.

Needed after an upgrade that changes what is stored, or after replacing the Chroma server.

    python -m app.scripts.reindex            every repository with an old or missing index
    python -m app.scripts.reindex --all      every repository
    python -m app.scripts.reindex REPO_ID    only these repositories
"""

from __future__ import annotations

import asyncio
import sys

from app.db.mongo import close_mongo, get_collection, init_mongo
from app.db.redis import close_redis, init_redis
from app.db.repositories.jobs import JobRepository
from app.jobs.tasks import _async_ingest_runner
from app.services.ingestion.stages import INDEX_VERSION


async def reindex(args: list[str]) -> int:
    """Returns how many repositories failed."""
    jobs = JobRepository()
    failed = matched = 0
    repos = await get_collection("repositories").find({}).sort("created_at", 1).to_list(None)
    for repo in repos:
        repo_id = str(repo["_id"])
        up_to_date = (repo.get("indexed_with") or {}).get("version") == INDEX_VERSION
        wanted = (
            repo_id in args if args and args != ["--all"] else args == ["--all"] or not up_to_date
        )
        if not wanted:
            continue
        matched += 1
        name = repo.get("display_name", repo_id)
        if repo.get("status") not in ("ready", "failed"):
            print(f"skipped  {name}: it is being imported right now")
            continue
        job = await jobs.create_job("ingest", repo_id, str(repo["owner_id"]))
        try:
            result = await _async_ingest_runner(
                str(job["_id"]), repo_id, requester_id=str(repo["owner_id"]), reuse_snapshot=True
            )
            print(f"done     {name}: {result['files_count']} files")
        except Exception as exc:
            failed += 1
            print(f"FAILED   {name}: {exc}")
    if not matched:
        print("Nothing to do: no repository matches, or all of them are up to date.")
    return failed


async def _main() -> int:
    await init_mongo()
    await init_redis()
    try:
        return await reindex(sys.argv[1:])
    finally:
        await close_redis()
        await close_mongo()


if __name__ == "__main__":
    sys.exit(1 if asyncio.run(_main()) else 0)
