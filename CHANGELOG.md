# Changelog

All notable changes to RepoGPT will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

After updating, rebuild the containers and run `docker compose exec api python -m app.scripts.reindex`. Until then search finds exact words only.

### Added
- **Questions:** ask about chosen files only or about several repositories at once; share a chat with a read-only link; name the right file when an answer is wrong (these answers become benchmark questions).
- **Files:** syntax colours, and "What breaks if this changes?" for each file.
- **Repositories:** try a failed import again, follow a GitHub branch automatically, and see what the last update changed.
- **Package check:** known security holes in the packages a repository uses, looked up at osv.dev when the user asks for it.
- **Pull requests:** the review result can be shown as a commit status on GitHub.
- **Six more languages** with symbols, imports and calls: C, C++, C#, PHP, Ruby, Rust.
- **Editor access:** a read-only API token and a small MCP server (`frontend/public/repogpt_mcp.py`).
- **Password reset by email** (optional, needs `SMTP_HOST`).
- `python -m app.scripts.reindex` builds the search index again from the stored files.
- `deploy/ollama/create.sh` sets up the local model in one step.

### Changed
- The Chroma server is 1.5.9, the same version as its Python package. Before, the two refused each other and vectors were kept in a local folder.
- **New local model:** Qwen3.5 4B replaces Qwen2.5-Coder 3B. Answers to "explain" and "how does it flow" questions are clearly better; they take about twice as long: in the chat, the first words appear after 4 to 6 seconds. Run `bash deploy/ollama/create.sh` and set `LLM_MODEL` and `LLM_FAST_MODEL` to `repogpt-qwen3.5`; the old model keeps working. The optional Ollama container is version 0.40.25; the old one cannot run the new model.
- **Question types are recognised much better.** The rules that tell "where is", "how does it flow", "what uses this" and other questions apart are new: 85% right instead of 36% on 80 questions that were not used to write them. The type decides how the app searches.
- **Better search for "how does it flow" and architecture questions.** Tests and changelogs no longer take places among the sources, and architecture questions also get overviews of the longest source files. 44 instead of 39 of 54 answers were right where the sources changed, with less text to read.
- **Better answers to "what happens step by step" questions.** The AI also gets a short list of the functions that the found code calls, in order, and is told to name each step. 15 instead of 11 of 31 answers about unfamiliar projects were right.
- Search metrics count each file once and count missing expected files; the numbers in the README and `docs/evaluation.md` were measured again.
- The documentation and diagrams were checked against the code. `docs/SPEC.md` is marked as the original plan.
- Build tools: Vite 8, Vitest 5, ESLint 10 and the current major versions of all GitHub actions.
- The chat and reviews pages are split into smaller files by job.
- The review benchmark has 20 patches (before 6), four of them without a bug, and runs the same steps as a real review. Three new question sets: Flask, HTTPX and gorilla/mux. All results were measured again with the new model.
- Caddy 2.11.9 and the package updates of December.

### Removed
- Unused code and data: the LLM router and summary search settings, the `review_findings` and `usage_events` indexes, stored per-user quotas, and Recharts.

### Security
- `meteorjson`, a repaired copy, replaces `orjson`, which has memory bugs without a fix.
- The API test page (`/api/docs`) is always off in production.
- Signing out ends the whole session family. The MongoDB address is no longer written to the log with its password.

### Fixed
- Models on Ollama that think before they answer (Qwen3.5, Granite 4.2) returned empty answers.
- The last check of a chat answer sometimes failed and cost 13 extra seconds: the model also listed doubtful claims, which nobody used, and was cut off.
- Reviews with a small local model lost findings or failed when the model's answer had the wrong form. Ollama now enforces the form.
- **Reviews of long files with a local model missed bugs without a warning.** Ollama cut a prompt that was too long, so the model saw only the last part of the file. Long files are now reviewed in parts, and the review names every line range that was not reviewed.
- The API downloaded a file on every start and did not start without internet; the file is now part of the image.
- Rust: a comment or attribute above an item was taken as part of its signature, and public items counted as private.
- Accepting or rejecting one review finding threw away the text being typed in another.
- A question sent right after "New chat" could land in the previous chat.
- Reloading a page twice quickly signed the user out.
- The first request after a pause sometimes failed with a 502.
- Missing vectors are reported as a warning instead of silently making search worse.
- A tab left open during an update could go blank and stay broken after a rollback, because the start page was cached in place of a script.

## [1.2.0] - 2026-12-04

### Added
- **Security check** replaces the Evaluation page: finds leaked keys and committed secret files, common security holes and missing good habits, and explains each in plain English with file:line links. `GET /repos/{id}/security-check`, cached 24 h; its AI summary sees finding titles only. `/app/evaluation` redirects to it.
- **Dark mode** with a toggle in the app, landing and sign-in headers; the first visit follows the system setting, with no flash before paint.
- **Local model support:** an Ollama preset (`deploy/ollama/Modelfile`, qwen2.5-coder 3B with an 8k context), training scripts to fine-tune the embedder and reranker, and `app.services.eval.tune` for fusion settings and confidence calibration.
- **Playwright e2e suite** (desktop and phone) with a CI job on fake AI providers; one-click TaskFlow sample.
- **Landing page:** an animated example answer, scroll-in sections, and a "See it in one minute" demo played on a 3D laptop (three.js) that opens as you scroll.
- **Repository settings page:** sync, ignore patterns, auto-review with webhook setup, members, and delete with typed confirmation.
- `POST /reviews/{id}/findings/bulk`; account deletion removes everything the account owns.

