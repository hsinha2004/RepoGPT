import sys
from typing import Any

import pytest

from app.services.eval import cli


def test_every_command_opens_its_own_clients(monkeypatch: pytest.MonkeyPatch) -> None:
    """The CLI runs outside the API: without run_async_job no Mongo client exists."""
    called: list[str] = []
    monkeypatch.setattr(cli, "run_async_job", lambda fn, *a: called.append(fn.__name__))
    for argv in (["run", "--repo-id", "r1"], ["report"], ["reviews"]):
        monkeypatch.setattr(sys, "argv", ["cli", *argv])
        cli.main()
    assert called == ["execute_cli", "execute_report", "execute_reviews"]


def test_run_needs_a_repository(monkeypatch: pytest.MonkeyPatch, capsys: Any) -> None:
    monkeypatch.setattr(sys, "argv", ["cli", "run"])
    with pytest.raises(SystemExit):
        cli.main()
    assert "--repo-id" in capsys.readouterr().err
