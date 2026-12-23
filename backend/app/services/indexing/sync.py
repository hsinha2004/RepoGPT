"""
Incremental Synchronization and Deletion Services (§8.10, §11.16).

IncrementalSyncService diffs file content_hashes across commits, re-parsing,
re-chunking, and re-embedding only changed or added files while leveraging
EmbeddingCache. Rebuilds BM25 index and switches commit_sha atomically.

RepoDeletionService purges all MongoDB collections, vector stores, BM25 indices,
and filesystem snapshots for a deleted repository.
"""

import logging
import shutil
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.mongo import get_collection
from app.db.repositories.benchmarks import BenchmarkRepository
from app.db.repositories.chunks import ChunkRepository
from app.db.repositories.files import FileRepository
from app.db.repositories.graph import GraphRepository
from app.db.repositories.overview import OverviewRepository
from app.db.repositories.repos import RepositoryRepository
from app.db.repositories.symbols import SymbolRepository
from app.services.analysis.entry_points import EntryPointDetector
from app.services.analysis.reading_order import ReadingOrderGenerator
from app.services.analysis.tech_stack import TechStackDetector
from app.services.chunking.chunker import CodeChunker
from app.services.graph.analyzer import GraphAnalyzer
from app.services.graph.builder import GraphBuilder
from app.services.indexing.embeddings.cache import EmbeddingCache
from app.services.indexing.embeddings.factory import get_embedding_provider
from app.services.indexing.vector.factory import get_vector_store
from app.services.ingestion.archive import SafeArchiveExtractor
from app.services.ingestion.filter import IngestionFilter
from app.services.ingestion.github_fetcher import GitHubFetcher
from app.services.ingestion.stages import (
    cap_chunks,
    embed_chunks,
    file_sha256,
    go_module,
    index_signature,
    parse_redacted,
    read_redacted,
    readme_of,
    symbol_docs,
)
from app.services.keyword.bm25_index import BM25Index, get_bm25_manager
from app.services.parsing.models import ParsedFile
from app.services.parsing.registry import ParserRegistry
from app.services.redaction.redactor import SecretRedactor
from app.services.retrieval.embedding_model import repo_embedding_model

logger = logging.getLogger(__name__)

MAX_LISTED_CHANGES = 200


