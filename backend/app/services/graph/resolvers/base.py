from __future__ import annotations

from collections.abc import Callable
from typing import Generic, Protocol, TypeVar

T = TypeVar("T")


class PerFileSet(Generic[T]):
    """A value worked out once for a set of project files, not once per import.

    One graph build passes the same set object for every import. Searching all files for each
    import took over a minute on 1,000 files.
    """

    def __init__(self, build: Callable[[set[str]], T]) -> None:
        self._build = build
        self._last: tuple[set[str], T] | None = None

    def __call__(self, files: set[str]) -> T:
        last = self._last
        if last is None or last[0] is not files:
            last = self._last = (files, self._build(files))
        return last[1]


class ImportResolver(Protocol):
    """Protocol for language-specific import path resolvers (§8.8)."""

    def resolve(
        self,
        source_path: str,
        raw_import: str,
        all_project_files: set[str],
        **kwargs: str,
    ) -> str:
        """Resolves a raw import specifier to a project-relative file path or an external package.

        Returns:
            - A normalized internal path relative to repo root (e.g., 'backend/app/db.py')
            - Or 'ext:<package_name>' for external dependencies (e.g., 'ext:fastapi')
        """
        ...
