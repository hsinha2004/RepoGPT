"""
Admin API endpoints for system administration, user management, and compliance (§11.15, §12).
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.deps import require_role
from app.core.errors import ConflictError, NotFoundError, ValidationFailedError
from app.core.security import hash_password, validate_password_strength
from app.db.mongo import ping_mongo
from app.db.redis import ping_redis
from app.db.repositories.audit import AuditLogRepository
from app.db.repositories.chunks import ChunkRepository
from app.db.repositories.files import FileRepository
from app.db.repositories.jobs import JobRepository
from app.db.repositories.repos import RepositoryRepository
from app.db.repositories.sessions import SessionRepository
from app.db.repositories.users import UserRepository
from app.jobs.dispatch import enqueue

router = APIRouter(prefix="/admin", tags=["admin"])


class AdminUserUpdate(BaseModel):
    role: str | None = Field(default=None, pattern="^(user|admin)$")
    is_active: bool | None = None


class AdminResetPassword(BaseModel):
    new_password: str = Field(min_length=10, max_length=128)


def get_user_repo() -> UserRepository:
    return UserRepository()


def get_job_repo() -> JobRepository:
    return JobRepository()


def get_audit_repo() -> AuditLogRepository:
    return AuditLogRepository()


def get_repo_repo() -> RepositoryRepository:
    return RepositoryRepository()


def get_file_repo() -> FileRepository:
    return FileRepository()


def get_chunk_repo() -> ChunkRepository:
    return ChunkRepository()


def plain(value: Any) -> Any:
    """Mongo documents as JSON-safe values: ObjectIds become strings, at any depth."""
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [plain(v) for v in value]
    return value


# -----------------------------------------------------------------------------
# 1. User Management
# -----------------------------------------------------------------------------


@router.get("/users")
async def list_users(
    limit: int = Query(50, ge=1, le=200),
    skip: int = Query(0, ge=0),
    role: str | None = Query(None),
    search: str | None = Query(None),
    _admin: dict[str, Any] = Depends(require_role("admin")),
    user_repo: UserRepository = Depends(get_user_repo),
) -> list[dict[str, Any]]:
    """Lists users with filtering for administrators (§12)."""
    users = await user_repo.list_users(limit=limit, skip=skip, role=role, search=search)
    results = []
    for u in users:
        u_dict = dict(u)
        u_dict["id"] = str(u_dict["_id"])
        if "password_hash" in u_dict:
            del u_dict["password_hash"]
        if "github_pat_encrypted" in u_dict:
            del u_dict["github_pat_encrypted"]
        results.append(plain(u_dict))
    return results


@router.patch("/users/{user_id}")
async def update_user(
    user_id: str,
    payload: AdminUserUpdate,
    admin: dict[str, Any] = Depends(require_role("admin")),
    user_repo: UserRepository = Depends(get_user_repo),
    audit_repo: AuditLogRepository = Depends(get_audit_repo),
) -> dict[str, Any]:
    """Updates a user's role or account active status (§12)."""
    updated = await user_repo.update_user_admin(
        user_id,
        role=payload.role,
        is_active=payload.is_active,
    )
    if not updated:
        raise NotFoundError("User not found")

    await audit_repo.record_event(
        actor_id=str(admin["_id"]),
        action="admin.user_updated",
        target_type="user",
        target_id=user_id,
        metadata={"role": payload.role, "is_active": payload.is_active},
    )

    out = dict(updated)
    out["id"] = str(out["_id"])
    out.pop("password_hash", None)
    out.pop("github_pat_encrypted", None)
    return plain(out)


@router.post("/users/{user_id}/reset-password", status_code=status.HTTP_204_NO_CONTENT)
async def reset_user_password(
    user_id: str,
    payload: AdminResetPassword,
    admin: dict[str, Any] = Depends(require_role("admin")),
    user_repo: UserRepository = Depends(get_user_repo),
    audit_repo: AuditLogRepository = Depends(get_audit_repo),
) -> None:
    """Administrator resets a user's password (§12) and signs the user out everywhere."""
    target = await user_repo.get_by_id(user_id)
    if not target:
        raise NotFoundError("User not found")
    validate_password_strength(payload.new_password, str(target.get("email", "")))
    new_hash = hash_password(payload.new_password)
    success = await user_repo.admin_reset_password(user_id, new_hash)
    if not success:
        raise NotFoundError("User not found")
    await SessionRepository().revoke_all_for_user(user_id)

    await audit_repo.record_event(
        actor_id=str(admin["_id"]),
        action="admin.password_reset",
        target_type="user",
        target_id=user_id,
    )


# -----------------------------------------------------------------------------
# 2. Ingestion Jobs
# -----------------------------------------------------------------------------


@router.get("/jobs")
async def list_jobs(
    limit: int = Query(50, ge=1, le=200),
    skip: int = Query(0, ge=0),
    job_status: str | None = Query(None, alias="status"),
    _admin: dict[str, Any] = Depends(require_role("admin")),
    job_repo: JobRepository = Depends(get_job_repo),
) -> list[dict[str, Any]]:
    """Lists all background ingestion and synchronization jobs (§12)."""
    jobs = await job_repo.list_all_jobs(limit=limit, skip=skip, status=job_status)
    results = []
    for j in jobs:
        j_dict = dict(j)
        j_dict["id"] = str(j_dict["_id"])
        results.append(plain(j_dict))
    return results


