"""
Answers worked out from a repository's index: impact of a change, last changes, package check.
"""

from typing import Any

import structlog
from fastapi import APIRouter, Depends, Query

from app.api.v1.repos import GRAPH_LIST_LIMIT, snapshot_folder
from app.core.deps import require_repo_access
from app.core.errors import NotFoundError
from app.core.rate_limit import check_sliding_window_limit
from app.db.redis import get_redis
from app.db.repositories.files import FileRepository
from app.db.repositories.graph import GraphRepository
from app.db.repositories.jobs import JobRepository
from app.schemas.graph import ImpactFile, ImpactResponse, RepoChangesResponse
from app.schemas.security import PackageCheckResponse
from app.services.graph.analyzer import impact_of
from app.services.security.packages import check_packages

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/repos/{repo_id}", tags=["repos"])

MAX_IMPACT_FILES = 300
PACKAGE_CHECK_CACHE_SECONDS = 7 * 24 * 3600


@router.get("/impact", response_model=ImpactResponse, summary="What breaks if this file changes")
async def get_impact(
    path: str = Query(min_length=1, max_length=1000),
    repo: dict[str, Any] = Depends(require_repo_access("viewer")),
) -> ImpactResponse:
    """Files that use this one, directly or through others, and the tests among them."""
    repo_id = str(repo["_id"])
    kinds = {f["path"]: f.get("kind") for f in await FileRepository().list_paths(repo_id)}
    if path not in kinds:
        raise NotFoundError(f"File {path} not found in repository.")
    edges = await GraphRepository().list_for_repo(repo_id, limit=GRAPH_LIST_LIMIT)
    found = impact_of(edges, path)
    return ImpactResponse(
        path=path,
        total=len(found),
        files=[
            ImpactFile(**f, is_test=kinds.get(f["path"]) == "test")
            for f in found[:MAX_IMPACT_FILES]
        ],
    )


@router.get(
    "/changes", response_model=RepoChangesResponse | None, summary="What the last sync changed"
)
async def get_changes(
    repo: dict[str, Any] = Depends(require_repo_access("viewer")),
) -> RepoChangesResponse | None:
    """``null`` until a sync has found something new."""
    job = await JobRepository().latest_with_changes(str(repo["_id"]))
    if not job:
        return None
    changes, source = job["changes"], repo.get("source") or {}
    url = None
    if source.get("type") == "github" and changes.get("from_commit"):
        commits = f"{changes['from_commit']}...{changes['to_commit']}"
        url = f"https://github.com/{source['owner']}/{source['name']}/compare/{commits}"
    return RepoChangesResponse(**changes, synced_at=job.get("finished_at"), compare_url=url)


async def _cached_package_check(key: str) -> PackageCheckResponse | None:
    try:
        cached = await get_redis().get(key)
    except Exception:
        return None
    return PackageCheckResponse.model_validate_json(cached) if cached else None


@router.get(
    "/package-check",
    response_model=PackageCheckResponse | None,
    summary="Result of the last package check",
)
async def get_package_check(
    repo: dict[str, Any] = Depends(require_repo_access("viewer")),
) -> PackageCheckResponse | None:
    """The stored result for the current commit, or ``null``. Sends nothing to anyone."""
    return await _cached_package_check(f"package-check:{repo['_id']}:{repo.get('commit_sha')}")


@router.post(
    "/package-check",
    response_model=PackageCheckResponse,
    summary="Look up known security holes in the used packages",
)
async def run_package_check(
    repo: dict[str, Any] = Depends(require_repo_access("viewer")),
) -> PackageCheckResponse:
    """Sends the names and versions of the packages (nothing else) to osv.dev."""
    await check_sliding_window_limit(f"rl:package-check:{repo['_id']}", limit=5)
    folder = snapshot_folder(repo)
    result = await check_packages(folder, repo["commit_sha"])
    try:
        await get_redis().set(
            f"package-check:{repo['_id']}:{repo['commit_sha']}",
            result.model_dump_json(),
            ex=PACKAGE_CHECK_CACHE_SECONDS,
        )
    except Exception:
        logger.warning("package_check_cache_write_failed")
    return result
