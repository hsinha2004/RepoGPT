"""
Celery application instance and configuration (§8.12).

Broker: Redis DB 0. Serializer: JSON only (no pickle). Prefetch: 1, late acks, so a task
whose worker dies is redelivered instead of lost. Queues: ``ingest`` (ingestion, sync and
maintenance), ``eval`` (evaluation runs) and ``review`` (PR reviews). Run one worker with
``-Q ingest,eval,review -B`` so the embedded beat schedule reaps stuck work and purges
orphaned files. Tasks are not retried automatically: they record a readable failure that
the user can act on (Retry, Sync again, re-run).
"""

from celery import Celery  # type: ignore[import-untyped]
from celery.schedules import crontab  # type: ignore[import-untyped]

from app.core.config import get_settings

settings = get_settings()

# (soft, hard) limits in seconds per queue (§8.12).
TIME_LIMITS: dict[str, tuple[int, int]] = {
    "ingest": (60 * 60, 70 * 60),
    "eval": (120 * 60, 130 * 60),
    "review": (20 * 60, 25 * 60),
}

celery_app = Celery(
    "repogpt",
    broker=settings.get_redis_url(db=0),
    backend=None,  # State is stored in MongoDB (jobs, eval_runs, reviews)
)


def _limits(queue: str) -> dict[str, int]:
    soft, hard = TIME_LIMITS[queue]
    return {"soft_time_limit": soft, "time_limit": hard}


celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_ignore_result=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    # Longer than the longest hard limit, so acked-late tasks are not redelivered mid-run.
    broker_transport_options={"visibility_timeout": 9000},
    task_default_queue="ingest",
    task_queues={
        "ingest": {"exchange": "ingest", "routing_key": "ingest"},
        "eval": {"exchange": "eval", "routing_key": "eval"},
        "review": {"exchange": "review", "routing_key": "review"},
    },
    task_annotations={
        "ingest_repository_task": _limits("ingest"),
        "sync_repository_task": _limits("ingest"),
        "eval_run_task": _limits("eval"),
        "review_task": _limits("review"),
    },
    beat_schedule={
        "reap-stuck-work": {"task": "reap_stuck_work_task", "schedule": 600.0},
        "purge-orphans": {"task": "purge_orphans_task", "schedule": crontab(hour=3, minute=30)},
    },
    timezone="UTC",
)

# Auto-discover tasks in app.jobs
celery_app.autodiscover_tasks(["app.jobs"])