@router.post("/jobs/{job_id}/retry")
async def retry_job(
    job_id: str,
    admin: dict[str, Any] = Depends(require_role("admin")),
    job_repo: JobRepository = Depends(get_job_repo),
    audit_repo: AuditLogRepository = Depends(get_audit_repo),
) -> dict[str, Any]:
    """Re-queue a failed or cancelled ingestion or sync job (§12)."""
    job = await job_repo.get_by_id(job_id)
    if not job:
        raise NotFoundError("Job not found")
    if job.get("status") not in {"failed", "cancelled"}:
        raise ConflictError(
            "Only failed or cancelled jobs can be retried.", code="JOB_NOT_RETRYABLE"
        )

    repo_repo = RepositoryRepository()
    repo_id = str(job["repo_id"])
    repo = await repo_repo.get_by_id(repo_id)
    if not repo:
        raise NotFoundError("The job's repository no longer exists.")
    job_type = job.get("type", "ingest")
    if job_type == "ingest" and (repo.get("source") or {}).get("type") != "github":
        # The uploaded archive is deleted after extraction, so there is nothing to re-run.
        raise ValidationFailedError(
            "Uploaded repositories cannot be retried. Ask the owner to upload the ZIP again.",
            code="JOB_NOT_RETRYABLE",
        )

    retried = await job_repo.retry_job(job_id)
    if not retried:
        raise NotFoundError("Job not found")
    requester = str(job.get("user_id") or repo.get("owner_id"))
    if job_type == "sync":
        from app.jobs.tasks import _async_sync_runner, sync_repository_task

        await repo_repo.update_status(repo_id, status="syncing", status_message="Sync re-queued")

        async def run_sync_inline() -> None:
            try:
                await _async_sync_runner(job_id, repo_id, None, requester)
            except Exception:
                pass

        async def fail_sync(message: str) -> None:
            await job_repo.mark_failed(job_id, "WORKERS_UNAVAILABLE", message)
            await repo_repo.update_status(repo_id, status="ready", status_message=message)

        await enqueue(
            sync_repository_task,
            inline=run_sync_inline,
            on_dispatch_failure=fail_sync,
            job_id=job_id,
            repo_id=repo_id,
            ref=None,
            requester_id=requester,
        )
    else:
        from app.api.v1.repos import start_ingestion

        await repo_repo.update_status(
            repo_id, status="queued", status_message="Ingestion re-queued"
        )
        await start_ingestion(job_repo, repo_repo, job_id, repo_id, None, requester)
    retried = await job_repo.get_by_id(job_id) or retried

    await audit_repo.record_event(
        actor_id=str(admin["_id"]),
        action="admin.job_retried",
        target_type="job",
        target_id=job_id,
    )

    out = dict(retried)
    out["id"] = str(out["_id"])
    return out


# -----------------------------------------------------------------------------
# 3. System Stats
# -----------------------------------------------------------------------------


@router.get("/stats")
async def get_system_stats(
    _admin: dict[str, Any] = Depends(require_role("admin")),
    user_repo: UserRepository = Depends(get_user_repo),
    repo_repo: RepositoryRepository = Depends(get_repo_repo),
    job_repo: JobRepository = Depends(get_job_repo),
) -> dict[str, Any]:
    """Aggregates high-level system telemetry and resource stats (§12)."""
    try:
        users_count = await user_repo._col().count_documents({})
    except Exception:
        users_count = 0

    try:
        repos_count = await repo_repo._col.count_documents({})
    except Exception:
        repos_count = 0

    try:
        jobs_count = await job_repo._col.count_documents({})
    except Exception:
        jobs_count = 0

    settings = get_settings()
    mongo_ok = await ping_mongo()
    redis_ok = await ping_redis()
    llm_ready = (
        settings.LLM_PROVIDER == "fake"
        or bool(settings.LLM_API_KEY)
        or (settings.LLM_PROVIDER == "ollama")
    )
    return {
        "total_users": users_count,
        "total_repositories": repos_count,
        "total_jobs": jobs_count,
        "system_status": "healthy" if (mongo_ok and redis_ok) else "degraded",
        "mongodb": "ok" if mongo_ok else "down",
        "redis": "ok" if redis_ok else "down",
        "llm_provider": settings.LLM_PROVIDER
        + ("" if llm_ready else " (no API key: offline mode)"),
        "vector_store": settings.VECTOR_STORE,
    }


# -----------------------------------------------------------------------------
# 4. Audit Logs
# -----------------------------------------------------------------------------


@router.get("/audit-logs")
async def list_audit_logs(
    limit: int = Query(100, ge=1, le=500),
    skip: int = Query(0, ge=0),
    action: str | None = Query(None),
    actor_id: str | None = Query(None),
    _admin: dict[str, Any] = Depends(require_role("admin")),
    audit_repo: AuditLogRepository = Depends(get_audit_repo),
) -> list[dict[str, Any]]:
    """Retrieves security and compliance audit logs (§11.15, §12)."""
    events = await audit_repo.list_events(
        limit=limit,
        skip=skip,
        action=action,
        actor_id=actor_id,
    )
    return plain(events)
