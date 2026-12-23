"""
Celery task definitions for background processing (§8.12).

Tasks take only IDs, load everything else from MongoDB, and run their async service code
through :func:`app.jobs.runtime.run_async_job` (fresh clients per invocation). Each task has
an ``_async_*`` runner that the API awaits directly when ``JOBS_INLINE`` is set.
"""

from __future__ import annotations

import os
import shutil
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import structlog

from app.core.config import get_settings
from app.core.errors import AppError, ConflictError
from app.core.ids import to_object_id
from app.db.mongo import get_collection
from app.db.redis import get_redis_client
from app.db.repositories.jobs import JobRepository
from app.db.repositories.repos import RepositoryRepository
from app.jobs.celery_app import TIME_LIMITS, celery_app
from app.jobs.dispatch import request_auto_sync
from app.jobs.runtime import run_async_job
from app.services.ingestion.pipeline import IngestionPipeline
from app.services.users.github_token import load_user_github_pat

logger = structlog.get_logger(__name__)

REPO_LOCK_SECONDS = 7200


WORKER_CRASHED_MESSAGE = (
    "The worker stopped partway through, usually because it ran out of memory. "
    "Try again; if it keeps failing, lower EMBEDDING_BATCH_SIZE or give Docker more memory."
)


async def _acquire_repo_lock(repo_id: str, holder: str) -> None:
    """Per-repo lock so ingest and sync never run concurrently on one repo (409 REPO_BUSY).

    Finding our own lock means this job was redelivered after its worker was killed before it
    could release it. It is failed (WORKER_CRASHED) rather than re-run, because a job that ran
    out of memory would be killed again and redelivered forever.
    """
    redis = get_redis_client()
    key = f"lock:repo:{repo_id}"
    if not await redis.set(key, holder, nx=True, ex=REPO_LOCK_SECONDS):
        if await redis.get(key) == holder:
            await redis.delete(key)
            raise ConflictError(WORKER_CRASHED_MESSAGE, code="WORKER_CRASHED")
        raise ConflictError(
            "This repository is already being ingested or synced. Try again when it finishes.",
            code="REPO_BUSY",
        )


async def _purge_if_deleted(repo_id: str, repo_doc: dict[str, Any] | None) -> None:
    """Remove what this job wrote after its repository was deleted."""
    if repo_doc and not await RepositoryRepository().get_by_id(repo_id):
        from app.services.indexing.sync import RepoDeletionService

        await RepoDeletionService().delete_repository_data(repo_id, repo_doc)


async def _sync_again_if_asked(repo_id: str) -> None:
    """Start the sync that a push asked for while this job was running."""
    repo = await get_collection("repositories").find_one_and_update(
        {"_id": to_object_id(repo_id), "status": "ready", "sync_again": True},
        {"$unset": {"sync_again": ""}},
    )
    if repo:
        try:
            await request_auto_sync(repo)
        except AppError as exc:
            logger.warning("auto_sync_not_started", repo_id=repo_id, error=exc.message)


async def _release_repo_lock(repo_id: str, holder: str) -> None:
    redis = get_redis_client()
    key = f"lock:repo:{repo_id}"
    if await redis.get(key) == holder:
        await redis.delete(key)


# -----------------------------------------------------------------------------
# Ingestion
# -----------------------------------------------------------------------------


async def _async_ingest_runner(
    job_id: str,
    repo_id: str,
    archive_path: str | None = None,
    requester_id: str | None = None,
    reuse_snapshot: bool = False,
) -> dict[str, Any]:
    try:
        await _acquire_repo_lock(repo_id, job_id)
    except ConflictError as exc:
        await JobRepository().mark_failed(job_id, exc.code, exc.message)
        if exc.code == "WORKER_CRASHED":
            await RepositoryRepository().update_status(
                repo_id, status="failed", status_message=exc.message
            )
        raise
    repo_doc = await RepositoryRepository().get_by_id(repo_id)
    try:
        pipeline = IngestionPipeline(job_id=job_id, repo_id=repo_id)
        github_pat = await load_user_github_pat(requester_id)
        return await pipeline.run(
            archive_file_path=archive_path, github_pat=github_pat, reuse_snapshot=reuse_snapshot
        )
    finally:
        await _release_repo_lock(repo_id, job_id)
        await _purge_if_deleted(repo_id, repo_doc)
        await _sync_again_if_asked(repo_id)


@celery_app.task(queue="ingest", bind=True, name="ingest_repository_task")
def ingest_repository_task(
    self: Any,
    job_id: str,
    repo_id: str,
    archive_path: str | None = None,
    requester_id: str | None = None,
    reuse_snapshot: bool = False,
) -> dict[str, Any]:
    """Celery task entry point for repository ingestion."""
    logger.info("celery_task_started", task_id=self.request.id, job_id=job_id, repo_id=repo_id)
    return run_async_job(
        _async_ingest_runner, job_id, repo_id, archive_path, requester_id, reuse_snapshot
    )


