from __future__ import annotations

import json
import re
from typing import Any

import structlog

from app.core.config import get_settings
from app.services.chat.citations import verify_and_clean_citations
from app.services.llm.base import ChatMessage, LLMProvider

logger = structlog.get_logger(__name__)

_CODE_SPAN = re.compile(r"`([^`\n]+)`")


def drop_invented_paths(markdown: str, known_paths: list[str]) -> str:
    """Remove lines that name a file or folder the repository does not have.

    Small models cite a real source and still invent a path next to it (``services/reporting/``).
    A token counts as a path when it has a slash or a file extension.
    """
    known: set[str] = set()
    for p in known_paths:
        parts = p.split("/")
        known.add(parts[-1])  # bare file names ("main.py") are fine too
        known.update("/".join(parts[:i]) for i in range(1, len(parts) + 1))

    def invented(token: str) -> bool:
        t = token.strip().rstrip("/")
        looks_like_path = "/" in t or re.search(r"\.[A-Za-z]{1,5}$", t) is not None
        return looks_like_path and " " not in t and t not in known

    return "\n".join(
        line
        for line in markdown.splitlines()
        if not any(invented(m) for m in _CODE_SPAN.findall(line))
    )


def _sentence(line: str) -> str:
    """A line without list markers and citations, to compare repeated statements."""
    return re.sub(r"^\s*(?:[-*]|\d+\.)\s*|\s*\[S\d+(?:,\s*S\d+)*\]", "", line).strip()


def has_loop(markdown: str) -> bool:
    """True when the same statement appears 3 or more times: the model got stuck repeating itself."""
    counts: dict[str, int] = {}
    for line in markdown.splitlines():
        s = _sentence(line)
        if len(s) > 20:
            counts[s] = counts.get(s, 0) + 1
    return any(n >= 3 for n in counts.values())


def drop_repeats(markdown: str) -> str:
    """Keep the first copy of a statement the model wrote twice."""
    seen: set[str] = set()
    out = []
    for line in markdown.splitlines():
        s = _sentence(line)
        if len(s) > 20:
            if s in seen:
                continue
            seen.add(s)
        out.append(line)
    return "\n".join(out)


