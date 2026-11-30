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
