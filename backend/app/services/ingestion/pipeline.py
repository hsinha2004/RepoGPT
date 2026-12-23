"""
Ingestion pipeline orchestrator (§8.11).
Coordinates stages: fetching (10) -> extracting (5) -> filtering (5) -> [parsing -> redacting -> chunking -> embedding -> indexing -> graph -> overview].
Emits progress events over Redis pub/sub 'job:{job_id}' and persists to Mongo.
"""

import json
import os
import shutil
from pathlib import Path
from typing import Any

import structlog

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.mongo import get_database
from app.db.redis import get_redis_client
from app.db.repositories.chunks import ChunkRepository
from app.db.repositories.files import FileRepository
from app.db.repositories.graph import GraphRepository
from app.db.repositories.jobs import JobRepository
from app.db.repositories.overview import OverviewRepository
from app.db.repositories.repos import RepositoryRepository
from app.db.repositories.symbols import SymbolRepository
from app.services.analysis.entry_points import EntryPointDetector
from app.services.analysis.overview import OverviewService
from app.services.analysis.reading_order import ReadingOrderGenerator
from app.services.analysis.tech_stack import TechStackDetector
from app.services.chunking.chunker import CodeChunker
from app.services.graph.analyzer import GraphAnalyzer
from app.services.graph.builder import GraphBuilder
from app.services.indexing.embeddings.cache import EmbeddingCache
from app.services.indexing.embeddings.factory import get_embedding_provider
from app.services.indexing.sync import RepoDeletionService
from app.services.indexing.vector.factory import get_vector_store
from app.services.ingestion.archive import SafeArchiveExtractor
from app.services.ingestion.filter import IngestionFilter
from app.services.ingestion.github_fetcher import GitHubFetcher, parse_github_url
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
from app.services.llm.factory import get_llm_provider
from app.services.parsing.models import ParsedFile
from app.services.parsing.registry import ParserRegistry
from app.services.redaction.redactor import SecretRedactor

logger = structlog.get_logger(__name__)


