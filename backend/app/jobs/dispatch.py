"""Hand background work to the Celery workers (§8.12).

Every long-running operation (ingestion, sync, evaluation runs, PR reviews) goes through
:func:`enqueue`. Celery tasks take only IDs; their state lives in MongoDB so the UI can poll
or stream it. With ``JOBS_INLINE=true`` (tests, single-process development) the same async
runner is awaited in the API process instead, so behaviour is identical without a broker.

If the broker cannot be reached the caller gets a 503 and the record is marked failed,
rather than a job that says "queued" forever.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import structlog

from app.core.config import get_settings
from app.core.errors import ServiceUnavailableError

logger = structlog.get_logger(__name__)

WORKERS_UNAVAILABLE = "Background workers are unavailable right now. Please try again shortly."


async def enqueue(
    task: Any,
    *,
    inline: Callable[[], Awaitable[Any]],
    on_dispatch_failure: Callable[[str], Awaitable[Any]] | None = None,
    **kwargs: Any,
) -> str | None:
    """Queue ``task`` with ``kwargs`` and return its Celery ID (None when run inline).

    Args:
        task: The Celery task object (``app.jobs.tasks``).
        inline: Coroutine factory that performs the same work in-process.
        on_dispatch_failure: Called with a user-facing message when the broker is down, to
            mark the job/run/review as failed before the 503 is raised.
        **kwargs: ID arguments for the task.
    """
    if get_settings().JOBS_INLINE:
        await inline()
        return None
    try:
        result = task.apply_async(kwargs=kwargs)
    except Exception as exc:
        logger.error("job_dispatch_failed", task=getattr(task, "name", str(task)), error=str(exc))
        if on_dispatch_failure is not None:
            await on_dispatch_failure(WORKERS_UNAVAILABLE)
        raise ServiceUnavailableError(WORKERS_UNAVAILABLE, code="WORKERS_UNAVAILABLE") from exc
    return str(result.id)


async def start_sync(job_id: str, repo_id: str, ref: str | None, user_id: str) -> None:
    """Queue a prepared sync job; a dead broker fails the job, the repository stays usable."""
    from app.db.repositories.jobs import JobRepository
    from app.db.repositories.repos import RepositoryRepository
    from app.jobs.tasks import _async_sync_runner, sync_repository_task

    await RepositoryRepository().update_status(
        repo_id, status="syncing", status_message="Sync queued"
    )

    async def run_inline() -> None:
        try:
            await _async_sync_runner(job_id, repo_id, ref, user_id)
        except Exception as exc:
            logger.warning("inline_sync_failed", repo_id=repo_id, error=str(exc))

    async def mark_failed(message: str) -> None:
        await JobRepository().mark_failed(job_id, "WORKERS_UNAVAILABLE", message)
        await RepositoryRepository().update_status(repo_id, status="ready", status_message=message)

    await enqueue(
        sync_repository_task,
        inline=run_inline,
        on_dispatch_failure=mark_failed,
        job_id=job_id,
        repo_id=repo_id,
        ref=ref,
        requester_id=user_id,
    )


async def request_auto_sync(repo: dict[str, Any]) -> None:
    """Sync a repository after a push, on behalf of its owner.

    A repository that is busy is marked instead: the push may have arrived after the running job
    downloaded the code, so the job starts another sync when it is done.
    """
    from app.core.quotas import check_and_consume_quota
    from app.db.mongo import get_collection
    from app.db.repositories.jobs import JobRepository

    if repo.get("status") != "ready":
        await get_collection("repositories").update_one(
            {"_id": repo["_id"]}, {"$set": {"sync_again": True}}
        )
        return
    repo_id, owner_id = str(repo["_id"]), str(repo["owner_id"])
    await check_and_consume_quota(owner_id, "syncs")
    job = await JobRepository().create_job(job_type="sync", repo_id=repo_id, user_id=owner_id)
    await start_sync(str(job["_id"]), repo_id, None, owner_id)
