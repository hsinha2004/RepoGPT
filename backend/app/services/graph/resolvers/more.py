"""Import resolvers for C#, C/C++, PHP, Ruby and Rust."""

from __future__ import annotations

import posixpath
import re
from collections import defaultdict

from app.services.graph.resolvers.base import PerFileSet


def _by_name(files: set[str]) -> dict[str, list[str]]:
    """File name -> the files with it, those closest to the root first."""
    found: dict[str, list[str]] = defaultdict(list)
    for f in sorted(files, key=lambda f: (f.count("/"), f)):
        found[posixpath.basename(f)].append(f)
    return found


def _ends_with(path: str, tail: str) -> bool:
    return path == tail or path.endswith(f"/{tail}")


class CImportResolver:
    """``#include "shop/order.h"``, written without the quotes; ``<vector>`` keeps its brackets."""

    def __init__(self) -> None:
        self._names = PerFileSet(_by_name)

    def resolve(
        self, source_path: str, raw_import: str, all_project_files: set[str], **_kwargs: str
    ) -> str:
        spec = posixpath.normpath(raw_import.strip("<>"))
        beside = posixpath.normpath(posixpath.join(posixpath.dirname(source_path), spec))
        if not raw_import.startswith("<") and beside in all_project_files:
            return beside
        for f in self._names(all_project_files).get(posixpath.basename(spec), []):
            if _ends_with(f, spec) and ("/" in spec or not raw_import.startswith("<")):
                return f
        return f"ext:{spec}"


class CSharpImportResolver:
    """``using Shop.Orders;`` names a namespace; by convention that is also the folder."""

    def __init__(self) -> None:
        self._folders = PerFileSet(
            lambda files: sorted(
                {posixpath.dirname(f) for f in files if f.endswith(".cs")},
                key=lambda d: (d.count("/"), d),
            )
        )

    def resolve(
        self, source_path: str, raw_import: str, all_project_files: set[str], **_kwargs: str
    ) -> str:
        _ = source_path
        parts = raw_import.split(".")
        if parts[0] not in ("System", "Microsoft"):
            folders = self._folders(all_project_files)
            # Shop.Core.Orders is Shop.Core/Orders, Shop/Core/Orders, Core/Orders or Orders.
            wanted = [raw_import.replace(".", "/")]
            wanted += [f"{'.'.join(parts[:i])}/{'/'.join(parts[i:])}" for i in range(2, len(parts))]
            wanted += [raw_import, *("/".join(parts[i:]) for i in range(1, len(parts)))]
            for tail in wanted:
                for folder in folders:
                    if _ends_with(folder, tail):
                        return folder
        return f"ext:{'.'.join(parts[:2])}"


class PhpImportResolver:
    """``use App\\Models\\User;`` (PSR-4: folders follow the namespace) and ``require 'x.php'``."""

    def __init__(self) -> None:
        self._names = PerFileSet(_by_name)

    def resolve(
        self, source_path: str, raw_import: str, all_project_files: set[str], **_kwargs: str
    ) -> str:
        if raw_import.startswith("./"):
            spec = raw_import[2:]
            beside = posixpath.normpath(posixpath.join(posixpath.dirname(source_path), spec))
            for path in (beside, posixpath.normpath(spec)):  # beside the file, or from the root
                if path in all_project_files:
                    return path
            return f"ext:{spec}"
        parts = raw_import.split("\\")
        same_name = self._names(all_project_files).get(f"{parts[-1]}.php", [])
        for i in range(len(parts) - 1):
            tail = "/".join(parts[i:]) + ".php"
            for f in same_name:
                if _ends_with(f, tail):
                    return f
        # App\\Mail -> src/Mail.php: the first part of the namespace often has no folder.
        roots = {"src", "app", "lib", "includes", parts[0].lower()}
        for f in same_name:
            if len(parts) > 1 and posixpath.basename(posixpath.dirname(f)).lower() in roots:
                return f
        return f"ext:{'/'.join(parts[:2])}"


class RubyImportResolver:
    """``require 'gem/file'``; ``require_relative`` arrives as ``./file``."""

    def resolve(
        self, source_path: str, raw_import: str, all_project_files: set[str], **_kwargs: str
    ) -> str:
        spec = raw_import.removesuffix(".rb")
        if spec.startswith("./"):
            path = posixpath.normpath(posixpath.join(posixpath.dirname(source_path), spec)) + ".rb"
            return path if path in all_project_files else f"ext:{spec[2:]}"
        for path in (f"lib/{spec}.rb", f"{spec}.rb", f"app/{spec}.rb"):
            if path in all_project_files:
                return path
        return f"ext:{spec.split('/')[0]}"


class RustImportResolver:
    """``crate::db::Pool`` -> src/db.rs or src/db/mod.rs; also other crates of a workspace."""

    def __init__(self) -> None:
        self._crates = PerFileSet(self._find_crates)

    @staticmethod
    def _find_crates(files: set[str]) -> dict[str, str]:
        """Crate name -> its src folder, taken from the name of the folder around it."""
        # shortcut: a crate with another name in Cargo.toml counts as external; pass the
        # Cargo.toml names in, like go_module for Go, if users miss those links.
        crates = {}
        for f in files:
            root = re.match(r"(?:(.*/)?([^/]+)/)?src/lib\.rs$", f)
            if root and root[2]:
                crates[root[2].replace("-", "_")] = f"{root[1] or ''}{root[2]}/src"
        return crates

    def resolve(
        self, source_path: str, raw_import: str, all_project_files: set[str], **_kwargs: str
    ) -> str:
        first, *rest = raw_import.split("::")
        folder, name = posixpath.split(source_path)
        stem = name.removesuffix(".rs")
        # The children of src/db.rs are in src/db/; those of main, lib and mod files are beside it.
        module = folder if stem in ("mod", "lib", "main") else posixpath.join(folder, stem)
        crates = self._crates(all_project_files)
        if first == "crate":
            before, found, _ = f"/{source_path}".rpartition("/src/")
            base = f"{before}/src".strip("/") if found else folder
        elif first == "self":
            base = module
        elif first == "super":
            base = posixpath.dirname(module)
            while rest and rest[0] == "super":
                base, rest = posixpath.dirname(base), rest[1:]
        elif first in crates:
            base = crates[first]
        else:
            return f"ext:{first}"
        # The last parts can be a function or type inside the module's file.
        for length in range(len(rest), 0, -1):
            path = posixpath.join(base, *rest[:length])
            for candidate in (f"{path}.rs", f"{path}/mod.rs"):
                if candidate in all_project_files:
                    return candidate
        for candidate in (f"{base}.rs", f"{base}/mod.rs", f"{base}/lib.rs", f"{base}/main.rs"):
            if candidate in all_project_files:
                return candidate
        return f"ext:{first}"