class IngestionPipeline:
    def __init__(
        self,
        job_id: str,
        repo_id: str,
        repo_repo: RepositoryRepository | None = None,
        job_repo: JobRepository | None = None,
        file_repo: FileRepository | None = None,
        symbol_repo: SymbolRepository | None = None,
        chunk_repo: ChunkRepository | None = None,
        graph_repo: GraphRepository | None = None,
        overview_repo: OverviewRepository | None = None,
        cache: EmbeddingCache | None = None,
    ) -> None:
        self.job_id = job_id
        self.repo_id = repo_id
        self.cache = cache
        db = None
        if (
            repo_repo is None
            or job_repo is None
            or file_repo is None
            or symbol_repo is None
            or chunk_repo is None
            or graph_repo is None
            or overview_repo is None
        ):
            try:
                db = get_database()
            except Exception:
                db = None
        self.repo_repo = repo_repo or (
            RepositoryRepository(db.repositories) if db is not None else RepositoryRepository()
        )
        self.job_repo = job_repo or (JobRepository(db.jobs) if db is not None else JobRepository())
        self.file_repo = file_repo or (
            FileRepository(db.files, db.skipped_files) if db is not None else FileRepository()
        )
        self.symbol_repo = symbol_repo or (
            SymbolRepository(db.symbols) if db is not None else SymbolRepository()
        )
        self.chunk_repo = chunk_repo or (
            ChunkRepository(db.chunks) if db is not None else ChunkRepository()
        )
        self.graph_repo = graph_repo or (
            GraphRepository(db.graph_edges) if db is not None else GraphRepository()
        )
        self.overview_repo = overview_repo or (
            OverviewRepository(db.repo_overviews) if db is not None else OverviewRepository()
        )
        self.settings = get_settings()

    async def emit_progress(
        self,
        stage: str,
        progress: int,
        message: str,
        counters: dict[str, Any] | None = None,
        warnings: list[str] | None = None,
        status: str = "running",
    ) -> None:
        """Publishes progress update to Redis pub/sub and persists to Mongo."""
        await self.job_repo.update_progress(
            job_id=self.job_id,
            stage=stage,
            progress=progress,
            message=message,
            counters=counters,
            warnings=warnings,
        )

        event_payload = {
            "job_id": self.job_id,
            "repo_id": self.repo_id,
            "stage": stage,
            "progress": progress,
            "message": message,
            "counters": counters or {},
            "warnings": warnings or [],
            "status": status,
        }
        try:
            redis = get_redis_client()
            await redis.publish(f"job:{self.job_id}", json.dumps(event_payload))
        except Exception:
            pass

    async def check_cancellation(self) -> None:
        """Stops the import when it was cancelled or its repository was deleted meanwhile."""
        if not await self.repo_repo.get_by_id(self.repo_id):
            raise AppError("The repository was deleted during the import.", code="CANCELLED")
        if await self.job_repo.is_cancel_requested(self.job_id):
            await self.job_repo.mark_cancelled(self.job_id)
            await self.repo_repo.update_status(
                self.repo_id, "failed", status_message="Import cancelled"
            )
            raise AppError("Ingestion cancelled by user request", code="CANCELLED")

    async def run(
        self,
        archive_file_path: str | None = None,
        github_pat: str | None = None,
        reuse_snapshot: bool = False,
    ) -> dict[str, Any]:
        """
        Executes the ingestion pipeline.
        For GitHub repositories: fetches metadata, resolves SHA, downloads tarball, extracts, filters.
        For ZIP uploads: verifies archive, extracts, filters.
        reuse_snapshot: index the files already stored for this repository instead of fetching them.
        """
        await self.job_repo.mark_running(self.job_id, stage="fetching")
        await self.repo_repo.update_status(
            self.repo_id, "processing", status_message="Reading the code"
        )

        repo_doc = await self.repo_repo.get_by_id(self.repo_id)
        if not repo_doc:
            raise AppError(f"Repository {self.repo_id} not found in database", code="NOT_FOUND")

        source = repo_doc.get("source", {})
        source_type = source.get("type", "github")
        commit_sha: str = repo_doc.get("commit_sha") or "main"
        temp_archive_path = archive_file_path

        try:
            # ================= STAGE 1: FETCHING (0 -> 10%) =================
            await self.emit_progress(
                stage="fetching",
                progress=2,
                message="Finding the repository on GitHub…",
            )

            stored = repo_doc.get("commit_sha") or ""
            snapshots = Path(self.settings.DATA_DIR) / "snapshots" / self.repo_id
            reuse_snapshot = reuse_snapshot and bool(stored) and (snapshots / stored).is_dir()

            if reuse_snapshot:
                commit_sha = stored

            elif source_type == "github":
                gh_url = (
                    source.get("url")
                    or f"https://github.com/{source.get('owner')}/{source.get('name')}"
                )
                owner, repo_name, ref = parse_github_url(gh_url)
                fetcher = GitHubFetcher(pat=github_pat)

                meta = await fetcher.fetch_repo_metadata(owner, repo_name)
                effective_ref = ref or source.get("ref") or meta.get("default_branch") or "main"
                commit_sha = await fetcher.resolve_commit_sha(owner, repo_name, effective_ref)

                # Update repo with resolved details
                await self.repo_repo.update_status(
                    self.repo_id,
                    status="processing",
                    status_message=f"Fetched {owner}/{repo_name} @ {commit_sha[:7]}",
                    commit_sha=commit_sha,
                )

                # Download tarball
                tarball_dir = os.path.join(self.settings.DATA_DIR, "uploads", "tmp")
                os.makedirs(tarball_dir, exist_ok=True)
                temp_archive_path = os.path.join(tarball_dir, f"{self.repo_id}_{commit_sha}.tar.gz")

                await self.emit_progress(
                    stage="fetching",
                    progress=6,
                    message="Downloading the code from GitHub…",
                )
                await fetcher.download_tarball(owner, repo_name, commit_sha, temp_archive_path)

            elif source_type == "upload":
                if not temp_archive_path or not os.path.exists(temp_archive_path):
                    raise AppError(
                        "Uploaded archive file not found on disk.", code="FILE_NOT_FOUND"
                    )
                commit_sha = f"upload_{file_sha256(temp_archive_path)[:16]}"
                await self.repo_repo.update_status(
                    self.repo_id,
                    status="processing",
                    status_message="Checking the uploaded ZIP",
                    commit_sha=commit_sha,
                )

            await self.check_cancellation()

            # ================= STAGE 2: EXTRACTING (10 -> 15%) =================
            await self.emit_progress(
                stage="extracting",
                progress=10,
                message="Unpacking the files…",
            )

            snapshot_dir = str(snapshots / commit_sha)
            extractor = SafeArchiveExtractor()

            if reuse_snapshot:
                pass
            elif not temp_archive_path or not os.path.exists(temp_archive_path):
                raise AppError("Archive file not found for extraction.", code="FILE_NOT_FOUND")
            elif (
                temp_archive_path.endswith(".tar.gz")
                or temp_archive_path.endswith(".tar")
                or source_type == "github"
            ):
                extractor.extract_tar(temp_archive_path, snapshot_dir, strip_root_dir=True)
            else:
                # GitHub "Download ZIP" archives wrap everything in one folder; strip it if present.
                extractor.extract_zip(temp_archive_path, snapshot_dir, strip_root_dir=True)

            await self.check_cancellation()

            # ================= STAGE 3: FILTERING (15 -> 20%) =================
            await self.emit_progress(
                stage="filtering",
                progress=15,
                message="Skipping images, build output and ignored files…",
            )

            extra_ignores = repo_doc.get("settings", {}).get("extra_ignore_patterns", [])
            file_filter = IngestionFilter(snapshot_dir, extra_ignore_patterns=extra_ignores)
            valid_files, skipped_files = file_filter.scan_and_filter()

            if stored:
                # This repository was imported (at least partly) before: start from nothing, so
                # files that no longer exist do not stay in the index.
                await RepoDeletionService(
                    self.repo_repo, self.file_repo, self.symbol_repo, self.chunk_repo
                ).clear_index(self.repo_id, repo_doc)

            # Persist files and skipped files into Mongo
            for file_doc in valid_files:
                file_doc["commit_sha"] = commit_sha
            await self.file_repo.upsert_files(self.repo_id, valid_files)
            await self.file_repo.insert_skipped_files(self.repo_id, skipped_files)

            # Compute languages and statistics
            languages: dict[str, int] = {}
            total_loc = 0
            for file_doc in valid_files:
                lang = file_doc.get("language", "generic")
                loc = file_doc.get("loc", 0)
                total_loc += loc
                languages[lang] = languages.get(lang, 0) + loc

            stats = {
                "files_total": len(valid_files) + len(skipped_files),
                "files_indexed": len(valid_files),
                "files_skipped": len(skipped_files),
                "loc": total_loc,
                "symbols": 0,
                "chunks": 0,
                "languages": languages,
                "redactions": 0,
            }
            await self.repo_repo.update_stats(self.repo_id, stats)

            # ================= STAGE 4: PARSING (20 -> 35%) =================
            await self.emit_progress(
                stage="parsing",
                progress=20,
                message=f"Finding functions and classes in {len(valid_files)} files…",
            )
            parser_registry = ParserRegistry()
            redactor = SecretRedactor()
            parsed_files_map: dict[str, ParsedFile] = {}
            texts: dict[str, str] = {}  # secrets already hidden; the original text is not kept
            total_symbols = 0
            total_redactions = 0
            warnings: list[str] = []
            if extractor.skipped_entries:
                warnings.append(
                    f"Skipped {len(extractor.skipped_entries)} symlink or special entries in the archive."
                )
            if len(skipped_files) > 0:
                warnings.append(
                    f"Filtered out {len(skipped_files)} files (binaries, lockfiles, or ignored patterns)."
                )

            for file_doc in valid_files:
                f_path = file_doc["path"]
                text, hidden = read_redacted(snapshot_dir, f_path, redactor)
                texts[f_path] = text
                file_doc["redaction_count"] = hidden
                total_redactions += hidden
                parsed = parse_redacted(file_doc, text, parser_registry)
                parsed_files_map[f_path] = parsed
                warnings.extend(parsed.warnings)
                total_symbols += len(parsed.symbols)

            await self.file_repo.upsert_files(self.repo_id, valid_files)
            await self.check_cancellation()

            # ================= STAGE 5: REDACTING (35 -> 40%) =================
            # Done while reading, before parsing; the stage is still reported on its own.
            await self.emit_progress(
                stage="redacting",
                progress=35,
                message="Hiding passwords and keys…",
                counters={"files_parsed": len(valid_files), "symbols_found": total_symbols},
            )

            # ================= STAGE 6: CHUNKING (40 -> 45%) =================
            await self.emit_progress(
                stage="chunking",
                progress=40,
                message="Splitting the code into small searchable pieces…",
                counters={
                    "files_scanned": len(valid_files),
                    "redactions_found": total_redactions,
                },
            )
            chunker = CodeChunker()
            all_chunks_to_upsert: list[dict[str, Any]] = []

            for file_doc in valid_files:
                f_path = file_doc["path"]
                parsed = parsed_files_map[f_path]
                file_chunks = chunker.chunk_file(
                    parsed_file=parsed,
                    redacted_source=texts[f_path],
                    repo_id=self.repo_id,
                    commit_sha=commit_sha,
                )
                all_chunks_to_upsert.extend(file_chunks)

            # Directory summary chunks
            dir_summaries = chunker.build_directory_summaries(
                parsed_files=list(parsed_files_map.values()),
                repo_id=self.repo_id,
                commit_sha=commit_sha,
            )
            all_chunks_to_upsert.extend(dir_summaries)
            all_chunks_to_upsert, too_many = cap_chunks(
                all_chunks_to_upsert, self.settings.MAX_CHUNKS_PER_REPO
            )
            if too_many:
                warnings.append(too_many)

            all_symbols_to_upsert = [
                doc for p in parsed_files_map.values() for doc in symbol_docs(p, self.repo_id)
            ]
            if all_symbols_to_upsert:
                await self.symbol_repo.bulk_upsert_symbols(self.repo_id, all_symbols_to_upsert)
            if all_chunks_to_upsert:
                await self.chunk_repo.bulk_upsert_chunks(self.repo_id, all_chunks_to_upsert)

            stats = {
                "files_total": len(valid_files) + len(skipped_files),
                "files_indexed": len(valid_files),
                "files_skipped": len(skipped_files),
                "loc": total_loc,
                "symbols": len(all_symbols_to_upsert),
                "chunks": len(all_chunks_to_upsert),
                "languages": languages,
                "redactions": total_redactions,
            }
            await self.repo_repo.update_stats(self.repo_id, stats)

            counters = {
                "files_scanned": stats["files_total"],
                "files_kept": len(valid_files),
                "files_skipped": len(skipped_files),
                "loc": total_loc,
                "symbols": len(all_symbols_to_upsert),
                "chunks": len(all_chunks_to_upsert),
                "redactions": total_redactions,
            }

            await self.emit_progress(
                stage="chunking",
                progress=45,
                message=(
                    f"Completed parsing & chunking: {len(valid_files)} files, "
                    f"{len(all_symbols_to_upsert)} symbols, {len(all_chunks_to_upsert)} chunks."
                ),
                counters=counters,
                warnings=warnings,
            )

            await self.check_cancellation()

            # ================= STAGE 7: EMBEDDING (45 -> 80%) =================
            await self.emit_progress(
                stage="embedding",
                progress=45,
                message=f"Learning what {len(all_chunks_to_upsert)} pieces of code mean…",
                counters={
                    "chunks_total": len(all_chunks_to_upsert),
                    "chunks_embedded": 0,
                },
            )
            embed_cfg = repo_doc.get("embedding", {})
            provider_name = embed_cfg.get("provider", self.settings.EMBEDDING_PROVIDER)
            model_name = embed_cfg.get("model", self.settings.EMBEDDING_MODEL)
            provider = get_embedding_provider(provider_name, model=model_name)
            cache = self.cache or EmbeddingCache()

            total_chunks = len(all_chunks_to_upsert)

            async def on_batch(done: int) -> None:
                await self.check_cancellation()
                await self.emit_progress(
                    stage="embedding",
                    progress=45 + int(35 * (done / max(1, total_chunks))),
                    message=f"Learned {done} of {total_chunks} pieces…",
                    counters={"chunks_total": total_chunks, "chunks_embedded": done},
                )

            chunk_vector_ids, chunk_vectors, chunk_metas = await embed_chunks(
                provider, cache, all_chunks_to_upsert, on_batch
            )

            await self.check_cancellation()

            # ================= STAGE 8: INDEXING (80 -> 90%) =================
            await self.emit_progress(
                stage="indexing",
                progress=80,
                message="Making the code searchable…",
            )

            # 1. Vector Store upsert
            vector_store = get_vector_store(
                store_type=self.settings.VECTOR_STORE,
                repo_id=self.repo_id,
                model_slug=provider.model,
            )
            if chunk_vector_ids:
                vector_store.upsert(
                    ids=chunk_vector_ids,
                    vectors=chunk_vectors,
                    metadatas=chunk_metas,
                )

            # 2. BM25 keyword index
            bm25_manager = get_bm25_manager()
            bm25_dir = bm25_manager.get_index_dir(self.repo_id, commit_sha)
            bm25_index = BM25Index.build(all_chunks_to_upsert, bm25_dir)
            bm25_manager.put_index(self.repo_id, commit_sha, bm25_index)

            await self.check_cancellation()
            await self.emit_progress(
                stage="indexing",
                progress=90,
                message="The code is now searchable.",
            )

            # ================= STAGE 9: GRAPH (90 -> 95%) =================
            await self.emit_progress(
                stage="graph",
                progress=90,
                message="Mapping which files use which…",
            )

            # Build symbols_by_file map
            symbols_by_file: dict[str, list[dict[str, Any]]] = {}
            for sym_doc in all_symbols_to_upsert:
                symbols_by_file.setdefault(sym_doc.get("path", ""), []).append(sym_doc)

            # Call and HTTP edges, entry points and the tech stack are found in the file text,
            # which the stored file docs don't carry.
            files_with_content = [{**f, "content": texts[f["path"]]} for f in valid_files]
            edges = GraphBuilder().build_edges(
                files=files_with_content,
                symbols_by_file=symbols_by_file,
                go_module=go_module(texts),
            )

            await self.graph_repo.delete_for_repo(self.repo_id)
            if edges:
                await self.graph_repo.bulk_upsert_edges(self.repo_id, edges)

            all_paths = [f["path"] for f in valid_files]
            analyzer = GraphAnalyzer(edges, all_paths)
            file_metrics = analyzer.compute_file_metrics()
            await self.file_repo.bulk_update_metrics(self.repo_id, file_metrics)

            await self.check_cancellation()
            await self.emit_progress(
                stage="graph",
                progress=95,
                message=f"File map ready ({len(edges)} imports).",
            )

            # ================= STAGE 10: OVERVIEW (95 -> 100%) =================
            await self.emit_progress(
                stage="overview",
                progress=95,
                message="Writing a summary of the repository…",
            )

            tech_detector = TechStackDetector()
            tech_stack = tech_detector.detect(files_with_content, languages)

            ep_detector = EntryPointDetector()
            entry_points = ep_detector.detect(files_with_content)

            ro_gen = ReadingOrderGenerator()
            reading_order = ro_gen.generate(all_paths, entry_points, file_metrics, edges)

            top_files = sorted(
                valid_files,
                key=lambda f: file_metrics.get(f["path"], {}).get("pagerank", 0.0),
                reverse=True,
            )

            llm = get_llm_provider()
            overview_service = OverviewService(llm)
            overview_data = await overview_service.generate_overview(
                repo_name=repo_doc.get("display_name") or repo_doc.get("name") or "Repository",
                commit_sha=commit_sha,
                readme_text=readme_of(texts),
                tech_stack=tech_stack,
                entry_points=entry_points,
                reading_order=reading_order,
                file_metrics=file_metrics,
                top_files=top_files[:15],
            )
            await self.overview_repo.upsert(self.repo_id, commit_sha, overview_data)

            await self.check_cancellation()
            # The repository is made ready first: the browser reloads it on "succeeded".
            await self.repo_repo.update_status(
                self.repo_id,
                status="ready",
                status_message=(
                    f"Ready: {len(valid_files)} files, "
                    f"{len(all_symbols_to_upsert)} functions and classes"
                ),
                commit_sha=commit_sha,
                indexed_model=provider.model,
                indexed_with=index_signature(repo_doc),
            )
            await self.job_repo.mark_succeeded(self.job_id, counters=counters)
            await self.emit_progress(
                stage="done",
                progress=100,
                message="Done. The repository is ready.",
                counters=counters,
                status="succeeded",
            )
            for old in snapshots.iterdir():
                if old.name != commit_sha:
                    shutil.rmtree(old, ignore_errors=True)

            # Cleanup temp archive if created
            if (
                temp_archive_path
                and os.path.exists(temp_archive_path)
                and "uploads" in temp_archive_path
            ):
                try:
                    os.remove(temp_archive_path)
                except Exception:
                    pass

            return {
                "repo_id": self.repo_id,
                "commit_sha": commit_sha,
                "files_count": len(valid_files),
                "skipped_count": len(skipped_files),
                "loc": total_loc,
            }

        except Exception as e:
            logger.exception(
                "ingestion_pipeline_failed", job_id=self.job_id, repo_id=self.repo_id, error=str(e)
            )
            # Only our own errors have a string code: some libraries (Chroma) define .code as a
            # method, which cannot be saved and left the job stuck on "running".
            err_code = e.code if isinstance(e, AppError) else "INGESTION_ERROR"
            err_msg = e.message if isinstance(e, AppError) else str(e)[:300]
            if err_code != "CANCELLED":  # check_cancellation has already recorded that
                await self.job_repo.mark_failed(self.job_id, code=err_code, message=err_msg)
                await self.repo_repo.update_status(self.repo_id, "failed", status_message=err_msg)
            # Cleanup temp files on failure
            if (
                temp_archive_path
                and os.path.exists(temp_archive_path)
                and "uploads" in temp_archive_path
            ):
                try:
                    os.remove(temp_archive_path)
                except Exception:
                    pass
            raise
