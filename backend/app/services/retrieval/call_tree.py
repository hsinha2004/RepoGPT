"""What the found functions call, as an indented tree: the steps of a flow, in the order of the code.

The search finds the place a question names ("What happens inside Client.send?"), but the steps are
in the functions called from there. Their code would fill the context, and a small model then
answers worse; their names cost under 200 tokens and show the model the whole path.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from app.schemas.retrieval import RetrievedChunk, RouteResult
from app.services.ingestion.filter import classify_file_kind
from app.services.retrieval.candidates import SearchTarget

if TYPE_CHECKING:
    from app.services.retrieval.service import RetrievalService

# "explain" too: a question about steps is often taken for one.
CALL_TREE_INTENTS = {"flow", "explain"}
CALL_TREE_TOKENS = 500  # room to keep free in the context; a tree is rarely longer
START_SOURCES = 5
STEPS = 3
MAX_PER_START = 20
MAX_FUNCTIONS = 30
CALLABLE_KINDS = {"function", "method", "constructor"}
# Without the first \b, one very long word (minified code) takes seconds.
CALL_RE = re.compile(r"\b([A-Za-z_]\w{2,})\s*(?:<[\w\s,.\[\]]{0,60}>)?\(")
INTRO = (
    "The functions that the sources call, read from the code: each function, and indented below it "
    "what it calls, in the order of the code. Use this to find the steps; cite the source that "
    "shows them."
)

Key = tuple[str, str | None, str]  # path, class, name


def _label(key: Key) -> str:
    _, parent, name = key
    return f"{parent}.{name}" if parent else name


def _definition(name: str, caller: Key, found: list[dict[str, Any]]) -> dict[str, Any] | None:
    """What a call means: something in the same file, or the only thing with this name elsewhere."""
    path, parent, own_name = caller
    same = [
        s for s in found if s["path"] == path and (name != own_name or s.get("parent") != parent)
    ]
    if same:
        # The text of a function also holds its own name: `def send(`.
        near = next((s for s in same if s.get("parent") == parent), same[0])
        return near if name != own_name else None
    others = [s for s in found if s["path"] != path]
    return others[0] if len(others) == 1 else None


async def _find_calls(
    retrieval: RetrievalService, target: SearchTarget, texts: dict[Key, str]
) -> dict[Key, dict[Key, dict[str, Any]]]:
    """The functions of this repository that each text calls, in the order of the code."""
    names = {key: dict.fromkeys(CALL_RE.findall(text)) for key, text in texts.items()}
    wanted = {name for called in names.values() for name in called}
    by_name: dict[str, list[dict[str, Any]]] = {}
    # A private TypeScript method is stored with its "#".
    for s in await retrieval.symbol_repo.find_by_name_lowers(
        target.repo_id, [*wanted, *(f"#{n}" for n in wanted)], limit=4000
    ):
        if (
            s["kind"] in CALLABLE_KINDS
            and target.holds(s["path"])
            and classify_file_kind(s["path"], s.get("language") or "") != "test"
        ):
            by_name.setdefault(s["name"].lstrip("#"), []).append(s)
    calls: dict[Key, dict[Key, dict[str, Any]]] = {}
    for caller, called in names.items():
        calls[caller] = {}
        for name in called:
            symbol = _definition(name, caller, by_name.get(name, []))
            if symbol:
                calls[caller][(symbol["path"], symbol.get("parent"), name)] = symbol
    return calls


async def _texts(retrieval: RetrievalService, symbols: dict[Key, dict[str, Any]]) -> dict[Key, str]:
    ids = [i for s in symbols.values() for i in s.get("chunk_ids") or []]
    docs = {str(d["_id"]): d["text"] for d in await retrieval.chunk_repo.get_by_ids(ids)}
    return {
        key: "\n".join(docs[i] for i in s.get("chunk_ids") or [] if i in docs)
        for key, s in symbols.items()
    }


def _tree_lines(starts: list[Key], calls: dict[Key, dict[Key, dict[str, Any]]]) -> list[str]:
    """Each function once; near calls first when there are too many."""
    lines: list[str] = []
    shown: set[Key] = set()
    for start in starts:
        if start in shown or len(shown) >= MAX_FUNCTIONS:
            continue
        shown.add(start)
        room = min(MAX_PER_START, MAX_FUNCTIONS - len(shown) + 1) - 1
        below: dict[Key, list[Key]] = {}
        level = [start]
        for _ in range(STEPS):
            following: list[Key] = []
            for caller in level:
                for key in calls.get(caller, {}):
                    if room > 0 and key not in shown:
                        shown.add(key)
                        room -= 1
                        below.setdefault(caller, []).append(key)
                        following.append(key)
            level = following
        if start not in below:
            continue

        lines.append(f"{_label(start)} ({start[0]})")
        todo = [(key, start, 1) for key in reversed(below[start])]
        while todo:
            key, caller, depth = todo.pop()
            line = calls[caller][key].get("start_line")
            place = f" ({key[0]}:{line})" if key[0] != caller[0] else ""
            lines.append("  " * depth + _label(key) + place)
            todo += [(k, key, depth + 1) for k in reversed(below.get(key, []))]
    return lines


async def add_call_tree(
    retrieval: RetrievalService,
    targets: list[SearchTarget],
    route: RouteResult,
    context: str,
    sources: list[RetrievedChunk],
) -> str:
    """The context with the call tree of its best sources at the end, for questions about steps."""
    if route.intent not in CALL_TREE_INTENTS:
        return context
    lines: list[str] = []
    for target in targets:
        texts: dict[Key, str] = {}
        code = [
            c
            for c in sources
            if c.repo_id == target.repo_id
            and c.chunk_type == "code"
            and classify_file_kind(c.path, c.language) == "code"
        ]
        for c in code[:START_SOURCES]:
            name = (c.symbol_name or c.path.rsplit("/", 1)[-1]).lstrip("#")
            key = (c.path, c.parent_symbol, name)
            texts[key] = f"{texts.get(key, '')}\n{c.text}"
        starts = list(texts)
        calls: dict[Key, dict[Key, dict[str, Any]]] = {}
        for step in range(STEPS):
            calls |= await _find_calls(retrieval, target, texts)
            new = {k: s for c in texts for k, s in calls[c].items() if k not in calls}
            if not new or step == STEPS - 1:
                break
            texts = await _texts(retrieval, new)
        lines += _tree_lines(starts, calls)
    if not lines:
        return context
    tree = "\n".join(["<calls>", INTRO, *lines, "</calls>"])
    return f"{context.removesuffix('</sources>')}{tree}\n</sources>"
