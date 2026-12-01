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
from app.db.mongo import get_collection
from app.db.redis import get_redis_client
from app.db.repositories.eval_runs import EvalRunRepository
from app.db.repositories.jobs import JobRepository
from app.db.repositories.repos import RepositoryRepository
from app.jobs.celery_app import TIME_LIMITS, celery_app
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
    try:
        pipeline = IngestionPipeline(job_id=job_id, repo_id=repo_id)
        github_pat = await load_user_github_pat(requester_id)
        return await pipeline.run(archive_file_path=archive_path, github_pat=github_pat)
    finally:
        await _release_repo_lock(repo_id, job_id)


@celery_app.task(queue="ingest", bind=True, name="ingest_repository_task")
def ingest_repository_task(
    self: Any,
    job_id: str,
    repo_id: str,
    archive_path: str | None = None,
    requester_id: str | None = None,
) -> dict[str, Any]:
    """Celery task entry point for repository ingestion."""
    logger.info("celery_task_started", task_id=self.request.id, job_id=job_id, repo_id=repo_id)
    return run_async_job(_async_ingest_runner, job_id, repo_id, archive_path, requester_id)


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
# Evaluation runs (§14.3)
# -----------------------------------------------------------------------------


async def _async_eval_runner(run_id: str, runner: Any | None = None) -> dict[str, Any]:
    from app.services.eval.runner import EvaluationRunner

    runner = runner or EvaluationRunner(settings=get_settings())
    eval_repo: EvalRunRepository = runner.eval_repo
    run = await eval_repo.get_run(run_id)
    if not run:
        logger.warning("eval_run_missing", run_id=run_id)
        return {}
    if run.get("status") in {"completed", "failed"}:
        return run
    try:
        result: dict[str, Any] = await runner.run_evaluation(
            run_id=run_id,
            repo_id=str(run["repo_id"]),
            benchmark_id=str(run["benchmark_id"]),
            strategies=list(run.get("strategies") or []),
            k_values=run.get("k_values"),
            generate_answers=bool(run.get("generate_answers", True)),
            llm_judge=bool(run.get("llm_judge", False)),
        )
        return result
    except Exception as exc:
        logger.error("eval_run_failed", run_id=run_id, error=str(exc))
        current = await eval_repo.get_run(run_id)
        if current and current.get("status") != "failed":
            await eval_repo.fail_run(run_id, str(exc) or "Evaluation failed unexpectedly.")
        raise


@celery_app.task(queue="eval", bind=True, name="eval_run_task")
def eval_run_task(self: Any, run_id: str) -> dict[str, Any]:
    """Celery task entry point for an evaluation run."""
    logger.info("celery_task_started", task_id=self.request.id, run_id=run_id)
    return run_async_job(_async_eval_runner, run_id)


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


async def _async_reap_stuck_work() -> dict[str, int]:
    """Fail work that has been *running* longer than its hard limit (its worker died).

    Queued work is never reaped: waiting behind other jobs is not a failure.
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