def list_changes(
    old_symbols: list[dict[str, Any]], new_symbols: list[dict[str, Any]], **paths: set[str]
) -> dict[str, Any]:
    """What a sync changed, as short lists: files, and functions or classes inside them."""

    def by_key(symbols: list[dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
        return {(s["path"], s["qualified_name"]): s for s in symbols}

    def short(s: dict[str, Any]) -> dict[str, Any]:
        return {"path": s["path"], "name": s["qualified_name"], "kind": s["kind"]}

    old, new = by_key(old_symbols), by_key(new_symbols)
    lists: dict[str, list[Any]] = {
        **{f"files_{kind}": sorted(p) for kind, p in paths.items()},
        "symbols_added": [short(new[k]) for k in sorted(new.keys() - old.keys())],
        "symbols_removed": [short(old[k]) for k in sorted(old.keys() - new.keys())],
        "signatures_changed": [
            {**short(new[k]), "before": old[k]["signature"], "after": new[k]["signature"]}
            for k in sorted(new.keys() & old.keys())
            if old[k]["signature"] != new[k]["signature"]
        ],
    }
    return {
        **{name: items[:MAX_LISTED_CHANGES] for name, items in lists.items()},
        "totals": {name: len(items) for name, items in lists.items()},
    }


async def delete_owned_children(
    parent_col: str, parent_query: dict[str, Any], child_col: str, child_key: str
) -> int:
    """Delete parent documents and the child documents that point at them by string id."""
    parents = get_collection(parent_col)
    ids = [str(d["_id"]) for d in await parents.find(parent_query, {"_id": 1}).to_list(None)]
    if ids:
        await get_collection(child_col).delete_many({child_key: {"$in": ids}})
    res = await parents.delete_many(parent_query)
    return int(res.deleted_count)


class RepoDeletionService:
    """Purges all persistent artifacts for a repository across Mongo, vectors, and disk (§11.16)."""

    def __init__(
        self,
        repo_repo: RepositoryRepository | None = None,
        file_repo: FileRepository | None = None,
        symbol_repo: SymbolRepository | None = None,
        chunk_repo: ChunkRepository | None = None,
    ) -> None:
        self.repo_repo = repo_repo or RepositoryRepository()
        self.file_repo = file_repo or FileRepository()
        self.symbol_repo = symbol_repo or SymbolRepository()
        self.chunk_repo = chunk_repo or ChunkRepository()
        self.settings = get_settings()

    async def clear_index(self, repo_id: str, repo_doc: dict[str, Any] | None) -> None:
        """Removes everything search uses: files, symbols, chunks, vectors and keyword index."""
        await self.chunk_repo.delete_for_repo(repo_id)
        await self.symbol_repo.delete_for_repo(repo_id)
        await self.file_repo.delete_for_repo(repo_id)
        try:
            get_vector_store(
                store_type=self.settings.VECTOR_STORE,
                repo_id=repo_id,
                model_slug=repo_embedding_model(repo_doc or {}, self.settings),
            ).drop()
        except Exception as e:
            logger.warning("Error dropping vector store for %s: %s", repo_id, e)
        try:
            get_bm25_manager().delete_index(repo_id)
        except Exception as e:
            logger.warning("Error purging BM25 indexes for %s: %s", repo_id, e)

    async def delete_repository_data(
        self, repo_id: str, repo_doc: dict[str, Any] | None = None
    ) -> None:
        """Completely purges all data belonging to repo_id.

        repo_doc: the repository as it was, when its document is already gone.
        """
        logger.info("Purging repository data for repo_id=%s", repo_id)
        repo_doc = await self.repo_repo.get_by_id(repo_id) or repo_doc

        # The repository goes first: a running import checks for it and stops.
        await self.repo_repo.delete_repository(repo_id)
        await self.clear_index(repo_id, repo_doc)

        # Everything else derived from the repository, including chats that quote its code.
        try:
            await delete_owned_children(
                "conversations",
                # Answers over several repositories quote this one's code too.
                {"$or": [{"repo_id": repo_id}, {"extra_repo_ids": repo_id}]},
                "messages",
                "conversation_id",
            )
            await delete_owned_children("eval_runs", {"repo_id": repo_id}, "eval_results", "run_id")
            await BenchmarkRepository().delete_for_repo(repo_id)
        except Exception as e:
            logger.warning("Error deleting chats/eval runs for repo %s: %s", repo_id, e)
        for col_name in [
            "jobs",
            "repo_overviews",
            "graph_edges",
            "reviews",
            "repo_members",
            "skipped_files",
        ]:
            try:
                col = get_collection(col_name)
                await col.delete_many({"repo_id": repo_id})
            except Exception as e:
                logger.warning("Error deleting %s for repo %s: %s", col_name, repo_id, e)

        # Filesystem artifacts: snapshots, indexes, and uploads
        snapshots_dir = Path(self.settings.DATA_DIR) / "snapshots" / repo_id
        if snapshots_dir.exists():
            shutil.rmtree(snapshots_dir, ignore_errors=True)

        indexes_dir = Path(self.settings.DATA_DIR) / "indexes" / repo_id
        if indexes_dir.exists():
            shutil.rmtree(indexes_dir, ignore_errors=True)

        logger.info("Successfully purged all repository data for repo_id=%s", repo_id)


class IncrementalSyncService:
    """
    Performs incremental repository synchronization (§8.10).
    Diffs file content_hashes against the new snapshot, re-parsing and re-embedding
    only added/changed files, removing stale vectors/symbols/chunks, and updating BM25.
    """

    def __init__(
        self,
        repo_repo: RepositoryRepository | None = None,
        file_repo: FileRepository | None = None,
        symbol_repo: SymbolRepository | None = None,
        chunk_repo: ChunkRepository | None = None,
    ) -> None:
        self.repo_repo = repo_repo or RepositoryRepository()
        self.file_repo = file_repo or FileRepository()
        self.symbol_repo = symbol_repo or SymbolRepository()
        self.chunk_repo = chunk_repo or ChunkRepository()
        self.settings = get_settings()

    async def sync_repository(
        self,
        repo_id: str,
        new_ref: str | None = None,
        archive_path: str | None = None,
        github_pat: str | None = None,
    ) -> dict[str, Any]:
        """
        Synchronizes repository with a new commit ref or archive.
        Returns summary of changes: status, commit_sha, added, changed, removed file counts.
        """
        repo = await self.repo_repo.get_by_id(repo_id)
        if not repo:
            raise AppError(f"Repository {repo_id} not found", code="REPO_NOT_FOUND")

        old_commit_sha = repo.get("commit_sha")
        source = repo.get("source", {})
        source_type = source.get("type", "github")
        temp_archive_path: str | None = archive_path
        new_commit_sha: str = ""
        # Changed ignore patterns or an upgraded index format need a sync even on the same commit.
        signature = index_signature(repo)
        same_index = repo.get("indexed_with") == signature
        redo_all = (repo.get("indexed_with") or {}).get("version") != signature["version"]
        snapshots = Path(self.settings.DATA_DIR) / "snapshots" / repo_id

        # 1. Fetch / determine new commit SHA
        if source_type == "github":
            owner = source.get("owner", "")
            # Repositories store the GitHub name under "name" (older documents used "repo").
            repo_name = source.get("name") or source.get("repo", "")
            target_ref = new_ref or source.get("ref") or "HEAD"
            fetcher = GitHubFetcher(pat=github_pat)
            if fetcher.using_server_token:
                # Refuses a repository that has become private since it was imported.
                await fetcher.fetch_repo_metadata(owner, repo_name)

            new_commit_sha = await fetcher.resolve_commit_sha(owner, repo_name, target_ref)
            if old_commit_sha and new_commit_sha == old_commit_sha and same_index:
                return {
                    "status": "unchanged",
                    "commit_sha": new_commit_sha,
                    "message": "Repository is already up to date.",
                    "added_files": 0,
                    "changed_files": 0,
                    "removed_files": 0,
                }

            # Download new archive
            if not (snapshots / new_commit_sha).is_dir():
                tarball_dir = Path(self.settings.DATA_DIR) / "uploads" / "tmp"
                tarball_dir.mkdir(parents=True, exist_ok=True)
                temp_archive_path = str(tarball_dir / f"{repo_id}_{new_commit_sha}.tar.gz")
                await fetcher.download_tarball(owner, repo_name, new_commit_sha, temp_archive_path)

        elif source_type == "upload":
            if not temp_archive_path or not Path(temp_archive_path).exists():
                raise AppError("Archive path not found for sync", code="FILE_NOT_FOUND")
            new_commit_sha = f"upload_{file_sha256(temp_archive_path)[:16]}"
            if old_commit_sha and new_commit_sha == old_commit_sha and same_index:
                return {
                    "status": "unchanged",
                    "commit_sha": new_commit_sha,
                    "message": "Archive content is identical to current snapshot.",
                    "added_files": 0,
                    "changed_files": 0,
                    "removed_files": 0,
                }
        else:
            new_commit_sha = new_ref or "sync_snapshot"

        # 2. Extract new snapshot
        new_snapshot_dir = snapshots / new_commit_sha
        extractor = SafeArchiveExtractor()
        if temp_archive_path:
            if temp_archive_path.endswith((".tar.gz", ".tar")) or source_type == "github":
                extractor.extract_tar(temp_archive_path, str(new_snapshot_dir), strip_root_dir=True)
            else:
                extractor.extract_zip(temp_archive_path, str(new_snapshot_dir), strip_root_dir=True)
            if source_type == "github":
                Path(temp_archive_path).unlink(missing_ok=True)

        # 3. Filter files in new snapshot
        extra_ignores = repo.get("settings", {}).get("extra_ignore_patterns", [])
        file_filter = IngestionFilter(str(new_snapshot_dir), extra_ignore_patterns=extra_ignores)
        new_valid_files, new_skipped_files = file_filter.scan_and_filter()

        # 4. Diff against existing files in MongoDB
        old_files = await self.file_repo.list_files(repo_id, limit=20000)
        old_files_by_path = {f["path"]: f for f in old_files}
        new_files_by_path = {f["path"]: f for f in new_valid_files}

        added_paths = set(new_files_by_path.keys()) - set(old_files_by_path.keys())
        removed_paths = set(old_files_by_path.keys()) - set(new_files_by_path.keys())
        changed_paths = {
            p
            for p in (set(old_files_by_path.keys()) & set(new_files_by_path.keys()))
            if redo_all
            or old_files_by_path[p].get("content_hash") != new_files_by_path[p].get("content_hash")
        }

        logger.info(
            "Sync diff for repo %s: %d added, %d changed, %d removed",
            repo_id,
            len(added_paths),
            len(changed_paths),
            len(removed_paths),
        )

        # Setup embedding provider and vector store
        embed_cfg = repo.get("embedding", {})
        provider_name = embed_cfg.get("provider", self.settings.EMBEDDING_PROVIDER)
        model_name = embed_cfg.get("model", self.settings.EMBEDDING_MODEL)
        provider = get_embedding_provider(provider_name, model=model_name)
        vector_store = get_vector_store(
            store_type=self.settings.VECTOR_STORE,
            repo_id=repo_id,
            model_slug=provider.model,
        )
        cache = EmbeddingCache()

        # With redo_all every file is "changed"; people only want to see the real changes.
        edited_paths = {
            p
            for p in changed_paths
            if old_files_by_path[p].get("content_hash") != new_files_by_path[p].get("content_hash")
        }
        old_symbols = await self.symbol_repo.list_for_files(
            repo_id, list(removed_paths | edited_paths)
        )

        # 5. Delete stale symbols, chunks, files, and vectors for removed or changed files
        paths_to_delete = list(removed_paths | changed_paths)
        if paths_to_delete:
            old_chunks = await self.chunk_repo.get_chunks_for_files(repo_id, paths_to_delete)
            old_chunk_ids = [str(c["_id"]) for c in old_chunks]
            if old_chunk_ids:
                vector_store.delete(old_chunk_ids)
            await self.chunk_repo.delete_by_files(repo_id, paths_to_delete)
            await self.symbol_repo.delete_by_files(repo_id, paths_to_delete)
        old_summaries = await self.chunk_repo.list_for_repo(
            repo_id, chunk_type="dir_summary", limit=self.settings.MAX_FILES
        )
        if old_summaries:
            vector_store.delete([str(c["_id"]) for c in old_summaries])
            await self.chunk_repo.delete_by_ids([str(c["_id"]) for c in old_summaries])

        if removed_paths:
            await self.file_repo.delete_by_paths(repo_id, list(removed_paths))

        # 6. Parse, redact, and chunk added and changed files
        paths_to_process = list(added_paths | changed_paths)
        parser_registry = ParserRegistry()
        redactor = SecretRedactor()
        chunker = CodeChunker()

        # Secrets are hidden while reading; the graph, the overview and search only see these texts.
        texts: dict[str, str] = {}
        for p, file_doc in new_files_by_path.items():
            texts[p], file_doc["redaction_count"] = read_redacted(
                str(new_snapshot_dir), p, redactor
            )

        new_symbols_to_upsert: list[dict[str, Any]] = []
        new_chunks_to_upsert: list[dict[str, Any]] = []
        updated_files_to_upsert: list[dict[str, Any]] = []

        for p in paths_to_process:
            file_doc = new_files_by_path[p]
            file_doc["commit_sha"] = new_commit_sha
            parsed = parse_redacted(file_doc, texts[p], parser_registry)
            new_chunks_to_upsert.extend(
                chunker.chunk_file(
                    parsed_file=parsed,
                    redacted_source=texts[p],
                    repo_id=repo_id,
                    commit_sha=new_commit_sha,
                )
            )
            new_symbols_to_upsert.extend(symbol_docs(parsed, repo_id))
            updated_files_to_upsert.append(file_doc)

        # Folder summaries list every file of a folder, so unchanged files are needed too.
        new_chunks_to_upsert.extend(
            chunker.build_directory_summaries(
                [
                    ParsedFile(
                        path=p,
                        language=f.get("language", "generic"),
                        card=f.get("card") or old_files_by_path.get(p, {}).get("card", ""),
                    )
                    for p, f in new_files_by_path.items()
                ],
                repo_id=repo_id,
                commit_sha=new_commit_sha,
            )
        )
        kept = await self.chunk_repo.count_for_repo(repo_id)
        new_chunks_to_upsert, too_many = cap_chunks(
            new_chunks_to_upsert, self.settings.MAX_CHUNKS_PER_REPO - kept
        )

        if new_symbols_to_upsert:
            await self.symbol_repo.bulk_upsert_symbols(repo_id, new_symbols_to_upsert)
        if new_chunks_to_upsert:
            await self.chunk_repo.bulk_upsert_chunks(repo_id, new_chunks_to_upsert)

        # 7. Only text that is not in the embedding cache is embedded
        ids, vectors, metas = await embed_chunks(provider, cache, new_chunks_to_upsert)
        vector_store.upsert(ids=ids, vectors=vectors, metadatas=metas)

        # File docs carry the new content hashes, so they are written only once the chunks and
        # vectors are stored. If anything above fails, these files still look changed and the
        # next sync redoes them instead of leaving them out of the index.
        if updated_files_to_upsert:
            await self.file_repo.upsert_files(repo_id, updated_files_to_upsert)

        # 8. Rebuild BM25 index across all current chunks
        all_chunks = await self.chunk_repo.get_all_chunks(repo_id)
        bm25_manager = get_bm25_manager()
        new_bm25_dir = bm25_manager.get_index_dir(repo_id, new_commit_sha)
        new_index = BM25Index.build(all_chunks, new_bm25_dir)
        bm25_manager.put_index(repo_id, new_commit_sha, new_index)

        # 8b. Rebuild dependency graph edges, file metrics, and overview
        all_current_files = [
            {**f, "content": texts.get(f["path"], "")}
            for f in await self.file_repo.list_files(repo_id, limit=20000)
        ]
        all_current_symbols = await self.symbol_repo.list_for_repo(repo_id, limit=100_000)
        symbols_by_file: dict[str, list[dict[str, Any]]] = {}
        for sym_doc in all_current_symbols:
            symbols_by_file.setdefault(sym_doc.get("path", ""), []).append(sym_doc)

        edges = GraphBuilder().build_edges(
            all_current_files, symbols_by_file=symbols_by_file, go_module=go_module(texts)
        )
        graph_repo = GraphRepository()
        await graph_repo.delete_for_repo(repo_id)
        if edges:
            await graph_repo.bulk_upsert_edges(repo_id, edges)

        all_paths = [f["path"] for f in all_current_files]
        analyzer = GraphAnalyzer(edges, all_paths)
        file_metrics = analyzer.compute_file_metrics()
        await self.file_repo.bulk_update_metrics(repo_id, file_metrics)

        # Re-generate overview
        languages: dict[str, int] = {}
        for f in new_valid_files:
            lang = f.get("language", "generic")
            languages[lang] = languages.get(lang, 0) + f.get("loc", 0)
        tech_stack = TechStackDetector().detect(all_current_files, languages)
        entry_points = EntryPointDetector().detect(all_current_files)
        reading_order = ReadingOrderGenerator().generate(
            all_paths, entry_points, file_metrics, edges
        )

        top_files = sorted(
            all_current_files,
            key=lambda f: file_metrics.get(f.get("path", ""), {}).get("pagerank", 0.0),
            reverse=True,
        )
        from app.services.analysis.overview import OverviewService
        from app.services.llm.factory import get_llm_provider

        overview_data = await OverviewService(get_llm_provider()).generate_overview(
            repo_name=repo.get("display_name") or repo.get("name") or "Repository",
            commit_sha=new_commit_sha,
            readme_text=readme_of(texts),
            tech_stack=tech_stack,
            entry_points=entry_points,
            reading_order=reading_order,
            file_metrics=file_metrics,
            top_files=top_files[:15],
        )
        await OverviewRepository().upsert(repo_id, new_commit_sha, overview_data)

        # 9. Atomically switch repository commit_sha & status
        await self.file_repo.replace_skipped_files(repo_id, new_skipped_files)
        await self.repo_repo.update_stats(
            repo_id,
            {
                "files_total": len(new_valid_files) + len(new_skipped_files),
                "files_indexed": len(new_valid_files),
                "files_skipped": len(new_skipped_files),
                "loc": sum(languages.values()),
                "symbols": len(all_current_symbols),
                "chunks": len(all_chunks),
                "languages": languages,
                "redactions": sum(f.get("redaction_count", 0) for f in new_valid_files),
            },
        )
        await self.repo_repo.update_status(
            repo_id,
            status="ready",
            status_message=f"Synced successfully to commit {new_commit_sha[:7]}",
            commit_sha=new_commit_sha,
            indexed_model=provider.model,
            indexed_with=signature,
        )

        # 10. Clean up old snapshot and old BM25 index
        if old_commit_sha and old_commit_sha != new_commit_sha:
            old_snapshot_path = (
                Path(self.settings.DATA_DIR) / "snapshots" / repo_id / old_commit_sha
            )
            if old_snapshot_path.exists():
                shutil.rmtree(old_snapshot_path, ignore_errors=True)
            bm25_manager.delete_index(repo_id, old_commit_sha)

        changes = list_changes(
            old_symbols,
            [s for s in new_symbols_to_upsert if s["path"] in added_paths | edited_paths],
            added=added_paths,
            changed=edited_paths,
            removed=removed_paths,
        )
        return {
            "status": "synced",
            "changes": {"from_commit": old_commit_sha, "to_commit": new_commit_sha, **changes}
            if any(changes["totals"].values())
            else None,
            "commit_sha": new_commit_sha,
            "message": too_many
            or f"Successfully synced {len(paths_to_process)} changed/added files.",
            "added_files": len(added_paths),
            "changed_files": len(changed_paths),
            "removed_files": len(removed_paths),
            "total_files": len(new_valid_files),
        }
