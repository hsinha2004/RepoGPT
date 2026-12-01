from __future__ import annotations

from typing import Any


class ReadingOrderGenerator:
    """A deterministic list (up to 15 files) of what to read first, each with a true reason."""

    def generate(
        self,
        all_files: list[str],
        entry_points: list[dict[str, Any]],
        file_metrics: dict[str, dict[str, Any]],
        edges: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Produces ordered reading list with categories and rationale.

        Steps order:
            1. Documentation & Architecture (README.md, docs/*.md)
            2. Application Entry Points
            3. Top PageRank Modules (Core abstractions)
            4. Breadth-first along imports from entry points
            5. Key Configuration (docker, yaml, settings)
        """
        items: list[dict[str, Any]] = []
        seen_paths: set[str] = set()

        def add_item(path: str, category: str, reason: str) -> None:
            if path in all_files and path not in seen_paths and len(items) < 15:
                seen_paths.add(path)
                items.append(
                    {
                        "step": len(items) + 1,
                        "path": path,
                        "category": category,
                        "reason": reason,
                    }
                )

        # 1. Documentation & Architecture
        doc_candidates = [
            f
            for f in all_files
            if f.lower().startswith("readme")
            or "docs/architecture" in f.lower()
            or "docs/spec" in f.lower()
        ]
        doc_candidates.sort(key=lambda x: (0 if "readme" in x.lower() else 1, x))
        for d in doc_candidates[:3]:
            add_item(
                d,
                "documentation",
                "Explains what the project is"
                if "readme" in d.lower()
                else "Describes how the project is designed",
            )

        # 2. Application Entry Points
        # Dockerfiles are listed with the settings below; here, the code that starts the app.
        for ep in [e for e in entry_points if e.get("kind") != "container_entry"][:4]:
            ep_path = ep["path"]
            add_item(
                ep_path,
                "entry_point",
                f"Where the app starts: {ep.get('description', 'entry point')}",
            )

        # 3. The most-imported files. Every file gets a small baseline PageRank, so a file that
        # nothing imports (README, .gitignore) must not count as central: require fan_in > 0.
        ranked_files = sorted(
            [f for f in all_files if file_metrics.get(f, {}).get("fan_in", 0) > 0],
            key=lambda f: file_metrics[f].get("pagerank", 0.0),
            reverse=True,
        )
        for rf in ranked_files[:4]:
            n = file_metrics[rf]["fan_in"]
            add_item(rf, "core_module", f"Used by {n} other file{'' if n == 1 else 's'}")

        # 4. Breadth-First search along imports from entry points
        # Build adjacency list: src -> list[targets]
        adj: dict[str, list[str]] = {}
        for e in edges:
            src = e.get("source", "")
            tgt = e.get("target", "")
            if src and tgt and not tgt.startswith("ext:"):
                adj.setdefault(src, []).append(tgt)

        queue = [ep["path"] for ep in entry_points if ep["path"] in all_files]
        while queue and len(items) < 12:
            curr = queue.pop(0)
            for neighbor in adj.get(curr, []):
                if neighbor in all_files and neighbor not in seen_paths:
                    add_item(
                        neighbor,
                        "flow_path",
                        f"Used by {curr}",
                    )
                    queue.append(neighbor)
                if len(items) >= 12:
                    break

        # 5. Key Configuration & Infrastructure
        config_candidates = [
            f
            for f in all_files
            if f.endswith(
                (
                    "docker-compose.yml",
                    "docker-compose.yaml",
                    "Dockerfile",
                    "settings.yaml",
                    "config.py",
                    ".env.example",
                )
            )
        ]
        config_candidates.sort()
        for cfg in config_candidates:
            add_item(
                cfg,
                "configuration",
                "Settings and how the app is run",
            )
            if len(items) >= 15:
                break

        return items
