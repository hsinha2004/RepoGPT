"""Export (question, right code, wrong-but-similar code) triples for fine-tuning search models.

Run inside the api container, then copy the files out (see training/README.md):

    python -m app.scripts.export_training_pairs --out /data/training-data
    python -m app.scripts.export_training_pairs --repo-ids <id> <id> --llm-questions 300

Questions come from each function or class: its docstring's first sentence, its name in plain
words, and optionally a question written by the configured LLM. Hard negatives are the top
keyword (BM25) hits for that question that are not the right chunk. Repositories used by the
benchmarks are skipped by default so training never sees the test questions' code.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import structlog

from app.db import mongo
from app.db.repositories.chunks import ChunkRepository
from app.db.repositories.symbols import SymbolRepository
from app.services.keyword.bm25_index import BM25Index

logger = structlog.get_logger(__name__)

# Benchmark repositories (eval/benchmarks): TaskFlow and psf/requests stay out of training.
BENCHMARK_NAMES = ("taskflow", "sample-repo", "sample_repo", "requests")
MAX_TEXT_CHARS = 1500
NEGATIVES_PER_QUERY = 3


def split_identifier(name: str) -> str:
    """``create_access_token`` / ``CreateAccessToken`` / ``createAccessToken`` -> "create access token"."""
    leaf = name.split(".")[-1]
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", leaf)
    spaced = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", spaced)
    return " ".join(w.lower() for w in re.split(r"[_\W]+", spaced) if w)


def first_sentence(docstring: str | None) -> str:
    """First sentence of a docstring, or "" when it is missing or too short to be a question."""
    if not docstring:
        return ""
    text = " ".join(docstring.strip().split())
    sentence = re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0].strip()
    return sentence if len(sentence.split()) >= 4 else ""


def queries_for(symbol: dict[str, Any]) -> list[str]:
    """Search questions a developer could type to find this symbol."""
    queries = []
    doc = first_sentence(symbol.get("docstring"))
    if doc:
        queries.append(doc)
    words = split_identifier(symbol.get("name") or "")
    if len(words.split()) >= 2:
        kind = (symbol.get("kind") or "code").replace("_", " ")
        queries.append(f"where is the {kind} that does {words}")
    return queries


def is_dev(chunk_id: str, dev_fraction: float = 0.1) -> bool:
    """Stable 90/10 split by chunk, so a chunk is never in both train and dev."""
    return int(hashlib.sha256(chunk_id.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF < dev_fraction


def chunk_text(chunk: dict[str, Any]) -> str:
    return (chunk.get("embed_text") or chunk.get("text") or "")[:MAX_TEXT_CHARS]


def build_examples(
    chunks: list[dict[str, Any]],
    symbols: list[dict[str, Any]],
    search: Callable[[str], list[str]],
    extra_queries: dict[str, list[str]] | None = None,
) -> list[dict[str, Any]]:
    """One example per (question, chunk). ``search`` returns chunk ids ranked by BM25."""
    by_symbol = {(c.get("path"), c.get("symbol_name")): c for c in chunks if c.get("symbol_name")}
    by_id = {str(c["_id"]): c for c in chunks}
    examples: list[dict[str, Any]] = []
    for sym in symbols:
        chunk = by_symbol.get((sym.get("path"), sym.get("name")))
        if chunk is None:
            continue
        cid = str(chunk["_id"])
        for query in queries_for(sym) + (extra_queries or {}).get(cid, []):
            negatives = [chunk_text(by_id[n]) for n in search(query) if n != cid and n in by_id][
                :NEGATIVES_PER_QUERY
            ]
            if not negatives:
                continue
            examples.append(
                {
                    "query": query,
                    "positive": chunk_text(chunk),
                    "negatives": negatives,
                    "chunk_id": cid,
                    "path": chunk.get("path"),
                }
            )
    return examples


async def llm_questions(chunks: list[dict[str, Any]], limit: int) -> dict[str, list[str]]:
    """Ask the configured LLM for one natural developer question per chunk (first ``limit``)."""
    from app.core.config import get_settings
    from app.services.llm.base import ChatMessage
    from app.services.llm.factory import get_llm_provider, resolve_model_name

    llm = get_llm_provider()
    model = resolve_model_name(get_settings(), fast=True)
    out: dict[str, list[str]] = {}
    for chunk in [c for c in chunks if c.get("symbol_name")][:limit]:
        try:
            res = await llm.complete(
                [
                    ChatMessage(
                        role="system",
                        content="Write ONE short question (under 15 words) a developer new to this "
                        "codebase might ask that the code below answers. Do not name the function. "
                        "Reply with the question only.",
                    ),
                    ChatMessage(role="user", content=chunk_text(chunk)),
                ],
                model=model,
                max_tokens=40,
                temperature=0.3,
            )
        except Exception as e:  # keep going: template questions still exist
            logger.warning("llm_question_failed", error=str(e))
            continue
        q = res.text.strip().strip('"').splitlines()[0] if res.text.strip() else ""
        if 3 <= len(q.split()) <= 25:
            out[str(chunk["_id"])] = [q]
    return out


async def export(repo_ids: list[str] | None, out_dir: Path, llm_limit: int) -> dict[str, int]:
    await mongo.init_mongo()
    repos_col = mongo.get_collection("repositories")
    query: dict[str, Any] = {"status": "ready"}
    repos = await repos_col.find(query).to_list(None)
    if repo_ids:
        repos = [r for r in repos if str(r["_id"]) in set(repo_ids)]
    else:
        repos = [
            r
            for r in repos
            if not any(b in (r.get("display_name") or "").lower() for b in BENCHMARK_NAMES)
        ]
    chunk_repo, symbol_repo = ChunkRepository(), SymbolRepository()
    train: list[dict[str, Any]] = []
    dev: list[dict[str, Any]] = []
    for repo in repos:
        rid = str(repo["_id"])
        chunks = await chunk_repo.get_all_chunks(rid)
        symbols = await symbol_repo.list_for_repo(rid, limit=100_000)
        if not chunks or not symbols:
            continue
        with tempfile.TemporaryDirectory() as tmp:
            index = BM25Index.build(chunks, tmp)

            def search(q: str, index: BM25Index = index) -> list[str]:
                return [m.chunk_id for m in index.search(q, k=NEGATIVES_PER_QUERY + 3)]

            extra = await llm_questions(chunks, llm_limit) if llm_limit else {}
            examples = build_examples(chunks, symbols, search, extra)
        for ex in examples:
            (dev if is_dev(ex["chunk_id"]) else train).append(ex)
        logger.info("exported_repo", repo=repo.get("display_name"), examples=len(examples))

    out_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in (("train.jsonl", train), ("dev.jsonl", dev)):
        with open(out_dir / name, "w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return {"repos": len(repos), "train": len(train), "dev": len(dev)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--repo-ids", nargs="*", help="Repositories to use (default: all ready, minus benchmarks)"
    )
    parser.add_argument("--out", help="Output folder (default: DATA_DIR/training-data)")
    parser.add_argument(
        "--llm-questions", type=int, default=0, help="LLM-written questions per repo"
    )
    args = parser.parse_args()
    from app.core.config import get_settings

    # Not /tmp: a shared, world-writable folder (Bandit B108).
    out = Path(args.out) if args.out else Path(get_settings().DATA_DIR) / "training-data"
    summary = asyncio.run(export(args.repo_ids, out, args.llm_questions))
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
