"""A wrong current password is a bad input (400), not an expired session (401)."""

from unittest.mock import AsyncMock

import pytest

from app.core.errors import BadRequestError
from app.core.security import hash_password
from app.services.users.service import UserService


@pytest.mark.asyncio
async def test_wrong_current_password_is_a_400_and_changes_nothing() -> None:
    repo = AsyncMock()
    repo.get_by_id.return_value = {
        "_id": "u1",
        "email": "a@example.com",
        "password_hash": hash_password("Right#pass2026"),
    }
    svc = UserService(user_repo=repo)

    with pytest.raises(BadRequestError) as err:
        await svc.change_password("u1", "Wrong#pass2026", "New#password2026x")

    assert err.value.status_code == 400
    assert err.value.code == "INVALID_CURRENT_PASSWORD"
    repo.update_password.assert_not_awaited()
