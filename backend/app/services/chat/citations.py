from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel

CITATION_REGEX = re.compile(r"\[S(\d+)\]")


class ValidCitation(BaseModel):
    source_id: str
    path: str
    start_line: int
    end_line: int
    symbol: str | None = None


class CitationVerificationResult(BaseModel):
    valid: list[ValidCitation]
    removed: list[str]
    cleaned_text: str
    total_found: int
    linked: list[str] = []  # source IDs added because the answer named their file without a tag


def link_named_files(text: str, sources_map: dict[str, dict[str, Any]]) -> tuple[str, list[str]]:
    """Adds [S#] after the first mention of a retrieved file that the answer names but never cites.

    Small models often write "it is in `backend/tests/test_auth.py`" and forget the tag. The link is
    safe because the file is one of the retrieved sources. A bare file name counts only when it is
    unique among the sources and has an extension.
    """
    cited = {f"S{n}" for n in CITATION_REGEX.findall(text)}
    first_sid_for_path: dict[str, str] = {}
    for sid, meta in sources_map.items():
        path = str(meta.get("path") or "")
        if path:
            first_sid_for_path.setdefault(path, sid)
    cited_paths = {str(sources_map[s].get("path") or "") for s in cited if s in sources_map}

    basenames: dict[str, list[str]] = {}
    for path in first_sid_for_path:
        basenames.setdefault(path.rsplit("/", 1)[-1], []).append(path)

    linked: list[str] = []
    for path, sid in first_sid_for_path.items():
        if path in cited_paths:
            continue
        names = [path]
        base = path.rsplit("/", 1)[-1]
        if base != path and "." in base and len(basenames[base]) == 1:
            names.append(base)
        for name in names:
            # Not part of a longer path or word; an optional closing backtick is kept before the tag.
            m = re.search(rf"(?<![\w/.-]){re.escape(name)}(?![\w/-]|\.\w)`?", text)
            if m:
                text = f"{text[: m.end()]} [{sid}]{text[m.end() :]}"
                linked.append(sid)
                break
    return text, linked


def verify_and_clean_citations(
    text: str,
    sources_map: dict[str, dict[str, Any]],
    link_files: bool = False,
) -> CitationVerificationResult:
    """Extracts [S#] citations from text, validates against sources, and removes invalid ones (§9.5).

    Args:
        text: The generated answer text.
        sources_map: Mapping from source ID (e.g. "S1", "S2") to source metadata dict.
        link_files: Also cite retrieved files the answer names without a tag (see link_named_files).
    """
    linked: list[str] = []
    if link_files:
        text, linked = link_named_files(text, sources_map)
    found_matches = CITATION_REGEX.findall(text)
    total_found = len(found_matches)

    valid_citations: list[ValidCitation] = []
    seen_valid_ids: set[str] = set()
    removed_ids: set[str] = set()

    for num_str in found_matches:
        s_id = f"S{num_str}"
        if s_id in sources_map:
            if s_id not in seen_valid_ids:
                seen_valid_ids.add(s_id)
                meta = sources_map[s_id]
                valid_citations.append(
                    ValidCitation(
                        source_id=s_id,
                        path=meta.get("path", ""),
                        start_line=meta.get("start_line", 1),
                        end_line=meta.get("end_line", 1),
                        symbol=meta.get("symbol_name") or meta.get("symbol"),
                    )
                )
        else:
            removed_ids.add(s_id)

    # Clean invalid citations from text
    def replace_citation(match: re.Match[str]) -> str:
        s_id = f"S{match.group(1)}"
        if s_id in removed_ids:
            return ""
        return match.group(0)

    cleaned_text = CITATION_REGEX.sub(replace_citation, text)
    # Clean up any empty double spaces left by removed citations
    cleaned_text = re.sub(r" +([.,;!?])", r"\1", cleaned_text)

    return CitationVerificationResult(
        valid=valid_citations,
        removed=sorted(removed_ids),
        cleaned_text=cleaned_text,
        total_found=total_found,
        linked=linked,
    )
