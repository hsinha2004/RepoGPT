"""
Authentication service implementing Argon2id, JWT, refresh rotation, reuse detection, and CSRF.
"""

import asyncio
import functools
from datetime import UTC, datetime, timedelta
from smtplib import SMTPException
from typing import Any

import structlog
from pymongo.errors import DuplicateKeyError

from app.core.config import get_settings
from app.core.email import send_email
from app.core.errors import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    UnauthorizedError,
)
from app.core.security import (
    constant_time_compare,
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    validate_password_strength,
    verify_password,
)
from app.db.repositories.audit import AuditLogRepository
from app.db.repositories.sessions import SessionRepository
from app.db.repositories.users import UserRepository

logger = structlog.get_logger(__name__)

# A page that is reloaded while it refreshes never receives its new cookie and sends the old
# one again. For this long that is not treated as theft.
RELOAD_GRACE = timedelta(seconds=10)
RESET_LINK_VALID = timedelta(hours=1)
RESET_EMAIL_PAUSE = timedelta(minutes=2)
EMAIL_TAKEN = "An account with this email address already exists"

RESET_EMAIL = """Hello {name},

someone asked to reset the password of your {app} account. To choose a new password, open:

{link}

The link works once, for one hour. If you did not ask for this, ignore this email: your password
stays the same.
"""


@functools.cache
def _dummy_password_hash() -> str:
    return hash_password("not-a-real-password-0f9c2e")


