"""
Context retrieval and symbol mapping engine for code review (§10.2).

Context comes from the indexed chunk store, which holds redacted text only, so no raw
secrets are ever sent to the review model.
"""

from __future__ import annotations

from typing import Any

import structlog

from app.db.repositories.chunks import ChunkRepository
from app.db.repositories.files import FileRepository
from app.db.repositories.graph import GraphRepository
from app.db.repositories.symbols import SymbolRepository
from app.services.parsing.registry import ParserRegistry
from app.services.review.diff_parser import ParsedFileDiff

logger = structlog.get_logger(__name__)

MAX_CALLER_FILES = 5
MAX_CALLER_CHUNKS = 4
SNIPPET_CHARS = 600


def _approx_tokens(text: str) -> int:
    return max(1, len(text) // 4)


class ReviewContextBuilder:
    """
    Maps diff hunks to enclosing symbols and retrieves repository context (§10.2):
    1-hop callers from the dependency graph, related tests, and project conventions.
    """

    def __init__(
        self,
        symbol_repo: SymbolRepository,
        file_repo: FileRepository,
        parser_registry: ParserRegistry | None = None,
        graph_repo: GraphRepository | None = None,
        chunk_repo: ChunkRepository | None = None,
    ) -> None:
        self.symbol_repo = symbol_repo
        self.file_repo = file_repo
        self.parser_registry = parser_registry or ParserRegistry()
        self.graph_repo = graph_repo
        self.chunk_repo = chunk_repo

    async def map_symbols(
        self,
        repo_id: str,
        path: str,
        head_content: str,
        file_diff: ParsedFileDiff,
    ) -> list[dict[str, Any]]:
        """
        Parses head content with tree-sitter to find symbols enclosing changed lines,
        and compares with base symbols to classify as added / modified / removed.
        """
        changed_lines = set(file_diff.changed_new_lines)
        if not changed_lines and not file_diff.is_added and not file_diff.is_deleted:
            return []

        head_symbols: list[dict[str, Any]] = []
        if head_content:
            try:
                parsed_file = self.parser_registry.parse_file(head_content, path)
                for s in parsed_file.symbols:
                    head_symbols.append(
                        {
                            "name": s.name,
                            "kind": s.kind,
                            "start_line": s.start_line,
                            "end_line": s.end_line,
                            "signature": getattr(s, "signature", None),
                        }
                    )
            except Exception as exc:
                logger.warning("head_symbol_extraction_failed", path=path, error=str(exc))

        base_symbols = await self.symbol_repo.list_for_file(repo_id, path)
        base_by_name = {s.get("name"): s for s in base_symbols if s.get("name")}

        mapped: list[dict[str, Any]] = []

        if file_diff.is_added:
            for hs in head_symbols:
                mapped.append(
                    {
                        "name": hs["name"],
                        "kind": hs["kind"],
                        "start_line": hs["start_line"],
                        "end_line": hs["end_line"],
                        "status": "added",
                    }
                )
            return mapped

        if file_diff.is_deleted:
            for bs in base_symbols:
                mapped.append(
                    {
                        "name": bs.get("name", "unknown"),
                        "kind": bs.get("kind", "symbol"),
                        "start_line": bs.get("start_line", 1),
                        "end_line": bs.get("end_line", 1),
                        "status": "removed",
                    }
                )
            return mapped

        for hs in head_symbols:
            s_start = hs["start_line"]
            s_end = hs["end_line"]
            if any(s_start <= ln <= s_end for ln in changed_lines):
                base_s = base_by_name.get(hs["name"])
                mapped.append(
                    {
                        "name": hs["name"],
                        "kind": hs["kind"],
                        "start_line": s_start,
                        "end_line": s_end,
                        "status": "modified" if base_s else "added",
                        "base_signature": base_s.get("signature") if base_s else None,
                    }
                )

        return mapped

    async def _caller_context(
        self,
        repo_id: str,
        path: str,
        changed_symbols: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Chunks from files that import or call into `path`, preferring ones that use a changed symbol."""
        if self.graph_repo is None or self.chunk_repo is None:
            return []
        edges = await self.graph_repo.get_neighbors(repo_id, [path])
        caller_paths = sorted(
            {
                str(e["source"])
                for e in edges
                if e.get("target") == path and e.get("source") and e.get("source") != path
            }
        )[:MAX_CALLER_FILES]
        if not caller_paths:
            return []

        names = [str(s["name"]) for s in changed_symbols if s.get("name")]
        chunks = await self.chunk_repo.get_chunks_for_files(repo_id, caller_paths)

        def usage(chunk: dict[str, Any]) -> int:
            text = chunk.get("text", "")
            return sum(1 for n in names if n in text)

        ranked = sorted(
            chunks, key=lambda c: (-usage(c), c.get("path", ""), c.get("start_line", 0))
        )
        if names:
            ranked = [c for c in ranked if usage(c) > 0] or ranked
        return ranked[:MAX_CALLER_CHUNKS]

    async def _first_chunk(self, repo_id: str, path: str) -> dict[str, Any] | None:
        if self.chunk_repo is None:
            return None
        if not await self.file_repo.get_by_path(repo_id, path):
            return None
        chunks = await self.chunk_repo.list_for_file(repo_id, path)
        return chunks[0] if chunks else None

    async def retrieve_file_context(
        self,
        repo_id: str,
        path: str,
        changed_symbols: list[dict[str, Any]],
        token_budget: int = 4000,
    ) -> list[dict[str, Any]]:
        """
        Retrieves context items (callers, related tests, conventions) capped by token budget.
        Assigns sequential IDs C1, C2, ...
        """
        if token_budget <= 0:
            return []

        context_items: list[dict[str, Any]] = []
        used_tokens = 0

        def add(category: str, chunk: dict[str, Any]) -> bool:
            nonlocal used_tokens
            snippet = str(chunk.get("text", ""))[:SNIPPET_CHARS]
            cost = _approx_tokens(snippet)
            if used_tokens + cost > token_budget:
                return False
            used_tokens += cost
            context_items.append(
                {
                    "source_id": f"C{len(context_items) + 1}",
                    "path": chunk.get("path", ""),
                    "start_line": chunk.get("start_line", 1),
                    "end_line": chunk.get("end_line", 1),
                    "category": category,
                    "snippet": snippet,
                }
            )
            return True

        # 1. Blast radius: code in files that depend on the changed file (1-hop reverse edges)
        for chunk in await self._caller_context(repo_id, path, changed_symbols):
            if not add("caller", chunk):
                return context_items

        # 2. Related test file
        base_name = path.split("/")[-1].split(".")[0]
        test_candidates = [
            f"tests/test_{base_name}.py",
            f"tests/{base_name}_test.py",
            f"backend/tests/test_{base_name}.py",
            path.replace(".py", "_test.py"),
        ]
        test_candidates += [f"tests/test_{s['name']}.py" for s in changed_symbols if s.get("name")]
        for t_path in test_candidates:
            test_chunk = await self._first_chunk(repo_id, t_path)
            if test_chunk:
                add("test", test_chunk)
                break

        # 3. Project conventions
        for c_path in ("CONTRIBUTING.md", ".editorconfig", "pyproject.toml"):
            convention_chunk = await self._first_chunk(repo_id, c_path)
            if convention_chunk:
                add("convention", convention_chunk)
                break

        return context_items