# -----------------------------------------------------------------------------
# Incremental sync (§8.10)
# -----------------------------------------------------------------------------


async def _async_sync_runner(
    job_id: str, repo_id: str, ref: str | None = None, requester_id: str | None = None
) -> dict[str, Any]:
    from app.services.indexing.sync import IncrementalSyncService

    jobs = JobRepository()
    repos = RepositoryRepository()
    try:
        await _acquire_repo_lock(repo_id, job_id)
    except ConflictError as exc:
        await jobs.mark_failed(job_id, exc.code, exc.message)
        if exc.code == "WORKER_CRASHED":
            await repos.update_status(repo_id, status="ready", status_message=exc.message)
        raise

    repo_doc = await repos.get_by_id(repo_id)
    try:
        await jobs.mark_running(job_id)
        await jobs.update_progress(
            job_id, stage="fetching", progress=10, message="Checking for changes"
        )
        github_pat = await load_user_github_pat(requester_id)
        result = await IncrementalSyncService(repo_repo=repos).sync_repository(
            repo_id, new_ref=ref, github_pat=github_pat
        )
        if result.get("status") == "unchanged":
            await repos.update_status(repo_id, status="ready", status_message="Already up to date")
        await jobs.mark_succeeded(
            job_id,
            counters={
                "added_files": result.get("added_files", 0),
                "changed_files": result.get("changed_files", 0),
                "removed_files": result.get("removed_files", 0),
            },
            message=result.get("message", "Sync completed"),
            changes=result.pop("changes", None),
        )
        return result
    except Exception as exc:
        code = exc.code if isinstance(exc, AppError) else "SYNC_FAILED"
        message = exc.message if isinstance(exc, AppError) else "Sync failed unexpectedly."
        logger.error("repo_sync_failed", repo_id=repo_id, job_id=job_id, error=str(exc))
        await jobs.mark_failed(job_id, code, message)
        # Files changed upstream may be missing from search until a sync completes; a new sync
        # redoes them (file hashes are only saved after their vectors).
        await repos.update_status(
            repo_id,
            status="ready",
            status_message=f"Sync failed: {message} Some changed files may be missing from "
            "search until you run Sync again.",
        )
        raise
    finally:
        await _release_repo_lock(repo_id, job_id)
        await _purge_if_deleted(repo_id, repo_doc)
        await _sync_again_if_asked(repo_id)


@celery_app.task(queue="ingest", bind=True, name="sync_repository_task")
def sync_repository_task(
    self: Any,
    job_id: str,
    repo_id: str,
    ref: str | None = None,
    requester_id: str | None = None,
) -> dict[str, Any]:
    """Celery task entry point for incremental repository sync."""
    logger.info("celery_task_started", task_id=self.request.id, job_id=job_id, repo_id=repo_id)
    return run_async_job(_async_sync_runner, job_id, repo_id, ref, requester_id)


# -----------------------------------------------------------------------------
# PR reviews (§10)
# -----------------------------------------------------------------------------


def _review_service() -> Any:
    from app.db.repositories.files import FileRepository
    from app.db.repositories.reviews import ReviewRepository
    from app.db.repositories.symbols import SymbolRepository
    from app.services.review.service import ReviewService

    return ReviewService(
        review_repo=ReviewRepository(),
        repo_repo=RepositoryRepository(),
        file_repo=FileRepository(),
        symbol_repo=SymbolRepository(),
    )


async def _async_review_runner(review_id: str) -> dict[str, Any]:
    doc = await _review_service().execute_review(review_id)
    return {"review_id": review_id, "status": doc.get("status")}


@celery_app.task(queue="review", bind=True, name="review_task")
def review_task(self: Any, review_id: str) -> dict[str, Any]:
    """Celery task entry point for a pull-request or diff review."""
    logger.info("celery_task_started", task_id=self.request.id, review_id=review_id)
    result: dict[str, Any] = run_async_job(_async_review_runner, review_id)
    return result


# -----------------------------------------------------------------------------
# Maintenance (embedded beat schedule, §8.12)
# -----------------------------------------------------------------------------

STALE_MESSAGE = "Stopped responding and was marked failed. Start it again to retry."
NEVER_STARTED_MESSAGE = "Waited a whole day without being started. Start it again to retry."


