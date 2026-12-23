"""Steps shared by the first import and by sync, so both treat a file the same way."""

from __future__ import annotations

import hashlib
import os
from collections.abc import Awaitable, Callable
from typing import Any

from app.services.indexing.embeddings.base import EmbeddingProvider
from app.services.indexing.embeddings.cache import EmbeddingCache
from app.services.parsing.models import ParsedFile
from app.services.parsing.registry import ParserRegistry
from app.services.redaction.redactor import SecretRedactor, parser_safe

# Raise this when an upgrade changes what is stored: the next sync then redoes every file, even
# when the commit is the same.
INDEX_VERSION = 2


def index_signature(repo: dict[str, Any]) -> dict[str, Any]:
    """What the stored index depends on besides the commit; saved with it as ``indexed_with``."""
    patterns = (repo.get("settings") or {}).get("extra_ignore_patterns") or []
    return {"version": INDEX_VERSION, "ignore_patterns": list(patterns)}


def file_sha256(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read_redacted(snapshot_dir: str, path: str, redactor: SecretRedactor) -> tuple[str, int]:
    """Text of a stored file without its secrets, and how many were hidden."""
    try:
        with open(os.path.join(snapshot_dir, path), encoding="utf-8", errors="replace") as f:
            result = redactor.redact(f.read())
    except OSError:
        return "", 0
    return result.redacted_text, result.redaction_count


def parse_redacted(file_doc: dict[str, Any], text: str, registry: ParserRegistry) -> ParsedFile:
    """Parse redacted text and store what was found on the file document.

    Names, signatures, docstrings and file cards all come from this, so parsing the original
    text would copy secrets into the search index and the AI prompts.
    """
    parsed = registry.parse_file(parser_safe(text), file_doc["path"], file_doc.get("language"))
    file_doc["symbols_count"] = len(parsed.symbols)
    file_doc["imports"] = parsed.imports
    file_doc["card"] = parsed.card
    file_doc["is_entry_point"] = len(parsed.entry_point_hints) > 0
    return parsed


def symbol_docs(parsed: ParsedFile, repo_id: str) -> list[dict[str, Any]]:
    """Call after chunking: that is when each symbol learns its chunk ids."""
    return [s.to_dict(repo_id=repo_id, path=parsed.path) for s in parsed.symbols]


def go_module(texts: dict[str, str]) -> str:
    """Module name from the root go.mod, or ""."""
    for line in texts.get("go.mod", "").splitlines():
        if line.strip().startswith("module "):
            return line.split(maxsplit=1)[1].strip()
    return ""


def readme_of(texts: dict[str, str]) -> str:
    return next(
        (t for p, t in texts.items() if p.lower() in ("readme.md", "readme", "readme.txt")), ""
    )


def cap_chunks(chunks: list[dict[str, Any]], room: int) -> tuple[list[dict[str, Any]], str | None]:
    """At most ``room`` chunks, summaries first, and a warning when some were left out."""
    if len(chunks) <= room:
        return chunks, None
    summaries = ("dir_summary", "file_card")
    ordered = sorted(chunks, key=lambda c: c.get("chunk_type") not in summaries)
    return ordered[: max(0, room)], (
        f"This repository is very large: {len(chunks) - max(0, room)} of {len(chunks)} pieces of "
        "code were left out of search. Add ignore patterns for folders you don't need."
    )


async def embed_chunks(
    provider: EmbeddingProvider,
    cache: EmbeddingCache,
    chunks: list[dict[str, Any]],
    on_batch: Callable[[int], Awaitable[None]] | None = None,
) -> tuple[list[str], list[list[float]], list[dict[str, Any]]]:
    """Ids, vectors and metadata for the vector store; only text not in the cache is embedded.

    ``on_batch`` gets the number of chunks done so far, before every batch.
    """
    cached = await cache.get_cached_embeddings(provider.model, [c["content_hash"] for c in chunks])
    vectors = [cached.get(c["content_hash"]) for c in chunks]
    missing = [i for i, vec in enumerate(vectors) if vec is None]
    size = provider.batch_size or 32
    for start in range(0, len(missing), size):
        if on_batch:
            await on_batch(len(chunks) - len(missing) + start)
        batch = missing[start : start + size]
        embedded = provider.embed_documents(
            [chunks[i].get("embed_text") or chunks[i].get("text", "") for i in batch]
        )
        for i, vec in zip(batch, embedded, strict=True):
            vectors[i] = vec
        await cache.save_embeddings(
            provider.model,
            [(chunks[i]["content_hash"], vec) for i, vec in zip(batch, embedded, strict=True)],
        )

    metas = [
        {
            "path": c.get("path", ""),
            "chunk_type": c.get("chunk_type", ""),
            "start_line": c.get("start_line", 1),
            "end_line": c.get("end_line", 1),
        }
        for c in chunks
    ]
    return [str(c["_id"]) for c in chunks], [v for v in vectors if v is not None], metas
