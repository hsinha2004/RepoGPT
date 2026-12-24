"""The call tree under the sources of flow questions."""

from types import SimpleNamespace
from typing import Any

from app.schemas.retrieval import RetrievedChunk, RouteResult
from app.services.llm.prompts.templates import FLOW_NOTE, INSUFFICIENT_NOTE, answer_notes
from app.services.retrieval.call_tree import INTRO, MAX_FUNCTIONS, add_call_tree
from app.services.retrieval.candidates import SearchTarget
from app.services.retrieval.context_builder import ContextBuilder

TARGET = SearchTarget(repo_id="r1", commit_sha="c", embedding_model="m")
EMPTY = "<sources>\nS\n</sources>"
Function = tuple[str, str | None, str, str]  # path, class, name, code


def piece(path: str, parent: str | None, name: str, text: str) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=f"{path}:{parent}:{name}",
        repo_id="r1",
        commit_sha="c",
        path=path,
        language="python",
        chunk_type="code",
        symbol_name=name,
        parent_symbol=parent,
        start_line=1,
        end_line=9,
        text=text,
        embed_text=text,
        token_count=1,
    )


async def tree(
    start: Function, *others: Function, intent: str = "flow", target: SearchTarget = TARGET
) -> list[str]:
    """The lines of the tree for one source in a repository with these functions."""
    functions = [start, *others]

    async def by_names(_repo: str, names: list[str], limit: int) -> list[dict[str, Any]]:  # noqa: ARG001
        return [
            {
                "path": path,
                "parent": parent,
                "name": name,
                "kind": "method" if parent else "function",
                "language": "python",
                "start_line": 7,
                "chunk_ids": [f"{path}:{parent}:{name}"],
            }
            for path, parent, name, _ in functions
            if name in names
        ]

    async def by_ids(ids: list[str]) -> list[dict[str, Any]]:
        return [
            {"_id": i, "text": code} for p, c, n, code in functions if (i := f"{p}:{c}:{n}") in ids
        ]

    retrieval: Any = SimpleNamespace(
        symbol_repo=SimpleNamespace(find_by_name_lowers=by_names),
        chunk_repo=SimpleNamespace(get_by_ids=by_ids),
    )
    route = RouteResult(intent=intent, strategy="hybrid", reason="test")  # type: ignore[arg-type]
    context = await add_call_tree(retrieval, [target], route, EMPTY, [piece(*start)])
    if context == EMPTY:
        return []
    head, rest = context.split(f"\n<calls>\n{INTRO}\n")
    assert head == "<sources>\nS"
    return rest.removesuffix("\n</calls>\n</sources>").split("\n")


async def test_the_steps_are_indented_in_the_order_of_the_code() -> None:
    start = ("client.py", "Client", "send", "def send(self):\n  self._check()\n  self._auth(x)")
    others = [
        ("client.py", "Client", "_auth", "def _auth(self):\n  self._redirects()"),
        ("client.py", "Client", "_check", "def _check(self): ..."),
        ("client.py", "Client", "_redirects", "def _redirects(self):\n  write_bytes()"),
        ("client.py", "AsyncClient", "_auth", "def _auth(self): ..."),
        ("wire.py", None, "write_bytes", "def write_bytes():\n  too_far()"),
        ("wire.py", None, "too_far", "def too_far(): ..."),
    ]
    assert await tree(start, *others) == [
        "Client.send (client.py)",
        "  Client._check",
        "  Client._auth",
        "    Client._redirects",
        "      write_bytes (wire.py:7)",
    ]
    assert await tree(start, *others, intent="locate") == []


async def test_the_same_name_in_the_next_layer_is_a_step() -> None:
    start = ("routes.py", None, "create_task", "def create_task():\n  service.create_task()")
    below = ("service.py", "TaskService", "create_task", "def create_task(self): ...")
    assert await tree(start, below) == [
        "create_task (routes.py)",
        "  TaskService.create_task (service.py:7)",
    ]


async def test_unclear_names_and_tests_are_left_out() -> None:
    start = ("a.py", None, "run", "def run():\n  close()\n  helper()\n  run()")
    others = [
        ("b.py", None, "close", "def close(): ..."),
        ("c.py", None, "close", "def close(): ..."),
        ("tests/test_a.py", None, "helper", "def helper(): ..."),
    ]
    assert await tree(start, *others) == []


async def test_only_the_chosen_files_and_not_too_many_functions() -> None:
    names = [f"step{i}" for i in range(40)]
    start = ("a.py", None, "run", "\n".join(f"{n}()" for n in names))
    others = [("b.py", None, n, "...") for n in names]
    assert 1 < len(await tree(start, *others)) <= MAX_FUNCTIONS
    only = SearchTarget(
        repo_id="r1", commit_sha="c", embedding_model="m", paths=frozenset({"a.py"})
    )
    assert await tree(start, *others, target=only) == []


def test_room_for_the_tree_is_kept_free() -> None:
    chunks = [piece(f"{i}.py", None, "f", f"word{i} " * 60) for i in range(2)]
    builder = ContextBuilder(max_tokens=700)
    assert len(builder.build_context(chunks)[1]) == 2
    assert len(builder.build_context(chunks, reserve=400)[1]) == 1


def test_only_flow_questions_are_told_to_name_every_step() -> None:
    assert answer_notes(insufficient=False, intent="flow") == FLOW_NOTE
    assert answer_notes(insufficient=True, intent="flow") == INSUFFICIENT_NOTE + FLOW_NOTE
    assert answer_notes(insufficient=False, intent="explain") == ""