async def _async_reap_stuck_work() -> dict[str, int]:
    """Fail work that has been *running* longer than its hard limit (its worker died).

    Waiting behind other jobs is not a failure, so queued work gets a whole day. After that its
    message is lost (for example Redis was emptied) and nothing will ever start it.
    """
    now = datetime.now(UTC)
    ingest_cutoff = now - timedelta(seconds=TIME_LIMITS["ingest"][1])
    eval_cutoff = now - timedelta(seconds=TIME_LIMITS["eval"][1])
    review_cutoff = now - timedelta(seconds=TIME_LIMITS["review"][1])

    jobs = await get_collection("jobs").update_many(
        {"status": "running", "started_at": {"$lt": ingest_cutoff}},
        {
            "$set": {
                "status": "failed",
                "error": {"code": "JOB_TIMEOUT", "message": STALE_MESSAGE},
                "message": f"Failed: {STALE_MESSAGE}",
                "finished_at": now,
            }
        },
    )
    # Eval runs store timestamps as ISO strings; updated_at moves on every progress update.
    runs = await get_collection("eval_runs").update_many(
        {"status": "running", "updated_at": {"$lt": eval_cutoff.isoformat()}},
        {"$set": {"status": "failed", "error": STALE_MESSAGE, "current_stage": "Failed"}},
    )
    reviews = await get_collection("reviews").update_many(
        {"status": "running", "updated_at": {"$lt": review_cutoff}},
        {"$set": {"status": "failed", "error": STALE_MESSAGE, "updated_at": now}},
    )
    stuck_repos = await get_collection("repositories").update_many(
        {"status": "processing", "updated_at": {"$lt": ingest_cutoff}},
        {"$set": {"status": "failed", "status_message": STALE_MESSAGE, "updated_at": now}},
    )
    lost_before = now - timedelta(days=1)
    await get_collection("jobs").update_many(
        {"status": "queued", "created_at": {"$lt": lost_before}},
        {
            "$set": {
                "status": "failed",
                "error": {"code": "JOB_LOST", "message": NEVER_STARTED_MESSAGE},
                "message": f"Failed: {NEVER_STARTED_MESSAGE}",
                "finished_at": now,
            }
        },
    )
    await get_collection("reviews").update_many(
        {"status": "pending", "created_at": {"$lt": lost_before}},
        {"$set": {"status": "failed", "error": NEVER_STARTED_MESSAGE, "updated_at": now}},
    )
    await get_collection("repositories").update_many(
        {"status": "queued", "updated_at": {"$lt": lost_before}},
        {"$set": {"status": "failed", "status_message": NEVER_STARTED_MESSAGE, "updated_at": now}},
    )
    # The index of a repository that was being synced still works, so it goes back to ready.
    await get_collection("repositories").update_many(
        {"status": "syncing", "updated_at": {"$lt": ingest_cutoff}},
        {"$set": {"status": "ready", "status_message": STALE_MESSAGE, "updated_at": now}},
    )
    # An API restart in the middle of an answer leaves its message "streaming".
    await get_collection("messages").update_many(
        {"status": "streaming", "created_at": {"$lt": now - timedelta(minutes=30)}},
        {"$set": {"status": "error"}},
    )
    counts = {
        "jobs": jobs.modified_count,
        "eval_runs": runs.modified_count,
        "reviews": reviews.modified_count,
        "repositories": stuck_repos.modified_count,
    }
    if any(counts.values()):
        logger.warning("reaped_stuck_work", **counts)
    return counts


@celery_app.task(queue="ingest", name="reap_stuck_work_task")
def reap_stuck_work_task() -> dict[str, int]:
    result: dict[str, int] = run_async_job(_async_reap_stuck_work)
    return result


async def _async_purge_orphans() -> dict[str, int]:
    """Delete snapshot/index directories of deleted repos and upload temp files over a day old."""
    data_dir = Path(get_settings().DATA_DIR)
    repo_ids = {
        str(r["_id"])
        for r in await get_collection("repositories").find({}, {"_id": 1}).to_list(None)
    }
    removed_dirs = 0
    for sub in ("snapshots", "indexes"):
        root = data_dir / sub
        if not root.is_dir():
            continue
        for child in root.iterdir():
            if child.is_dir() and child.name not in repo_ids:
                shutil.rmtree(child, ignore_errors=True)
                removed_dirs += 1

    removed_files = 0
    tmp_dir = data_dir / "uploads" / "tmp"
    cutoff = time.time() - 86400
    if tmp_dir.is_dir():
        for entry in tmp_dir.iterdir():
            try:
                if entry.is_file() and entry.stat().st_mtime < cutoff:
                    os.remove(entry)
                    removed_files += 1
            except OSError:
                continue
    if removed_dirs or removed_files:
        logger.info("purged_orphans", directories=removed_dirs, temp_files=removed_files)
    return {"directories": removed_dirs, "temp_files": removed_files}


@celery_app.task(queue="ingest", name="purge_orphans_task")
def purge_orphans_task() -> dict[str, int]:
    result: dict[str, int] = run_async_job(_async_purge_orphans)
    return result
