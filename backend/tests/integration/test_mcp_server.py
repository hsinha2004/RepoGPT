"""The MCP script as a client starts it: a real process, talking to a real HTTP server."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import pytest
import uvicorn

from app.core.deps import get_current_user
from app.main import create_app
from tests.fake_mongo import FakeDatabase
from tests.integration.test_import_and_sync import db, imported  # noqa: F401

SCRIPT = Path(__file__).parents[3] / "frontend" / "public" / "repogpt_mcp.py"


async def talk(url: str, *messages: dict[str, Any] | str, token: str = "rgpt_x") -> dict[Any, Any]:  # noqa: S107
    lines = [m if isinstance(m, str) else json.dumps({"jsonrpc": "2.0", **m}) for m in messages]
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        str(SCRIPT),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        env={"REPOGPT_URL": url, "REPOGPT_TOKEN": token, "SYSTEMROOT": "C:\\Windows"},
    )
    out, _ = await asyncio.wait_for(process.communicate("\n".join(lines).encode()), 60)
    assert b"\r" not in out
    replies = [json.loads(line) for line in out.decode().splitlines()]
    return {r["id"]: r.get("result", r.get("error")) for r in replies}


def use(number: int, tool: str, **arguments: Any) -> dict[str, Any]:
    return {
        "id": number,
        "method": "tools/call",
        "params": {"name": tool, "arguments": arguments},
    }


def text(reply: dict[str, Any], failed: bool = False) -> str:
    assert reply["isError"] is failed, reply
    return str(reply["content"][0]["text"])


@pytest.fixture
async def server(db: FakeDatabase, monkeypatch: pytest.MonkeyPatch) -> Any:  # noqa: F811
    monkeypatch.setattr("app.core.deps.get_database", lambda: db)
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: {"_id": "u1", "role": "user"}
    web = uvicorn.Server(uvicorn.Config(app, port=0, lifespan="off", log_level="error"))
    task = asyncio.create_task(web.serve())
    while not web.started:
        await asyncio.sleep(0.01)
    yield f"http://127.0.0.1:{web.servers[0].sockets[0].getsockname()[1]}"
    web.should_exit = True
    await task


async def test_all_tools_on_an_imported_repository(server: str, tmp_path: Path) -> None:
    repo_id = await imported(tmp_path)
    said = await talk(
        server,
        {"id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"method": "notifications/initialized"},
        {"id": 1, "method": "tools/list"},
        use(2, "list_repositories"),
        use(3, "search_code", repository=repo_id, query="load settings", limit=3),
        use(4, "read_file", repository=repo_id, path="app/main.py", start_line=2, end_line=3),
        use(5, "get_overview", repository=repo_id),
        use(6, "what_breaks", repository=repo_id, path="app/settings.py"),
        use(7, "read_file", repository=repo_id, path="nope.py"),
        use(8, "search_code", repository="no-such-repo", query="x"),
    )
    assert said[0]["protocolVersion"] == "2025-06-18"
    assert {t["name"] for t in said[1]["tools"]} == {
        "list_repositories",
        "search_code",
        "read_file",
        "get_overview",
        "what_breaks",
    }
    assert repo_id in text(said[2])
    assert "app/settings.py:" in text(said[3])
    assert text(said[4]).startswith("app/main.py, lines 2-3 of ")
    assert len(text(said[5])) > 50
    assert "app/main.py  step 1  uses load" in text(said[6])
    assert "404" in text(said[7], failed=True)
    assert repo_id in text(said[8], failed=True)  # tells the model what exists


async def test_bad_messages_and_settings_do_not_stop_the_script() -> None:
    said = await talk(
        "http://127.0.0.1:9",  # nothing listens here
        "not json",
        {"id": 1, "method": "initialize", "params": {"protocolVersion": "1999-01-01"}},
        {"id": 2, "method": "resources/list"},
        use(3, "delete_everything"),
        use(4, "search_code", repository="a" * 24),
        use(5, "read_file", repository="a" * 24, path="x", mode="w"),
        use(6, "get_overview", repository="a" * 24),
        {"id": 7, "method": "ping"},
    )
    assert said[None]["code"] == -32700
    assert said[1]["protocolVersion"] == "2025-11-25"
    assert said[2]["code"] == -32601
    assert "no tool" in text(said[3], failed=True)
    assert "'query'" in text(said[4], failed=True)
    assert "'mode'" in text(said[5], failed=True)
    assert "cannot be reached" in text(said[6], failed=True)
    assert said[7] == {}
