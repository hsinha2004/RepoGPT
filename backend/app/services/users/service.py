"""
User account management service (profile, password, PAT, deletion, quotas).
"""

from typing import Any

import httpx

from app.core.config import get_settings
from app.core.deps import API_TOKEN_PREFIX
from app.core.errors import (
    BadRequestError,
    ConflictError,
    UnauthorizedError,
    UpstreamError,
    ValidationFailedError,
)
from app.core.security import (
    encrypt_secret,
    generate_opaque_token,
    hash_password,
    hash_token,
    validate_password_strength,
    verify_password,
)
from app.db.repositories.audit import AuditLogRepository
from app.db.repositories.benchmarks import BenchmarkRepository
from app.db.repositories.sessions import SessionRepository
from app.db.repositories.users import UserRepository


class UserService:
    def __init__(
        self,
        user_repo: UserRepository | None = None,
        session_repo: SessionRepository | None = None,
        audit_repo: AuditLogRepository | None = None,
    ) -> None:
        self.user_repo = user_repo or UserRepository()
        self.session_repo = session_repo or SessionRepository()
        self.audit_repo = audit_repo or AuditLogRepository()

    async def update_profile(self, user_id: str, name: str) -> dict[str, Any]:
        await self.user_repo.update_profile(user_id, name)
        user = await self.user_repo.get_by_id(user_id)
        if not user:
            raise UnauthorizedError("User not found")
        return user

    async def _user_with_password(self, user_id: str, password: str) -> dict[str, Any]:
        """The user, once the password they typed is confirmed."""
        user = await self.user_repo.get_by_id(user_id)
        if not user:
            raise UnauthorizedError("User not found")

        pw_hash = user.get("password_hash")
        if not pw_hash:
            raise ValidationFailedError("Account does not have a local password configured")

        is_valid, _ = verify_password(password, pw_hash)
        if not is_valid:
            # 400, not 401: a wrong form value must not look like an expired session to the client.
            raise BadRequestError(
                "Current password does not match", code="INVALID_CURRENT_PASSWORD"
            )
        return user

    async def change_password(self, user_id: str, current_password: str, new_password: str) -> None:
        user = await self._user_with_password(user_id, current_password)
        validate_password_strength(new_password, user["email"])
        if new_password == current_password:
            raise ValidationFailedError("The new password must be different from the current one")
        new_hash = hash_password(new_password)
        await self.user_repo.update_password(user_id, new_hash)
        await self.audit_repo.record_event(
            actor_id=user_id,
            action="user.password_changed",
            target_type="user",
            target_id=user_id,
        )

    async def set_github_pat(self, user_id: str, pat: str) -> dict[str, Any]:
        last4 = pat[-4:] if len(pat) >= 4 else pat
        encrypted = encrypt_secret(pat)
        await self.user_repo.set_github_pat(user_id, encrypted, last4)
        await self.audit_repo.record_event(
            actor_id=user_id,
            action="user.github_pat_set",
            target_type="user",
            target_id=user_id,
            metadata={"last4": last4},
        )
        return {"has_pat": True, "last4": last4}

    async def remove_github_pat(self, user_id: str) -> dict[str, Any]:
        await self.user_repo.remove_github_pat(user_id)
        await self.audit_repo.record_event(
            actor_id=user_id,
            action="user.github_pat_removed",
            target_type="user",
            target_id=user_id,
        )
        return {"has_pat": False, "last4": None}

    async def create_api_token(self, user_id: str) -> str:
        """The token itself is returned once and never stored, only its hash."""
        token = API_TOKEN_PREFIX + generate_opaque_token(32)
        await self.user_repo.set_api_token(user_id, hash_token(token), token[-4:])
        await self._audit_api_token(user_id, "created")
        return token

    async def remove_api_token(self, user_id: str) -> None:
        await self.user_repo.set_api_token(user_id, None)
        await self._audit_api_token(user_id, "removed")

    async def _audit_api_token(self, user_id: str, what: str) -> None:
        await self.audit_repo.record_event(
            actor_id=user_id,
            action=f"user.api_token_{what}",
            target_type="user",
            target_id=user_id,
        )

    async def test_github_pat(self, pat: str) -> dict[str, Any]:
        settings = get_settings()
        headers = {
            "Authorization": f"token {pat}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "RepoGPT",
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                res = await client.get(f"{settings.GITHUB_API_URL}/user", headers=headers)
                if res.status_code == 200:
                    data = res.json()
                    return {
                        "valid": True,
                        "login": data.get("login"),
                        "rate_limit_remaining": res.headers.get("x-ratelimit-remaining"),
                    }
                elif res.status_code == 401:
                    return {"valid": False, "message": "Invalid credentials or token expired"}
                else:
                    return {"valid": False, "message": f"GitHub returned status {res.status_code}"}
        except Exception as e:
            raise UpstreamError(f"Failed to communicate with GitHub API: {str(e)}") from e

    async def delete_account(self, user_id: str, password: str) -> None:
        """
        Delete user account and all owned assets (§7.4).
        """
        user = await self._user_with_password(user_id, password)
        if user.get("role") == "admin" and not await self.user_repo.count_other_admins(user_id):
            raise ConflictError(
                "You are the only administrator. Make someone else administrator first.",
                code="LAST_ADMIN",
            )

        from app.db.mongo import get_collection
        from app.services.indexing.sync import RepoDeletionService, delete_owned_children

        await self.session_repo.revoke_all_for_user(user_id)
        owned = (
            await get_collection("repositories")
            .find({"owner_id": user_id}, {"_id": 1})
            .to_list(None)
        )
        deleter = RepoDeletionService()
        for repo in owned:
            await deleter.delete_repository_data(str(repo["_id"]))
        # Chats on repositories shared with the user, memberships and uploads.
        await delete_owned_children(
            "conversations", {"user_id": user_id}, "messages", "conversation_id"
        )
        await delete_owned_children("eval_runs", {"user_id": user_id}, "eval_results", "run_id")
        for col_name in ("repo_members", "messages"):
            await get_collection(col_name).delete_many({"user_id": user_id})
        await get_collection("benchmarks").delete_many({"owner_id": user_id})
        await BenchmarkRepository().delete_questions_of_user(user_id)
        await self.user_repo.delete_user(user_id)
        await self.audit_repo.record_event(
            actor_id=user_id,
            action="user.account_deleted",
            target_type="user",
            target_id=user_id,
        )


def get_user_service() -> UserService:
    return UserService()
