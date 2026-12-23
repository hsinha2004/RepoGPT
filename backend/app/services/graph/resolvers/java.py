from __future__ import annotations

import posixpath
from collections import defaultdict

from app.services.graph.resolvers.base import PerFileSet


class JavaImportResolver:
    """Resolves Java import statements to project files or package nodes (§8.8)."""

    def __init__(self) -> None:
        self._by_name = PerFileSet(self._index)
        self._dirs = PerFileSet(
            lambda files: sorted({posixpath.dirname(f) for f in files if f.endswith(".java")})
        )

    @staticmethod
    def _index(files: set[str]) -> dict[str, list[str]]:
        by_name: dict[str, list[str]] = defaultdict(list)
        for f in sorted(files):
            by_name[posixpath.basename(f)].append(f)
        return by_name

    def resolve(
        self,
        source_path: str,
        raw_import: str,
        all_project_files: set[str],
        **_kwargs: str,
    ) -> str:
        """Resolves Java import to internal path or ext:<pkg>.

        Examples:
            - 'com.taskflow.report.CsvExporter' -> 'tools/report/CsvExporter.java' or 'src/main/java/.../CsvExporter.java'
            - 'java.util.List' -> 'ext:java.util'
            - 'org.springframework.boot.*' -> 'ext:org.springframework'
        """
        _ = source_path
        spec = raw_import.strip().rstrip(";")
        if not spec:
            return "ext:unknown"

        # Check standard Java / Android packages
        if spec.startswith(("java.", "javax.", "jakarta.", "android.")):
            parts = spec.split(".")
            pkg = ".".join(parts[:2]) if len(parts) >= 2 else parts[0]
            return f"ext:{pkg}"

        # 1. Wildcard import e.g. "com.example.service.*"
        is_wildcard = spec.endswith(".*")
        clean_spec = spec[:-2] if is_wildcard else spec

        parts = clean_spec.split(".")
        if not parts:
            return "ext:unknown"

        # If it's a specific class import: last part is class name
        class_name = parts[-1]
        rel_class_path = posixpath.join(*parts) + ".java"

        # Direct search: does a project file end with this full package path?
        same_name = self._by_name(all_project_files).get(f"{class_name}.java", [])
        for f in same_name:
            if f == rel_class_path or f.endswith(f"/{rel_class_path}"):
                return f

        # If not matched by full package path, match by ClassName.java
        if len(same_name) == 1:
            return same_name[0]

        # If wildcard or package, check for package directory
        pkg_dir = posixpath.join(*parts)
        for folder in self._dirs(all_project_files):
            if folder == pkg_dir or folder.endswith(f"/{pkg_dir}"):
                return folder

        # Unresolved -> external package
        top_pkg = ".".join(parts[:2]) if len(parts) >= 2 else parts[0]
        return f"ext:{top_pkg}"