class OverviewService:
    """Generates structured onboarding overview and suggested questions (§8.9)."""

    def __init__(self, llm: LLMProvider) -> None:
        self.llm = llm

    async def generate_overview(
        self,
        repo_name: str,
        commit_sha: str,
        readme_text: str,
        tech_stack: list[dict[str, Any]],
        entry_points: list[dict[str, Any]],
        reading_order: list[dict[str, Any]],
        file_metrics: dict[str, dict[str, Any]],
        top_files: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Produces repo onboarding overview with [S#] citations and suggested questions."""
        # 1. Prepare numbered sources from top files and docs
        sources_list: list[dict[str, Any]] = []
        source_id_counter = 1

        # Source 1: README if available
        if readme_text:
            s_id = f"S{source_id_counter}"
            source_id_counter += 1
            sources_list.append(
                {
                    "id": s_id,
                    "path": "README.md",
                    "start_line": 1,
                    "end_line": len(readme_text.splitlines()) or 1,
                    "symbol": None,
                    "snippet": readme_text[:600],
                }
            )

        # Top file cards
        for f in top_files[:14]:
            s_id = f"S{source_id_counter}"
            source_id_counter += 1
            sources_list.append(
                {
                    "id": s_id,
                    "path": f.get("path", ""),
                    "start_line": 1,
                    "end_line": f.get("loc", 50),
                    "symbol": f.get("symbol_name"),
                    "snippet": f.get("text", "")[:300] or f.get("summary", "")[:300],
                }
            )

        sources_context = {s["id"]: s for s in sources_list}

        # 2. Decide between LLM and deterministic heuristic generation
        if self.llm.name != "fake":
            try:
                overview_md, questions = await self._generate_with_llm(
                    repo_name=repo_name,
                    commit_sha=commit_sha,
                    readme_text=readme_text,
                    tech_stack=tech_stack,
                    entry_points=entry_points,
                    reading_order=reading_order,
                    file_metrics=file_metrics,
                    sources_list=sources_list,
                )
            except Exception as e:
                logger.warning("overview_llm_failed_falling_back_to_heuristic", error=str(e))
                overview_md, questions = self._generate_heuristic(
                    repo_name=repo_name,
                    tech_stack=tech_stack,
                    entry_points=entry_points,
                    reading_order=reading_order,
                    file_metrics=file_metrics,
                    sources_list=sources_list,
                    readme_text=readme_text,
                )
        else:
            overview_md, questions = self._generate_heuristic(
                repo_name=repo_name,
                tech_stack=tech_stack,
                entry_points=entry_points,
                reading_order=reading_order,
                file_metrics=file_metrics,
                sources_list=sources_list,
                readme_text=readme_text,
            )

        # 3. Clean citations against available sources, and drop lines naming paths that don't exist
        looping = has_loop(overview_md)
        overview_md = drop_repeats(drop_invented_paths(overview_md, list(file_metrics)))
        clean_result = verify_and_clean_citations(overview_md, sources_context)
        if self.llm.name != "fake" and (
            looping or not re.search(r"\[S\d+", clean_result.cleaned_text)
        ):
            # Text with no valid citation can't be checked, and a looping model has stopped making
            # sense; show the facts found in the code instead (keep the model's suggested questions).
            logger.warning("overview_llm_unusable_falling_back_to_heuristic", looping=looping)
            overview_md, _ = self._generate_heuristic(
                repo_name=repo_name,
                tech_stack=tech_stack,
                entry_points=entry_points,
                reading_order=reading_order,
                file_metrics=file_metrics,
                sources_list=sources_list,
                readme_text=readme_text,
            )
            clean_result = verify_and_clean_citations(overview_md, sources_context)

        return {
            "markdown": clean_result.cleaned_text,
            "suggested_questions": questions,
            "sources": sources_list,
            "tech_stack": tech_stack,
            "entry_points": entry_points,
            "reading_order": reading_order,
        }

    async def _generate_with_llm(
        self,
        repo_name: str,
        commit_sha: str,
        readme_text: str,
        tech_stack: list[dict[str, Any]],
        entry_points: list[dict[str, Any]],
        reading_order: list[dict[str, Any]],
        file_metrics: dict[str, dict[str, Any]],
        sources_list: list[dict[str, Any]],
    ) -> tuple[str, list[str]]:
        """Invokes LLM with strict prompt to produce onboarding overview (§8.9)."""
        prompt_sources = "\n".join(
            f'<source id="{s["id"]}" path="{s["path"]}">\n{s["snippet"]}\n</source>'
            for s in sources_list
        )

        tech_summary = ", ".join(t["name"] for t in tech_stack[:10])
        entry_summary = ", ".join(f"{e['path']} ({e['kind']})" for e in entry_points[:5])
        reading_summary = ", ".join(r["path"] for r in reading_order[:5])
        readme_snippet = readme_text[:500] if readme_text else ""

        system_msg = (
            "You are RepoGPT, generating an onboarding architectural overview of a repository for developers.\n"
            "Produce structured Markdown with the following exact sections:\n"
            "## What this project is\n"
            "## Architecture at a glance\n"
            "## Key modules\n"
            "## How a request flows\n"
            "## How to run\n"
            "## Where to start\n\n"
            "Rules:\n"
            "1. Support every claim with inline [S#] citations from <sources>.\n"
            "2. At the very end of your response, output a JSON block with 6-8 repo-specific suggested questions:\n"
            '```json\n{"suggested_questions": ["..."]}\n```'
        )

        user_msg = (
            f"<sources>\n{prompt_sources}\n</sources>\n\n"
            f"Repository: {repo_name} @ {commit_sha[:7]}\n"
            f"Detected Tech: {tech_summary}\n"
            f"Entry Points: {entry_summary}\n"
            f"Suggested Reading Order: {reading_summary}\n"
            f"README snippet: {readme_snippet}\n"
            "Generate the onboarding overview now.\n\n"
            # Small local models skip citations unless reminded last (measured on chat: 0/8 -> 7/8).
            "Cite your sources: put the ID of the source that shows it, in square brackets, right after "
            "every sentence about this code. Use only the IDs from the <source> tags above. Do not name "
            "folders, files or tools that are not in the sources."
        )

        res = await self.llm.complete(
            [
                ChatMessage(role="system", content=system_msg),
                ChatMessage(role="user", content=user_msg),
            ],
            model=get_settings().LLM_MODEL or "default",
            max_tokens=2000,
            temperature=0.2,
        )

        text = res.text
        # Extract suggested questions if present
        questions: list[str] = []
        if "```json" in text:
            parts = text.split("```json")
            text = parts[0].strip()
            json_block = parts[1].split("```")[0].strip()
            try:
                parsed = json.loads(json_block)
                questions = parsed.get("suggested_questions", [])
            except Exception:
                pass

        if not questions:
            questions = self._default_questions(entry_points, file_metrics)

        return text, questions

    def _generate_heuristic(
        self,
        repo_name: str,
        tech_stack: list[dict[str, Any]],
        entry_points: list[dict[str, Any]],
        reading_order: list[dict[str, Any]],
        file_metrics: dict[str, dict[str, Any]],
        sources_list: list[dict[str, Any]],
        readme_text: str,
    ) -> tuple[str, list[str]]:
        """Deterministic heuristic generator for offline mode and tests (§8.9)."""
        # Only facts found in the code: a section with nothing true to say is left out.
        path_to_sid: dict[str, str] = {s["path"]: s["id"] for s in sources_list}

        def cite(path: str) -> str:
            sid = path_to_sid.get(path)
            return f" [{sid}]" if sid else ""

        readme_path = next((p for p in path_to_sid if p.lower() == "readme.md"), "")
        tech_by_cat: dict[str, list[str]] = {}
        for t in tech_stack:
            tech_by_cat.setdefault(t["category"], []).append(t["name"])
        languages = [x for x in tech_by_cat.get("language", []) if x != "generic"]

        # 1. What this project is
        first_para = next(
            (
                line.strip()
                for line in readme_text.splitlines()
                if line.strip() and not line.strip().startswith(("#", "!", "[", "<", "```"))
            ),
            "",
        )
        what = f"**{repo_name}**"
        what += f" is written in {', '.join(languages)}." if languages else "."
        if first_para:
            what += f" {first_para}{cite(readme_path)}"
        sections = ["## What this project is\n\n" + what]

        # 2. Built with
        built = [
            f"- {label}: {', '.join(tech_by_cat[cat])}"
            for cat, label in (
                ("framework", "Frameworks"),
                ("database", "Databases"),
                ("infra", "Runs with"),
                ("testing", "Tests"),
            )
            if tech_by_cat.get(cat)
        ]
        if built:
            sections.append("## Built with\n\n" + "\n".join(built))

        # 3. Folders, with how many files each holds
        counts: dict[str, int] = {}
        for f in file_metrics:
            if "/" in f:
                top = f.split("/")[0]
                counts[top] = counts.get(top, 0) + 1
        if counts:
            sections.append(
                "## Main folders\n\n"
                + "\n".join(
                    f"- `{d}/`: {n} file{'' if n == 1 else 's'}"
                    for d, n in sorted(counts.items(), key=lambda kv: -kv[1])
                )
            )

        # 4. Most-imported files (fan_in > 0: the baseline PageRank alone means nothing)
        central = sorted(
            [f for f, m in file_metrics.items() if m.get("fan_in", 0) > 0],
            key=lambda f: file_metrics[f].get("pagerank", 0.0),
            reverse=True,
        )[:6]
        if central:
            sections.append(
                "## Most-used files\n\n"
                + "\n".join(
                    f"- `{f}`: used by {file_metrics[f]['fan_in']} other file"
                    f"{'' if file_metrics[f]['fan_in'] == 1 else 's'}.{cite(f)}"
                    for f in central
                )
            )

        # 5. Where the app starts
        if entry_points:
            sections.append(
                "## Where the app starts\n\n"
                + "\n".join(
                    f"- `{ep['path']}`: {ep.get('description', 'entry point')}.{cite(ep['path'])}"
                    for ep in entry_points[:5]
                )
            )

        # 6. Where to start reading
        if reading_order:
            sections.append(
                "## Where to start reading\n\n"
                + "\n".join(
                    f"{item['step']}. `{item['path']}`: {item['reason']}.{cite(item['path'])}"
                    for item in reading_order[:8]
                )
            )

        markdown = "\n\n".join(sections)
        questions = self._default_questions(entry_points, file_metrics)
        return markdown, questions

    def _default_questions(
        self,
        entry_points: list[dict[str, Any]],
        file_metrics: dict[str, dict[str, Any]],
    ) -> list[str]:
        """Produces 6-8 tailored questions for the repository."""
        questions = [
            "Where is authentication and security implemented in this codebase?",
            "How does a request flow from the entry point to the database?",
            "What is the overall architecture and folder structure of this repository?",
            "How do I set up and run this project locally?",
            "What external packages and dependencies are used by this system?",
        ]
        if entry_points:
            questions.append(
                f"What happens during application startup in `{entry_points[0]['path']}`?"
            )

        top_files = sorted(
            [f for f, m in file_metrics.items() if m.get("pagerank", 0.0) > 0],
            key=lambda f: file_metrics[f].get("pagerank", 0.0),
            reverse=True,
        )
        if top_files:
            questions.append(
                f"What is the responsibility of `{top_files[0]}` and which modules import it?"
            )

        return questions[:8]
