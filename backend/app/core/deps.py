"""
FastAPI dependency injection utilities for authentication, authorization, and repo scoping.
"""

from collections.abc import Callable
from typing import Any

from bson import ObjectId
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.errors import ForbiddenError, NotFoundError, UnauthorizedError
from app.core.security import decode_access_token, hash_token
from app.db.mongo import get_database

security_bearer = HTTPBearer(auto_error=False)

ROLE_HIERARCHY = {
    "viewer": 1,
    "editor": 2,
    "owner": 3,
    "admin": 4,
}


API_TOKEN_PREFIX = "rgpt_"

# All that an account can use while an administrator's temporary password is still set.
PASSWORD_CHANGE_PATHS = {
    "/api/v1/auth/me",
    "/api/v1/auth/logout",
    "/api/v1/auth/logout-all",
    "/api/v1/users/me",
    "/api/v1/users/me/password",
}


async def _user_of_api_token(request: Request, token: str) -> dict[str, Any] | None:
    """API tokens (for the MCP server) can only read and search, and are never administrators."""
    if request.method != "GET" and not request.url.path.endswith("/search"):
        raise ForbiddenError("API tokens can only read and search.", code="API_TOKEN_READ_ONLY")
    user = await get_database().users.find_one({"api_token.hash": hash_token(token)})
    return {**user, "role": "user"} if user else None


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(security_bearer),
) -> dict[str, Any]:
    """Validate the Bearer token (access token or API token) and load the active user."""
    if not credentials or not credentials.credentials:
        raise UnauthorizedError("Missing or invalid authorization header")

    token = credentials.credentials.strip()
    if not token or token in ("null", "undefined"):
        raise UnauthorizedError("Missing or invalid authorization header")

    if token.startswith(API_TOKEN_PREFIX):
        user = await _user_of_api_token(request, token)
    else:
        user_id = decode_access_token(token)["sub"]
        db = get_database()
        try:
            user = await db.users.find_one({"_id": ObjectId(user_id)})
        except Exception:
            user = await db.users.find_one({"_id": user_id})

    if not user:
        raise UnauthorizedError("User account not found")

    if not user.get("is_active", True):
        raise UnauthorizedError("User account is inactive or disabled")

    if user.get("must_change_password") and request.url.path not in PASSWORD_CHANGE_PATHS:
        raise ForbiddenError("Choose a new password first.", code="PASSWORD_CHANGE_REQUIRED")

    return dict(user)


def require_role(required_role: str) -> Callable[..., Any]:
    """Ensure user has at least the specified global role (user or admin)."""

    async def role_dependency(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        user_role = user.get("role", "user")
        if required_role == "admin" and user_role != "admin":
            raise ForbiddenError("Administrator access required")
        return user

    return role_dependency


async def get_accessible_repo(
    repo_id: str,
    user: dict[str, Any],
    min_role: str = "viewer",
) -> dict[str, Any]:
    """
    Load a repository the user may access with at least `min_role`.

    Admins always have access. Missing repositories, non-members and members
    with too low a role all get the same 404 so existence is never revealed (§7.5).
    """
    db = get_database()
    user_id = str(user["_id"])

    try:
        repo = await db.repositories.find_one({"_id": ObjectId(repo_id)})
    except Exception:
        repo = await db.repositories.find_one({"_id": repo_id})

    if not repo:
        raise NotFoundError("Repository not found", code="REPO_NOT_FOUND")

    if user.get("role", "user") == "admin":
        return dict(repo)

    if str(repo.get("owner_id")) == user_id:
        effective_role = "owner"
    else:
        member = await db.repo_members.find_one({"repo_id": str(repo["_id"]), "user_id": user_id})
        if not member:
            raise NotFoundError("Repository not found", code="REPO_NOT_FOUND")
        effective_role = str(member.get("role", "viewer"))

    if ROLE_HIERARCHY.get(effective_role, 1) < ROLE_HIERARCHY.get(min_role, 1):
        raise NotFoundError("Repository not found", code="REPO_NOT_FOUND")

    return dict(repo)


def require_repo_access(min_role: str = "viewer") -> Callable[..., Any]:
    """FastAPI dependency wrapper around `get_accessible_repo` for `{repo_id}` routes."""

    async def repo_access_dependency(
        repo_id: str,
        user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        return await get_accessible_repo(repo_id, user, min_role)

    return repo_access_dependency