### Changed
- Chat streams real LLM tokens through LangGraph, with live status, route and sources events. Stop keeps the partial answer.
- PR reviews and repository sync run on Celery queues through one dispatcher; a dead broker returns 503 instead of leaving a stuck job.
- The ELK graph layout runs in a Web Worker.
- Page transitions: route fade, animated mobile menu, and a sideways slide from the landing page to sign in or sign up.
- New visual design (DESIGN.md): newsprint and ink palette with one ultramarine accent, one typeface, and plain-language labels on every page.
- Backend dependencies are pinned in `backend/requirements.txt` (`make lock`) and used as constraints in CI and Docker, so a new FastAPI release can no longer change the OpenAPI schema and fail CI.
- The 30 MB demo video is re-encoded to 5.5 MB.

### Removed
- The evaluation HTTP API (`/api/v1/eval/*`), its Celery task and the `worker-eval` service; benchmarks run from the CLI (`app.services.eval.cli run|report|reviews`).

### Security
- README text sent to the LLM on re-sync and PR diffs in the review prompt are now redacted, like everything else that reaches the model.
- A member removed from a repository can no longer open or export their old chats about it.
- Login spends Argon2 time for unknown emails (no account enumeration by timing); a password change signs out every other session.

### Fixed
- The evaluation CLI never connected to MongoDB, so `make eval` and `make eval-report` failed before running.
- The security check no longer blocks the API while it scans; it reads only the file types it checks.
- Timezone-aware Mongo clients (refresh and login lockout crashed on naive dates); chat history uses the latest messages.
- Sync saves file hashes only after vectors are stored, so a failed sync is finished by the next one.
- PageRank no longer needs SciPy (every file used to get the same score).
- Embedding input is capped at 6,000 characters (one huge snippet ran the stack out of memory).
- AI SDK clients are closed before each worker task's event loop ends.

## [1.1.0] - 2026-11-25

### Security
- Every repository-scoped endpoint (repos, conversations, chat, jobs, reviews, evaluation runs) now checks the caller's role on the repository through one shared helper and answers 404 for foreign resources. Previously any signed-in user could chat with, read jobs of, and edit reviews on other users' private repositories.
- New `test_tenant_isolation.py` tests non-member access against resources that exist (the route-enumeration test only probed missing IDs).
- The app refuses to start in production with placeholder `JWT_SECRET`, `ENCRYPTION_KEY`, `ADMIN_PASSWORD` or `GITHUB_WEBHOOK_SECRET`.
- Daily quotas (questions, ingestions, reviews) and per-user chat, per-IP API and auth rate limits are enforced; `X-Forwarded-For` is no longer trusted directly. `/users/me/usage` reports real counters.
- GitHub PATs are no longer sent through the Celery broker; the worker loads them by user ID. The server `GITHUB_TOKEN` can no longer be used to ingest private repositories or to publish review comments.
- Secret redaction now catches `SECRET_KEY`/`DB_PASSWORD`-style keys, JSON keys, unquoted `.env`/YAML values and short mixed-character passwords.
- Frontend: access token kept in memory only; refreshes are serialised across tabs; sign-out revokes the server session.

### Fixed
- Chat queried a different vector collection than ingestion wrote (embedding model mismatch), so vector search returned nothing by default.
- Confidence and context sufficiency used raw RRF scores (max about 0.03) against a 0.2-0.8 scale, so every non-reranked answer was "insufficient" and capped at 0.35. Scores are now normalised.
- Assistant messages now persist sources, citations, confidence, route and timings; the answer cache is connected to Redis; a failed grounding check no longer counts as "supported".
- PR review reads the base file from the indexed snapshot (it was always empty), retrieves code from dependent files (1-hop), honours `REVIEW_*` limits and `ENABLE_STATIC_ANALYSIS`, and `ruff` is now a runtime dependency so static analysis works in Docker.
- GitHub webhook actually starts reviews for indexed repositories with `auto_review` enabled; deliveries are de-duplicated in Redis.
- Archives containing symlinks are ingested (links skipped) instead of failing; GitHub-style ZIPs have their root folder stripped.
- Evaluation: `auto` uses the router; confidence no longer uses ground truth.
- `/metrics` is exposed (Prometheus) with LLM and retrieval metrics; admin stats show real health; `get_redis_url` keeps custom ports; review JSON export is valid JSON.
- Base Compose no longer publishes the API port or mounts source code (the dev override does).

### Changed (UI)
- All 51 form fields have accessible names; dialogs trap focus and close on Escape; errors use `role="alert"`; chat and ingestion progress are announced.
- Text and button colours meet WCAG AA (emerald-700 actions, zinc-500 minimum for text); 11 px minimum text size.
- Removed the non-functional dark-mode toggle; `MotionConfig` honours reduced motion; route guard restores the session or reports an unreachable server.
- Landing page no longer overflows at phone width; smaller logo assets.
- Default embedding model is `BAAI/bge-small-en-v1.5` (384-d), which is what repositories were already indexed with.

