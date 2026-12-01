"""The fallback overview and reading order state only facts found in the code."""

from pathlib import Path

import pytest

from app.api.v1 import repos as repos_api
from app.services.analysis.overview import (
    OverviewService,
    drop_invented_paths,
    drop_repeats,
    has_loop,
)
from app.services.analysis.reading_order import ReadingOrderGenerator

FILES = ["README.md", ".gitignore", "app/main.py", "app/config.py", "app/db.py"]
# PageRank gives every file a baseline share; only fan_in says something imports it.
METRICS = {
    "README.md": {"pagerank": 0.15, "fan_in": 0},
    ".gitignore": {"pagerank": 0.15, "fan_in": 0},
    "app/main.py": {"pagerank": 0.15, "fan_in": 0},
    "app/config.py": {"pagerank": 0.35, "fan_in": 2},
    "app/db.py": {"pagerank": 0.20, "fan_in": 1},
}
ENTRY = [
    {"path": "app/main.py", "kind": "app_factory", "description": "FastAPI application factory"}
]


def test_reading_order_never_calls_unimported_files_core() -> None:
    order = ReadingOrderGenerator().generate(FILES, ENTRY, METRICS, [])
    core = [s["path"] for s in order if s["category"] == "core_module"]
    assert core == ["app/config.py", "app/db.py"]
    assert ".gitignore" not in [s["path"] for s in order]  # no padding with unrelated files
    assert order[0]["reason"] == "Explains what the project is"


def test_heuristic_overview_states_only_facts() -> None:
    reading = ReadingOrderGenerator().generate(FILES, ENTRY, METRICS, [])
    markdown, _ = OverviewService(llm=None)._generate_heuristic(  # type: ignore[arg-type]
        repo_name="Demo",
        tech_stack=[
            {"name": "FastAPI", "category": "framework"},
            {"name": "python", "category": "language"},
        ],
        entry_points=ENTRY,
        reading_order=reading,
        file_metrics=METRICS,
        sources_list=[{"id": "S1", "path": "README.md"}, {"id": "S2", "path": "app/config.py"}],
        readme_text="# Demo\n\nA tiny task tracker.",
    )
    assert "Demo** is written in python. A tiny task tracker. [S1]" in markdown
    assert "Frameworks: FastAPI" in markdown
    assert "`app/config.py`: used by 2 other files. [S2]" in markdown
    assert "`app/main.py`: FastAPI application factory." in markdown
    for invented in (
        "Custom",
        "In-memory",
        "Component layer",
        "Domain Processing",
        "centrality",
        ".gitignore",
    ):
        assert invented not in markdown


def test_heuristic_overview_leaves_out_empty_sections() -> None:
    markdown, _ = OverviewService(llm=None)._generate_heuristic(  # type: ignore[arg-type]
        repo_name="Bare",
        tech_stack=[],
        entry_points=[],
        reading_order=[],
        file_metrics={"x.txt": {"pagerank": 1.0, "fan_in": 0}},
        sources_list=[],
        readme_text="",
    )
    assert markdown == "## What this project is\n\n**Bare**."


def test_snapshot_reader_stays_inside_the_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    snap = tmp_path / "snapshots" / "r1" / "abc"
    (snap / "app").mkdir(parents=True)
    (snap / "app" / "main.py").write_text("app = FastAPI()", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("nope", encoding="utf-8")

    class S:
        DATA_DIR = str(tmp_path)
        MAX_FILE_SIZE_KB = 1

    monkeypatch.setattr(repos_api, "get_settings", lambda: S)
    assert repos_api.read_snapshot_text("r1", "abc", "app/main.py") == "app = FastAPI()"
    assert repos_api.read_snapshot_text("r1", "abc", "../../../secret.txt") == ""
    assert repos_api.read_snapshot_text("r1", "abc", "missing.py") == ""
    (snap / "big.txt").write_text("x" * 2048, encoding="utf-8")
    assert repos_api.read_snapshot_text("r1", "abc", "big.txt") == ""


def test_lines_with_invented_paths_are_dropped() -> None:
    text = "\n".join(
        [
            "- `backend/`: the API. [S1]",
            "- Reporting lives in `services/reporting/`. [S1]",
            "- Start with `frontend/src/app.tsx`. [S1]",
            "- Read `main.py` and call `verify_password`. [S2]",
            "- Run `docker compose up -d`. [S3]",
        ]
    )
    known = ["backend/app/main.py", "frontend/src/App.tsx"]
    assert drop_invented_paths(text, known).splitlines() == [
        "- `backend/`: the API. [S1]",
        "- Read `main.py` and call `verify_password`. [S2]",
        "- Run `docker compose up -d`. [S3]",
    ]


def test_repeated_statements_are_dropped_and_loops_detected() -> None:
    text = "\n".join(
        [
            "TaskFlow is a task manager with a FastAPI backend. [S1]",
            "## Architecture",
            "TaskFlow is a task manager with a FastAPI backend. [S1]",
        ]
    )
    assert drop_repeats(text).count("TaskFlow is a task manager") == 1
    assert not has_loop(text)
    looping = "\n".join(
        f"{i}. Backend generates a JWT token for the user. [S1]" for i in range(1, 4)
    )
    assert has_loop(looping)


class _UncitedLLM:
    """A local model that ignores the citation rule and invents a folder."""

    name = "ollama"

    async def complete(self, *_args: object, **_kwargs: object) -> object:
        class R:
            text = 'Lives in `services/reporting-util/`.\n```json\n{"suggested_questions": ["Q1?"]}\n```'

        return R()


@pytest.mark.asyncio
async def test_uncited_llm_overview_falls_back_to_facts() -> None:
    out = await OverviewService(llm=_UncitedLLM()).generate_overview(  # type: ignore[arg-type]
        repo_name="Demo",
        commit_sha="abc1234",
        readme_text="# Demo\n\nA tiny task tracker.",
        tech_stack=[],
        entry_points=ENTRY,
        reading_order=[],
        file_metrics=METRICS,
        top_files=[{"path": "app/config.py", "text": "SETTINGS = {}"}],
    )
    assert "reporting-util" not in out["markdown"]
    assert out["markdown"].startswith("## What this project is")
    assert out["suggested_questions"] == ["Q1?"]
