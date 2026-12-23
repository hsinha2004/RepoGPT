from __future__ import annotations

import posixpath

from app.services.graph.resolvers.base import PerFileSet


class GoImportResolver:
    """Resolves Go import paths to internal package directories or external packages (§8.8)."""

    STD_PACKAGES = {
        "archive",
        "bufio",
        "bytes",
        "compress",
        "container",
        "context",
        "crypto",
        "database",
        "debug",
        "encoding",
        "errors",
        "expvar",
        "flag",
        "fmt",
        "go",
        "hash",
        "html",
        "image",
        "index",
        "io",
        "log",
        "math",
        "mime",
        "net",
        "os",
        "path",
        "plugin",
        "reflect",
        "regexp",
        "runtime",
        "sort",
        "strconv",
        "strings",
        "sync",
        "syscall",
        "testing",
        "text",
        "time",
        "unicode",
        "unsafe",
    }

    def __init__(self) -> None:
        self._go_dirs = PerFileSet(
            lambda files: sorted({posixpath.dirname(f) for f in files if f.endswith(".go")})
        )

    def resolve(
        self,
        source_path: str,
        raw_import: str,
        all_project_files: set[str],
        **kwargs: str,
    ) -> str:
        """Resolves Go import path to the package's folder ("." for the repository root).

        Examples:
            - 'fmt' -> 'ext:fmt'
            - 'net/http' -> 'ext:net/http'
            - 'github.com/gorilla/mux' -> 'ext:github.com/gorilla/mux'
            - 'taskflow/pkg/server' (go.mod says 'module taskflow') -> 'pkg/server'
        """
        _ = source_path
        spec = raw_import.strip().strip('"').strip("'")
        if not spec:
            return "ext:unknown"

        # Standard library package
        first_segment = spec.split("/")[0]
        if first_segment in self.STD_PACKAGES:
            return f"ext:{spec}"

        module_name = kwargs.get("go_module", "").strip()

        go_dirs = self._go_dirs(all_project_files)

        # In-module import: e.g. "taskflow/scheduler" where module is "taskflow"
        if module_name and (spec == module_name or spec.startswith(f"{module_name}/")):
            sub_path = spec[len(module_name) :].lstrip("/")
            for folder in go_dirs:
                if folder == sub_path or (sub_path and folder.endswith(f"/{sub_path}")):
                    return folder or "."
            return f"ext:{spec}"

        # The module name is unknown (go.mod is not at the root): a folder with the package's name
        # counts when there is only one.
        last_pkg = spec.split("/")[-1]
        if not module_name:
            matching = [d for d in go_dirs if posixpath.basename(d) == last_pkg]
            if len(matching) == 1:
                return matching[0]

        # External package
        return f"ext:{spec}"
