"""Background job dispatch (§8.12): inline mode, Celery hand-off and a dead broker."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from app.core.config import get_settings
from app.core.errors import ServiceUnavailableError
from app.jobs import dispatch
from app.jobs.celery_app import TIME_LIMITS, celery_app


class _Task:
    name = "fake_task"

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[dict[str, Any]] = []

    def apply_async(self, kwargs: dict[str, Any]) -> Any:
        if self.fail:
            raise ConnectionError("broker down")
        self.calls.append(kwargs)
        return SimpleNamespace(id="celery-123")


@pytest.fixture
def celery_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "JOBS_INLINE", False)


@pytest.mark.asyncio
async def test_inline_mode_awaits_the_work_without_a_broker() -> None:
    ran: list[bool] = []

    async def work() -> None:
        ran.append(True)

    task = _Task(fail=True)
    assert await dispatch.enqueue(task, inline=work, run_id="r1") is None
    assert ran == [True]
    assert task.calls == []


@pytest.mark.asyncio
async def test_celery_mode_sends_only_ids(celery_mode: None) -> None:
    async def work() -> None:
        raise AssertionError("must not run inline")

    task = _Task()
    assert await dispatch.enqueue(task, inline=work, review_id="abc") == "celery-123"
    assert task.calls == [{"review_id": "abc"}]


@pytest.mark.asyncio
async def test_dead_broker_marks_the_record_failed_and_returns_503(celery_mode: None) -> None:
    failures: list[str] = []

    async def work() -> None:
        raise AssertionError("must not run inline")

    async def on_failure(message: str) -> None:
        failures.append(message)

    with pytest.raises(ServiceUnavailableError) as excinfo:
        await dispatch.enqueue(_Task(fail=True), inline=work, on_dispatch_failure=on_failure)
    assert excinfo.value.status_code == 503
    assert failures == [dispatch.WORKERS_UNAVAILABLE]


def test_celery_routes_every_queue_with_time_limits_and_beat() -> None:
    # Evaluation runs are served by their own worker (docker-compose.yml: worker-eval).
    conf = celery_app.conf
    assert set(conf.task_queues) == {"ingest", "eval", "review"}
    assert conf.task_serializer == "json" and conf.accept_content == ["json"]
    assert conf.task_acks_late and conf.worker_prefetch_multiplier == 1
    for task_name, queue in {
        "ingest_repository_task": "ingest",
        "sync_repository_task": "ingest",
        "eval_run_task": "eval",
        "review_task": "review",
    }.items():
        assert conf.task_annotations[task_name]["time_limit"] == TIME_LIMITS[queue][1]
    # The visibility timeout must outlast the longest task or it would be redelivered mid-run.
    assert conf.broker_transport_options["visibility_timeout"] > max(
        hard for _, hard in TIME_LIMITS.values()
    )
    assert {"reap-stuck-work", "purge-orphans"} <= set(conf.beat_schedule)


class _Collection:
    def __init__(self) -> None:
        self.calls: list[tuple[dict[str, Any], dict[str, Any]]] = []

    async def update_many(self, query: dict[str, Any], update: dict[str, Any]) -> Any:
        self.calls.append((query, update))
        return SimpleNamespace(modified_count=1)


@pytest.mark.asyncio
async def test_reaper_fails_work_older_than_its_hard_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.jobs import tasks

    cols: dict[str, _Collection] = {}
    monkeypatch.setattr(tasks, "get_collection", lambda name: cols.setdefault(name, _Collection()))

    counts = await tasks._async_reap_stuck_work()

    assert counts == {"jobs": 1, "eval_runs": 1, "reviews": 1, "repositories": 1}
    job_query, job_update = cols["jobs"].calls[0]
    # Only work that is running is reaped; queued work may simply be waiting its turn.
    assert job_query["status"] == "running"
    cutoff = job_query["started_at"]["$lt"]
    expected = datetime.now(UTC) - timedelta(seconds=TIME_LIMITS["ingest"][1])
    assert abs((cutoff - expected).total_seconds()) < 5
    assert job_update["$set"]["status"] == "failed"
    assert job_update["$set"]["error"]["code"] == "JOB_TIMEOUT"
    review_query, _ = cols["reviews"].calls[0]
    assert review_query["status"] == "running"
    assert "$lt" in review_query["updated_at"]


class _Redis:
    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    async def set(self, key: str, value: str, nx: bool = False, ex: int = 0) -> bool:
        if nx and key in self.data:
            return False
        self.data[key] = value
        return True

    async def get(self, key: str) -> str | None:
        return self.data.get(key)

    async def delete(self, key: str) -> None:
        self.data.pop(key, None)


@pytest.mark.asyncio
async def test_redelivered_job_after_a_crash_fails_honestly_and_frees_the_repo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A killed worker leaves its lock behind; the redelivery used to say "already busy"."""
    from app.core.errors import ConflictError
    from app.jobs import tasks

    redis = _Redis()
    updates: list[tuple[str, str]] = []
    failures: list[str] = []

    class Jobs:
        async def mark_failed(self, job_id: str, code: str, message: str) -> None:
            failures.append(code)

    class Repos:
        async def update_status(self, repo_id: str, status: str, status_message: str) -> None:
            updates.append((status, status_message))

    monkeypatch.setattr(tasks, "get_redis_client", lambda: redis)
    monkeypatch.setattr(tasks, "JobRepository", Jobs)
    monkeypatch.setattr(tasks, "RepositoryRepository", Repos)

    redis.data["lock:repo:r1"] = "job-1"  # left behind by the killed first attempt
    with pytest.raises(ConflictError) as crashed:
        await tasks._async_ingest_runner("job-1", "r1")
    assert crashed.value.code == "WORKER_CRASHED"
    assert failures == ["WORKER_CRASHED"]
    assert updates[0][0] == "failed" and "out of memory" in updates[0][1]
    assert "lock:repo:r1" not in redis.data  # a retry is possible straight away

    redis.data["lock:repo:r1"] = "another-job"
    with pytest.raises(ConflictError) as busy:
        await tasks._async_ingest_runner("job-2", "r1")
    assert busy.value.code == "REPO_BUSY"
    assert len(updates) == 1  # another job is working: the repo status is left alone
    assert redis.data["lock:repo:r1"] == "another-job"