### Documentation
- README and the LaTeX report builder corrected to match the code (embedding model, confidence formula, Fernet, Ruff, review method, test counts, coverage). Benchmark tables that were not produced by an evaluation run were removed and marked pending.

## [1.0.0] - 2026-10-12

### Added
- **Complete Major Project Release**: Full end-to-end implementation across all 12 milestones (M0–M12).
- **Ingestion & Processing (M2, M3)**:
  - Tarball and ZIP safe extraction with path traversal and zip bomb defense.
  - Multi-language AST parsing using tree-sitter across 5 tier-1 languages (Python, TypeScript, JavaScript, Go, Rust).
  - High-entropy secret detection and redaction engine.
  - Code-aware AST chunker (max 500 tokens, 50-token overlap).
- **Multi-Modal Indexing & Retrieval (M4, M5)**:
  - Dense vector embeddings via FastEmbed (`jina-embeddings-v2-base-code`) and dual stores (ChromaDB & FAISS).
  - Sparse lexical indexing via `bm25s` with camelCase/snake_case token splitting.
  - Reciprocal Rank Fusion (RRF $k=60$) and Cross-Encoder reranking (`ms-marco-MiniLM-L-6-v2`).
  - Adaptive heuristic and LLM-powered query intent router.
- **Agentic QA & Chat (M6)**:
  - Multi-step LangGraph state graph with sufficiency checks, query reformulation, and streamed SSE generation.
  - Inline `[S#]` citations verified against actual retrieved line boundaries.
  - Calibrated 10-bin confidence score and interactive evidence inspection.
- **Architecture Overview & Dependency Graph (M7)**:
  - Automated tech stack identification, entry points detection, and reading order generator.
  - Interactive `@xyflow/react` and `elkjs` dependency graph with cycle detection and PageRank centrality.
- **Evaluation Suite (M8)**:
  - Mathematical metrics engine computing Hit@k, MRR, nDCG@k, Brier score, ECE, and latency percentiles.
  - Built-in benchmarks for TaskFlow (30Q) and psf/requests (15Q).
  - Interactive evaluation dashboard with pre-flight estimation, strategy comparison charts, and CSV/MD export.
- **Hardening & Security Gate (M9)**:
  - Scoped anti-enumeration tests verifying 33 routes against ID probing attacks (§7.5, §11.7).
  - Content sanitization with `rehype-sanitize` and multi-vector XSS testing.
  - Full admin dashboard for user management, audit logs, and worker telemetry.
  - Code splitting and lazy loading reducing initial bundle size to 409 kB.
- **Phase 2 Context-Aware PR Review (M10)**:
  - Unified diff parser and in-memory patch application on base snapshots.
  - Context retrieval mapping modified symbols, callers, and related test files.
  - Isolated Ruff static analysis (E9/F/B/S) mapped to changed lines.
  - LangGraph review state graph with executive risk scoring and finding deduplication.
  - Human triage UI (Accept, Reject, Edit) and GitHub COMMENT review publishing.
  - 100% recall benchmark across 6 seeded vulnerability and performance patches.
  - GitHub PR webhook endpoint with constant-time HMAC-SHA256 signature verification.
- **Production Delivery & Operations (M11)**:
  - Multi-stage Dockerfiles with non-root user `app:app` (UID 10001).
  - Caddy automatic TLS reverse proxy with strict security headers (CSP, HSTS).
  - Production Compose with resource limits, read-only root filesystems, and JSON log rotation.
  - Local LLM profile (`ollama`) and Monitoring profile (`prometheus` + `grafana` with pre-configured dashboard).
  - Idempotent Ubuntu 24.04 EC2 host bootstrap, zero-downtime deployment, daily backup with 7-day retention, and restore drill scripts.
- **Documentation & Report Assets (M12)**:
  - Complete documentation suite (`architecture.md`, `api.md`, `deployment.md`, `evaluation.md`, `development.md`, `user-guide.md`, `references.md`).
  - 10 Mermaid report diagrams and benchmark results.

## [0.1.0] - 2026-10-11
### Added
- Monorepo layout and development tooling.
- Core settings configuration with Pydantic Settings and strict validation.
- Standardized error handling envelope and custom `AppError` hierarchy.
- Structured logging with `structlog` and automatic secret scrubbing.
- Cryptographic primitives: Argon2id password hashing, JWT access tokens, Fernet secret encryption.
- PyMongo native async integration with idempotent MongoDB index creation.
- Redis client connection pool and sliding-window rate limiting.
- Healthcheck endpoints `/live` and `/ready`.
- Docker Compose configurations for base, dev, and production.
- Production Caddy reverse proxy setup with strict Content Security Policy.
- React 19 + Vite frontend shell with Tailwind CSS v4, dark theme tokens, landing page, and dashboard.
- GitHub Actions CI/CD workflows for testing, security audits, and EC2 deployment.
