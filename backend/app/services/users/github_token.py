"""Load a user's stored GitHub personal access token for server-side GitHub calls."""

from __future__ import annotations

from typing import Any

import structlog

from app.core.security import decrypt_secret
from app.db.repositories.users import UserRepository

logger = structlog.get_logger(__name__)


def decrypt_user_pat(user: dict[str, Any] | None) -> str | None:
    """Decrypt the PAT on a user document, or None when absent or unreadable."""
    encrypted = (user or {}).get("github_pat_encrypted")
    if not encrypted:
        return None
    try:
        return decrypt_secret(encrypted) or None
    except Exception:
        logger.warning("github_pat_decrypt_failed", user_id=str((user or {}).get("_id")))
        return None


async def load_user_github_pat(user_id: str | None) -> str | None:
    """Look up and decrypt a user's PAT inside the worker (tokens never travel via the broker)."""
    if not user_id:
        return None
    return decrypt_user_pat(await UserRepository().get_by_id(user_id))
