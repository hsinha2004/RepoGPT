from __future__ import annotations

from html import escape

import tiktoken

from app.schemas.retrieval import RetrievedChunk

_encoder = tiktoken.get_encoding("cl100k_base")

# Text we wrote about the code (summaries, file cards), not lines copied from a file.
SUMMARY_TYPES = {"file_card", "module_header", "class_skeleton", "dir_summary", "overview"}


def count_tokens(text: str) -> int:
    return len(_encoder.encode(text, disallowed_special=()))


def format_chunk_lines(start_line: int, text: str) -> str:
    """Formats chunk text with original line numbers: '12 | code'."""
    lines = text.split("\n")
    formatted_lines: list[str] = []
    for offset, line in enumerate(lines):
        line_num = start_line + offset
        formatted_lines.append(f"{line_num} | {line}")
    return "\n".join(formatted_lines)


class ContextBuilder:
    def __init__(
        self,
        max_tokens: int = 6000,
        max_chunks: int = 8,
        max_per_file: int = 3,
    ) -> None:
        self.max_tokens = max_tokens
        self.max_chunks = max_chunks
        self.max_per_file = max_per_file

    def build_context(
        self,
        candidates: list[RetrievedChunk],
        repo_names: dict[str, str] | None = None,
        few_files: bool = False,
        reserve: int = 0,
    ) -> tuple[str, list[RetrievedChunk]]:
        """Deduplicates, caps per file, packs into token/chunk budget, and formats XML context.

        ``repo_names`` (id -> name) labels each source when several repositories were searched.
        ``few_files`` lifts the cap per file: the user asked about one or two files only.
        ``reserve`` keeps this many tokens free for text that is added afterwards.
        Returns (formatted_xml_string, selected_chunks).
        """
        if not candidates:
            return "<sources>\n</sources>", []

        selected: list[RetrievedChunk] = []
        file_counts: dict[tuple[str, str], int] = {}
        file_ranges: dict[tuple[str, str], list[tuple[int, int]]] = {}

        for chunk in candidates:
            if len(selected) >= self.max_chunks:
                break

            path = (chunk.repo_id, chunk.path)
            cur_count = file_counts.get(path, 0)
            if cur_count >= self.max_per_file and not few_files:
                continue

            # Check overlap with existing selected chunks from this file
            ranges = file_ranges.get(path, [])
            c_start = chunk.start_line
            c_end = chunk.end_line

            # If heavily overlapping (> 70% overlap with an existing range), skip
            overlaps = False
            is_summary = chunk.chunk_type in SUMMARY_TYPES
            # A summary "covers" its whole file but shows none of its code, so it hides nothing.
            for r_start, r_end in [] if is_summary else ranges:
                overlap_start = max(c_start, r_start)
                overlap_end = min(c_end, r_end)
                if overlap_end >= overlap_start:
                    overlap_len = overlap_end - overlap_start + 1
                    chunk_len = max(1, c_end - c_start + 1)
                    if overlap_len / chunk_len >= 0.7:
                        overlaps = True
                        break

            if overlaps:
                continue

            # Accept chunk
            selected.append(chunk)
            file_counts[path] = cur_count + 1
            if not is_summary:
                file_ranges.setdefault(path, []).append((c_start, c_end))

        # Format sources with S1..Sn IDs
        source_blocks: list[str] = []
        final_selected: list[RetrievedChunk] = []
        total_tokens = count_tokens("<sources>\n</sources>\n")

        for chunk in selected:
            source_id = f"S{len(final_selected) + 1}"
            lines_attr = f"{chunk.start_line}-{chunk.end_line}"
            symbol_attr = f' symbol="{chunk.symbol_name}"' if chunk.symbol_name else ""
            lang_attr = f' language="{chunk.language}"' if chunk.language else ""

            repo_attr = f' repo="{escape(repo_names[chunk.repo_id])}"' if repo_names else ""

            # Line numbers only where the text really is those lines of the file.
            body = (
                chunk.text
                if chunk.chunk_type in SUMMARY_TYPES
                else format_chunk_lines(chunk.start_line, chunk.text)
            )
            # Escape </source> in repository content
            safe_body = body.replace("</source>", "<\\/source>")

            block = (
                f'<source id="{source_id}" path="{chunk.path}" lines="{lines_attr}"'
                f"{symbol_attr}{lang_attr}{repo_attr}>\n"
                f"{safe_body}\n"
                f"</source>"
            )

            block_tokens = count_tokens(block)
            if total_tokens + block_tokens > self.max_tokens - reserve and final_selected:
                # Does not fit; a shorter one further down may.
                continue

            total_tokens += block_tokens
            source_blocks.append(block)
            final_selected.append(chunk)

        if not source_blocks:
            xml_text = "<sources>\n</sources>"
        else:
            joined = "\n".join(source_blocks)
            xml_text = f"<sources>\n{joined}\n</sources>"

        return xml_text, final_selected