class AuthService:
    def __init__(
        self,
        user_repo: UserRepository | None = None,
        session_repo: SessionRepository | None = None,
        audit_repo: AuditLogRepository | None = None,
    ) -> None:
        self.user_repo = user_repo or UserRepository()
        self.session_repo = session_repo or SessionRepository()
        self.audit_repo = audit_repo or AuditLogRepository()

    async def register(
        self,
        email: str,
        name: str,
        password: str,
        ip: str = "",
        user_agent: str = "",
    ) -> tuple[str, str, str, dict[str, Any]]:
        """
        Register a new account.
        Returns: (access_token, refresh_token, csrf_token, user_doc)
        """
        settings = get_settings()
        if not settings.ALLOW_REGISTRATION:
            raise ForbiddenError("User registration is currently disabled")

        validate_password_strength(password, email)

        existing = await self.user_repo.get_by_email(email)
        if existing:
            raise ConflictError(EMAIL_TAKEN)

        pw_hash = hash_password(password)
        try:
            user = await self.user_repo.create_user(email=email, name=name, password_hash=pw_hash)
        except DuplicateKeyError:  # a second click on "Register" arrived at the same moment
            raise ConflictError(EMAIL_TAKEN) from None
        user_id = str(user["_id"])

        # Audit log
        await self.audit_repo.record_event(
            actor_id=user_id,
            action="auth.register",
            target_type="user",
            target_id=user_id,
            ip=ip,
            user_agent=user_agent,
        )

        # Issue tokens
        access_token, refresh_token, csrf_token = await self._issue_session(
            user_id, user.get("role", "user"), ip, user_agent
        )
        return access_token, refresh_token, csrf_token, user

    async def login(
        self,
        email: str,
        password: str,
        ip: str = "",
        user_agent: str = "",
    ) -> tuple[str, str, str, dict[str, Any]]:
        """
        Email/password login with lockout and constant-time security checks.
        Returns: (access_token, refresh_token, csrf_token, user_doc)
        """
        user = await self.user_repo.get_by_email(email)
        generic_error = "Invalid email or password"

        if not user:
            # Spend the same Argon2 time as a real check so response time does not reveal
            # which emails have accounts.
            verify_password(password, _dummy_password_hash())
            raise UnauthorizedError(generic_error)

        user_id = str(user["_id"])
        now = datetime.now(UTC)

        # Check account lockout (§7.4)
        locked_until = user.get("locked_until")
        if locked_until and locked_until > now:
            minutes_left = max(1, int((locked_until - now).total_seconds() / 60))
            raise UnauthorizedError(
                f"Account is temporarily locked. Try again in {minutes_left} minutes."
            )

        pw_hash = user.get("password_hash")
        if not pw_hash:
            raise UnauthorizedError(generic_error)

        is_valid, needs_rehash = verify_password(password, pw_hash)
        if not is_valid:
            _, is_locked = await self.user_repo.record_login_failure(user_id)
            await self.audit_repo.record_event(
                actor_id=user_id,
                action="auth.login_failure",
                target_type="user",
                target_id=user_id,
                ip=ip,
                user_agent=user_agent,
                metadata={"is_locked": is_locked},
            )
            if is_locked:
                raise UnauthorizedError("Too many failed attempts. Account locked for 15 minutes.")
            raise UnauthorizedError(generic_error)

        if not user.get("is_active", True):
            raise UnauthorizedError("User account is inactive or disabled")

        # Rehash if parameters changed
        if needs_rehash:
            new_hash = hash_password(password)
            await self.user_repo.update_password(user_id, new_hash)

        await self.user_repo.record_login_success(user_id)

        await self.audit_repo.record_event(
            actor_id=user_id,
            action="auth.login_success",
            target_type="user",
            target_id=user_id,
            ip=ip,
            user_agent=user_agent,
        )

        access_token, refresh_token, csrf_token = await self._issue_session(
            user_id, user.get("role", "user"), ip, user_agent
        )
        return access_token, refresh_token, csrf_token, user

    async def refresh(
        self,
        raw_refresh_token: str,
        csrf_header: str,
        csrf_cookie: str,
        ip: str = "",
        user_agent: str = "",
    ) -> tuple[str, str, str, dict[str, Any]]:
        """
        Rotate refresh token with reuse detection (theft protection) and CSRF verification.
        """
        # CSRF double-submit check
        if (
            not csrf_header
            or not csrf_cookie
            or not constant_time_compare(csrf_header, csrf_cookie)
        ):
            raise UnauthorizedError("Invalid or missing CSRF token")

        token_h = hash_token(raw_refresh_token)
        session = await self.session_repo.get_by_token_hash(token_h)

        if not session:
            raise UnauthorizedError("Invalid session")

        family_id = session.get("family_id", "")
        user_id = session.get("user_id", "")

        now = datetime.now(UTC)
        was_used = session.get("replaced_by") is not None or session.get("revoked_at") is not None
        is_reload = was_used and await self._is_reload(session, now)

        # Theft detection: Token reuse! (§7.4)
        if was_used and not is_reload:
            # Revoke entire family!
            revoked_count = await self.session_repo.revoke_family(family_id)
            await self.audit_repo.record_event(
                actor_id=user_id,
                action="auth.refresh_token_reuse_detected",
                target_type="session_family",
                target_id=family_id,
                ip=ip,
                user_agent=user_agent,
                metadata={"revoked_sessions": revoked_count},
            )
            raise UnauthorizedError("Session compromised. All sessions revoked.")

        if session.get("expires_at") and session["expires_at"] < now:
            raise UnauthorizedError("Session has expired")

        user = await self.user_repo.get_by_id(user_id)
        if not user or not user.get("is_active", True):
            raise UnauthorizedError("User is no longer active")

        # Rotate tokens
        settings = get_settings()
        new_refresh_token = generate_opaque_token(32)
        new_token_hash = hash_token(new_refresh_token)
        new_csrf_token = generate_opaque_token(24)
        new_expires_at = now + timedelta(days=settings.REFRESH_TTL_DAYS)

        if is_reload:
            await self.session_repo.create_session(
                user_id=user_id,
                family_id=family_id,
                token_hash=new_token_hash,
                expires_at=new_expires_at,
                user_agent=user_agent,
                ip=ip,
            )
        else:
            await self.session_repo.rotate_session(
                old_token_hash=token_h,
                new_token_hash=new_token_hash,
                user_id=user_id,
                family_id=family_id,
                new_expires_at=new_expires_at,
                user_agent=user_agent,
                ip=ip,
            )

        access_token = create_access_token(user_id, user.get("role", "user"))
        return access_token, new_refresh_token, new_csrf_token, user

    async def _is_reload(self, session: dict[str, Any], now: datetime) -> bool:
        """The token was replaced a moment ago, and nobody has used or signed out its replacement."""
        replaced_by, replaced_at = session.get("replaced_by"), session.get("revoked_at")
        if not replaced_by or not replaced_at or now - replaced_at > RELOAD_GRACE:
            return False
        replacement = await self.session_repo.get_by_token_hash(replaced_by)
        return replacement is not None and replacement.get("revoked_at") is None

    async def logout(self, raw_refresh_token: str, user_id: str) -> None:
        token_h = hash_token(raw_refresh_token)
        session = await self.session_repo.get_by_token_hash(token_h)
        if session:
            # Everything from this sign-in, also a token whose reply was lost in a reload.
            await self.session_repo.revoke_family(session["family_id"])
        await self.audit_repo.record_event(
            actor_id=user_id,
            action="auth.logout",
            target_type="session",
            target_id=token_h[:12],
        )

    async def logout_all(self, user_id: str) -> None:
        count = await self.session_repo.revoke_all_for_user(user_id)
        await self.audit_repo.record_event(
            actor_id=user_id,
            action="auth.logout_all",
            target_type="user",
            target_id=user_id,
            metadata={"revoked_count": count},
        )

    async def request_password_reset(self, email: str, ip: str = "", user_agent: str = "") -> None:
        """Email a reset link, if the account exists.

        Runs after the reply was sent, so neither the answer nor its speed tells a stranger
        whether the address has an account.
        """
        user = await self.user_repo.get_by_email(email)
        if not user or not user.get("is_active", True):
            return
        user_id = str(user["_id"])
        now = datetime.now(UTC)
        last = (user.get("password_reset") or {}).get("requested_at")
        if last and last > now - RESET_EMAIL_PAUSE:  # do not let anyone flood a mailbox
            return

        settings = get_settings()
        token = generate_opaque_token(32)
        await self.user_repo.set_password_reset(user_id, hash_token(token), now + RESET_LINK_VALID)
        # After "#": browsers never send that part to a server, so it stays out of every log.
        link = f"{settings.APP_BASE_URL.rstrip('/')}/reset-password#token={token}"
        text = RESET_EMAIL.format(name=user.get("name", ""), app=settings.APP_NAME, link=link)
        try:
            await asyncio.to_thread(
                send_email, user["email"], f"Reset your {settings.APP_NAME} password", text
            )
        except (OSError, SMTPException) as exc:
            logger.error("password_reset_email_failed", error=str(exc))
            await self.user_repo.set_password_reset(user_id, None)
            return
        await self.audit_repo.record_event(
            actor_id=user_id,
            action="auth.password_reset_requested",
            target_type="user",
            target_id=user_id,
            ip=ip,
            user_agent=user_agent,
        )

    async def reset_password(
        self, token: str, new_password: str, ip: str = "", user_agent: str = ""
    ) -> None:
        """Set a new password with the token from the email and sign out every device."""
        token_h = hash_token(token)
        user = await self.user_repo.get_by_reset_token(token_h)
        if user:
            validate_password_strength(new_password, user["email"])
            user_id = str(user["_id"])
            if await self.user_repo.reset_password(user_id, hash_password(new_password), token_h):
                await self.session_repo.revoke_all_for_user(user_id)
                await self.audit_repo.record_event(
                    actor_id=user_id,
                    action="auth.password_reset",
                    target_type="user",
                    target_id=user_id,
                    ip=ip,
                    user_agent=user_agent,
                )
                return
        raise BadRequestError(
            "This link has expired or was already used. Ask for a new one.",
            code="INVALID_RESET_TOKEN",
        )

    async def replace_all_sessions(
        self, user_id: str, role: str, ip: str = "", user_agent: str = ""
    ) -> tuple[str, str, str]:
        """Sign out every session of the user and start a new one for this device.

        Used after a password change, so a stolen refresh token stops working.
        """
        await self.session_repo.revoke_all_for_user(user_id)
        return await self._issue_session(user_id, role, ip, user_agent)

    async def _issue_session(
        self,
        user_id: str,
        role: str,
        ip: str,
        user_agent: str,
    ) -> tuple[str, str, str]:
        settings = get_settings()
        now = datetime.now(UTC)
        family_id = generate_opaque_token(16)
        refresh_token = generate_opaque_token(32)
        csrf_token = generate_opaque_token(24)
        token_h = hash_token(refresh_token)
        expires_at = now + timedelta(days=settings.REFRESH_TTL_DAYS)

        await self.session_repo.create_session(
            user_id=user_id,
            family_id=family_id,
            token_hash=token_h,
            expires_at=expires_at,
            user_agent=user_agent,
            ip=ip,
        )

        access_token = create_access_token(user_id, role)
        return access_token, refresh_token, csrf_token


def get_auth_service() -> AuthService:
    return AuthService()
