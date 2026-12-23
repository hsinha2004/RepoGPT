"""Accounts over HTTP with the real repositories: sign-in rules, reset by email, API tokens."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from httpx import AsyncClient

from app.core.config import Settings
from tests.fake_mongo import FakeDatabase

OLD, NEW = "Old#password2026", "New#password2026"


@pytest.fixture
async def web(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> Any:
    """``web.db``, ``web.mails`` and ``web.user(name)``: registers and returns their headers."""
    db = FakeDatabase()
    monkeypatch.setattr("app.db.mongo.get_database", lambda: db)
    monkeypatch.setattr("app.core.deps.get_database", lambda: db)
    mails: list[tuple[str, str, str]] = []
    monkeypatch.setattr("app.services.auth.service.send_email", lambda *a: mails.append(a))

    async def user(name: str, **fields: Any) -> dict[str, str]:
        res = await client.post(
            "/api/v1/auth/register",
            json={"email": f"{name}@example.com", "name": name, "password": OLD},
        )
        assert res.status_code == 200, res.text
        await db.users.update_one({"email": f"{name}@example.com"}, {"$set": {"x": 1, **fields}})
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    async def login(name: str, password: str) -> int:
        res = await client.post(
            "/api/v1/auth/login", json={"email": f"{name}@example.com", "password": password}
        )
        return int(res.status_code)

    return SimpleNamespace(db=db, mails=mails, user=user, login=login, http=client)


def _user(web: Any, name: str) -> dict[str, Any]:
    return next(u for u in web.db.users.docs if u["email"] == f"{name}@example.com")


async def test_temporary_password_must_be_changed_first(web: Any) -> None:
    root = await web.user("root", role="admin")
    ann = await web.user("ann")
    ann_id = str(_user(web, "ann")["_id"])
    res = await web.http.post(
        f"/api/v1/admin/users/{ann_id}/reset-password", headers=root, json={"new_password": NEW}
    )
    assert res.status_code == 204, res.text

    blocked = await web.http.get("/api/v1/repos", headers=ann)
    assert (blocked.status_code, blocked.json()["error"]["code"]) == (
        403,
        "PASSWORD_CHANGE_REQUIRED",
    )
    me = await web.http.get("/api/v1/auth/me", headers=ann)
    assert me.json()["must_change_password"] is True

    async def change(new: str) -> int:
        body = {"current_password": NEW, "new_password": new}
        return (
            await web.http.post("/api/v1/users/me/password", headers=ann, json=body)
        ).status_code

    assert await change(NEW) == 422  # the temporary one again
    assert await change("Third#password2026") == 200
    assert (await web.http.get("/api/v1/repos", headers=ann)).status_code == 200


async def test_an_administrator_is_always_left(web: Any) -> None:
    root = await web.user("root", role="admin")
    root_id = str(_user(web, "root")["_id"])
    for change in ({"role": "user"}, {"is_active": False}):
        res = await web.http.patch(f"/api/v1/admin/users/{root_id}", headers=root, json=change)
        assert res.status_code == 409, change
    gone = await web.http.request(
        "DELETE", "/api/v1/users/me", headers=root, json={"password": OLD}
    )
    assert (gone.status_code, gone.json()["error"]["code"]) == (409, "LAST_ADMIN")

    await web.user("ann")
    ann_id = str(_user(web, "ann")["_id"])
    res = await web.http.patch(
        f"/api/v1/admin/users/{ann_id}", headers=root, json={"role": "admin"}
    )
    assert res.json()["role"] == "admin"
    assert not {"password_hash", "api_token", "password_reset"} & set(res.json())


async def test_deleting_the_account_needs_the_password(web: Any) -> None:
    ann = await web.user("ann")
    assert (await web.http.delete("/api/v1/users/me", headers=ann)).status_code == 422
    for password, status in (("wrong", 400), (OLD, 200)):
        res = await web.http.request(
            "DELETE", "/api/v1/users/me", headers=ann, json={"password": password}
        )
        assert res.status_code == status, res.text
    assert web.db.users.docs == []
    # Both cookies are removed on the path where they were set.
    removed = " ".join(res.headers.get_list("set-cookie"))
    assert re.search(r"rg_csrf=.*?Path=/;", removed)
    assert re.search(r"rg_refresh=.*?Path=/api/v1/auth;", removed)


async def test_github_token_check_needs_a_login(web: Any) -> None:
    res = await web.http.post(
        "/api/v1/users/me/github-token/test", json={"token": "ghp_" + "x" * 36}
    )
    assert res.status_code == 401


async def test_ten_wrong_passwords_lock_the_account(web: Any) -> None:
    await web.user("ann")
    for _ in range(10):
        assert await web.login("ann", "wrong") == 401
    assert await web.login("ann", OLD) == 401  # right password, but locked now
    assert _user(web, "ann")["failed_login_count"] == 10


@pytest.fixture
def mail_on(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(SMTP_HOST="mail.test", APP_BASE_URL="https://repogpt.test/")
    monkeypatch.setattr("app.api.v1.auth.get_settings", lambda: settings)
    monkeypatch.setattr("app.services.auth.service.get_settings", lambda: settings)


async def _forgot(web: Any, name: str) -> tuple[int, dict[str, Any]]:
    res = await web.http.post("/api/v1/auth/forgot-password", json={"email": f"{name}@example.com"})
    return res.status_code, res.json()


async def _reset(web: Any, token: str, password: str) -> int:
    res = await web.http.post(
        "/api/v1/auth/reset-password", json={"token": token, "new_password": password}
    )
    return int(res.status_code)


@pytest.mark.usefixtures("mail_on")
async def test_password_reset_by_email(web: Any) -> None:
    ann = await web.user("ann")
    await web.http.post("/api/v1/users/me/api-token", headers=ann)

    assert await _forgot(web, "nobody") == await _forgot(web, "ann")  # same answer for both
    [(to, _, text)] = web.mails
    assert to == "ann@example.com"
    token = re.search(r"https://repogpt\.test/reset-password#token=(\S+)", text)[1]
    assert token not in str(web.db.users.docs)  # only its hash is stored

    await _forgot(web, "ann")
    assert len(web.mails) == 1  # not again within two minutes

    assert await _reset(web, "x" * 43, NEW) == 400
    assert await _reset(web, token, "password123") == 422  # weak: the link stays valid
    assert await _reset(web, token, NEW) == 200
    assert await _reset(web, token, "Third#password2026") == 400  # works once
    assert (await web.login("ann", OLD), await web.login("ann", NEW)) == (401, 200)
    old_sessions = [s for s in web.db.sessions.docs if s["revoked_at"] is None]
    assert len(old_sessions) == 1  # only the sign-in one line above
    assert "api_token" not in _user(web, "ann")
    assert _user(web, "ann")["must_change_password"] is False


@pytest.mark.usefixtures("mail_on")
async def test_reset_link_expires_and_failed_mail_can_be_retried(
    web: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    await web.user("ann")

    def no_mail_server(*_: Any) -> None:
        raise ConnectionRefusedError("no server")

    with monkeypatch.context() as patch:
        patch.setattr("app.services.auth.service.send_email", no_mail_server)
        assert (await _forgot(web, "ann"))[0] == 200
    await _forgot(web, "ann")
    [(_, _, text)] = web.mails
    token = text.split("#token=")[1].split()[0]
    past = datetime.now(UTC) - timedelta(minutes=1)
    await web.db.users.update_one({}, {"$set": {"password_reset.expires_at": past}})
    assert await _reset(web, token, NEW) == 400


async def test_forgot_password_says_when_email_is_not_set_up(web: Any) -> None:
    status, body = await _forgot(web, "ann")
    assert (status, body["error"]["code"]) == (503, "EMAIL_NOT_CONFIGURED")


async def test_api_token_reads_and_searches_only(web: Any) -> None:
    root = await web.user("root", role="admin")
    made = (await web.http.post("/api/v1/users/me/api-token", headers=root)).json()
    assert made["token"].startswith("rgpt_")
    assert made["token"] not in str(web.db.users.docs)
    bot = {"Authorization": f"Bearer {made['token']}"}

    me = await web.http.get("/api/v1/auth/me", headers=bot)
    assert (me.json()["email"], me.json()["api_token_last4"]) == ("root@example.com", made["last4"])
    assert (await web.http.get("/api/v1/repos", headers=bot)).status_code == 200
    search = "/api/v1/repos/607f1f77bcf86cd799439011/search"
    assert (await web.http.post(search, headers=bot, json={"query": "x"})).status_code == 404

    refused = [
        ("GET", "/api/v1/admin/users"),  # no administrator rights
        ("POST", "/api/v1/repos"),
        ("POST", "/api/v1/users/me/api-token"),
        ("DELETE", "/api/v1/users/me"),
        ("PATCH", "/api/v1/users/me"),
    ]
    for method, path in refused:
        assert (await web.http.request(method, path, headers=bot, json={})).status_code == 403, path

    await web.http.delete("/api/v1/users/me/api-token", headers=root)
    assert (await web.http.get("/api/v1/repos", headers=bot)).status_code == 401


def test_send_email_uses_the_chosen_security(monkeypatch: pytest.MonkeyPatch) -> None:
    import smtplib

    from app.core import email

    log: list[str] = []

    class Server:
        def __init__(self, host: str, port: int, **_: Any) -> None:
            log.append(f"{type(self).__name__} {host}:{port}")

        def __enter__(self) -> Server:
            return self

        def __exit__(self, *_: object) -> None: ...
        def starttls(self, **_: Any) -> None:
            log.append("starttls")

        def login(self, user: str, _password: str) -> None:
            log.append(f"login {user}")

        def send_message(self, message: Any) -> None:
            log.append(f"to {message['To']}: {message.get_content().strip()}")

    class SecureServer(Server): ...

    monkeypatch.setattr(smtplib, "SMTP", Server)
    monkeypatch.setattr(smtplib, "SMTP_SSL", SecureServer)
    for security, user, expected in (
        ("starttls", "bot", ["Server m:25", "starttls", "login bot", "to a@b.c: hi"]),
        ("ssl", "bot", ["SecureServer m:25", "login bot", "to a@b.c: hi"]),
        ("none", "", ["Server m:25", "to a@b.c: hi"]),
    ):
        log.clear()
        settings = Settings(SMTP_HOST="m", SMTP_PORT=25, SMTP_SECURITY=security, SMTP_USER=user)
        monkeypatch.setattr(email, "get_settings", lambda s=settings: s)
        email.send_email("a@b.c", "subject", "hi")
        assert log == expected
