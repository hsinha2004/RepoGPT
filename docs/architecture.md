# RepoGPT — System Architecture & Technical Design

This document details the architectural design, component interactions, agentic workflows, data pipelines, and database schemas of **RepoGPT** per §3, §6, §8, §9, and §10 of the system specification.

---

## 1. System Overview

RepoGPT is an agentic AI system designed for repository-level code understanding, developer onboarding, and context-aware code review. The platform combines deterministic static code analysis (tree-sitter AST parsing, NetworkX call graphs, isolated Ruff linter) with adaptive multi-stage neural retrieval (Reciprocal Rank Fusion, cross-encoder reranking, HyDE) and LangGraph agentic state machines.

```mermaid
graph TD
    Client["Client Web SPA / REST API / GitHub Webhook"] --> Gateway["Caddy Edge Reverse Proxy (TLS & Security Headers)"]
    Gateway --> API["FastAPI Application Server (:8000)"]
    API --> Celery["Celery Task Worker (:6379 Redis Broker)"]
    
    subgraph Data Storage Tier
        Mongo[("MongoDB 8.0: Metadata, Symbols, Reviews, Conversations")]
        Chroma[("ChromaDB: Dense Vector Embeddings")]
        BM25[("BM25s: Sparse Lexical Inverted Index")]
        RepoData[("Local Snapshot Storage (/data)")]
    end

    API --> Mongo
    API --> Chroma
    API --> BM25
    Celery --> Mongo
    Celery --> Chroma
    Celery --> BM25
    Celery --> RepoData
```

---

## 2. Ingestion, Parsing & Indexing Pipeline (§8)

```mermaid
flowchart TD
    IngestReq["Ingest Request (GitHub Tarball / Uploaded ZIP)"] --> Tarball["Archive Security Verification (ZipBomb, Symlink Traversal)"]
    Tarball --> Snapshot["Create Base Snapshot on Disk (/data)"]
    Snapshot --> Filter["Path Filtering (.gitignore, binary & vendor exclusion)"]
    Filter --> ParserRegistry["Tree-sitter AST Parsing (11 Languages + Plain-Text Fallback)"]
    ParserRegistry --> Symbols["Extract Function/Class/Import AST Symbols"]
    ParserRegistry --> Redactor["Secret Redaction (Regex for API Keys, Tokens, PEM)"]
    Redactor --> Chunker["Code-Aware AST Chunking (functions and classes, long ones split at about 500 tokens, 3 lines overlap)"]
    Chunker --> Indexer["Multi-Modal Indexing Engine"]
    
    Indexer --> Dense["Dense Embeddings (FastEmbed / API) -> ChromaDB"]
    Indexer --> Sparse["Sparse Tokenizer -> BM25 Index"]
    Indexer --> SymbolStore["Symbol Repository -> MongoDB"]
    Indexer --> GraphEngine["Dependency Graph Builder -> NetworkX & Mongo"]
```

### 2.1 Archive Security & Path Normalization
- **Strict Path Traversal Protection**: Archives are validated prior to extraction; paths resolving outside the target sandbox or containing symlinks pointing outside target directories are rejected.
- **Decompression Bomb Defense**: at most 600 MB uncompressed, 30,000 archive entries and 8,000 source files, and a compression ratio of at most 100:1 for large entries (all but the ratio are settings, see `.env.example`).

### 2.2 AST Symbol Extraction via Tree-sitter
`ParserRegistry` loads the grammars of the pinned package `tree-sitter-language-pack`:

- Full support: Python, TypeScript / TSX, JavaScript / JSX, Java, Go. Symbols, imports resolved to files, calls.
- Symbols, imports and calls with general rules: C, C++, C#, PHP, Ruby, Rust.
- Everything else (Markdown, YAML, shell scripts, ...) is indexed as text, without symbols.

Extracted symbols record name, kind (`function`, `class`, `interface`, `method`), start line, end line, and signature.

---

## 3. Retrieval & Routing Engine (§9.1, §9.2)

The router reads the question with fixed rules (no model call) and picks a strategy. Named functions and classes are looked up in the symbol registry, and questions about call chains and dependencies also bring in the neighbours of the files found. A user can choose the strategy by hand:

```mermaid
graph LR
    Query["User Query"] --> Router{"Query Router (Rules)"}
    Router -->|keyword| BM25["Sparse BM25 Index"]
    Router -->|vector| Vector["Dense Chroma Index"]
    Router -->|hybrid| RRF["Reciprocal Rank Fusion (k=60)"]
    Router -->|hybrid_rerank| CrossEncoder["Cross-Encoder Reranker (top 30 -> top 8)"]
    Router -->|named symbols, flow, dependency| SymbolLookup["Symbol Registry & Graph Neighbor Expansion"]
    
    BM25 --> Fusion["Context Aggregator"]
    Vector --> Fusion
    RRF --> Fusion
    CrossEncoder --> Fusion
    SymbolLookup --> Fusion
```

### 3.1 Reciprocal Rank Fusion (RRF) Formula
Matches from BM25 and vector stores are unified using the standard RRF scoring formula:
$$RRF(d) = \sum_{m \in M} \frac{1}{k + r_m(d)}$$
where $k = 60$ and $r_m(d)$ is the 1-based rank of document $d$ in system $m$.

---

## 4. Agentic QA LangGraph Workflow (§9.3)

The interactive chat and answering pipeline is orchestrated as a state machine in LangGraph:

```mermaid
stateDiagram-v2
    [*] --> Contextualize
    Contextualize --> Route: Standalone question
    Route --> Generate: Small talk or general concept
    Route --> Retrieve: Question about the code
    Retrieve --> GraphExpand
    GraphExpand --> Rerank
    Rerank --> Assess
    Assess --> Reformulate: Weak evidence and first attempt
    Reformulate --> Retrieve: New search query
    Assess --> Generate: Enough evidence, or second attempt
    Generate --> Verify
    Verify --> Finalize
    Finalize --> [*]
```

### 4.1 State Machine Stages
1. **`contextualize`**: Turns a follow-up question into one that can be understood alone.
2. **`route`**: Finds the intent (`locate`, `explain`, `flow`, `architecture`, `dependency`, `config`, `general`, `out_of_scope`) and the search strategy.
3. **`retrieve`**, **`graph_expand`**, **`rerank`**: Collect candidate chunks, add neighbours from the dependency graph where useful, and sort them.
4. **`assess`**: For explain, flow and architecture questions, moves tests and changelogs behind the other results; architecture questions also get overviews of the longest source files. Then builds the context (at most 8 sources and 6,000 tokens). For flow and explain questions, a call tree follows the sources: the names of the functions that the found code calls, 3 steps deep (`call_tree.py`). Last, it checks whether the evidence fits the question. The threshold is explained in the README, section on confidence.
5. **`reformulate`**: If the evidence is weak, searches once more with a new query.
6. **`generate`**: Streams the Markdown answer with `[S#]` citations.
7. **`verify`**: Removes citations that point to no retrieved source.
8. **`finalize`**: Computes the confidence score (0.0–1.0).

---

## 5. Context-Aware Code Review Pipeline (§10)

Phase 2 PR Review is implemented as an independent LangGraph workflow (`review_graph.py`):

```mermaid
flowchart TD
    PRTrigger["Trigger: PR URL / Webhook / Diff Upload"] --> Parse["Parse Diff, Run Ruff on Changed Python Files, Load Symbols and Callers"]
    Parse --> Prepare["Node 1: prepare (Statistics)"]
    Prepare --> ReviewFiles["Node 2: review_files (Static Findings, Rules, Model Review per File)"]
    ReviewFiles --> Validate["Node 3: validate (Changed Lines Only, Deduplication, Ranking)"]
    Validate --> Summarize["Node 4: summarize (Risk Level & Walkthrough)"]
    Summarize --> StoreReview["Persist Review in MongoDB"]
    StoreReview --> Status["Optional: Commit Status on GitHub"]
    StoreReview --> HumanTriage["Human Triage UI: Accept / Reject / Edit"]
    HumanTriage --> GitHubPublish["Optional: Publish to GitHub (COMMENT Event)"]
```

---

## 6. Data Model Hierarchy (§6)

MongoDB 8.0 holds everything except the vectors (Chroma or FAISS), the keyword index and the repository files (both under `/data`). Pydantic models check the data before it is written. The indexes are created at start by `app/db/mongo.py`.

| Collection | Holds | Indexes |
|---|---|---|
| **`users`** | Accounts, password hash, role, encrypted GitHub token, API token hash | `email` (unique), `api_token.hash` (unique), `password_reset.token_hash` |
| **`sessions`** | Refresh token hashes, grouped in families | `token_hash` (unique), `user_id`, `expires_at` (expires) |
| **`audit_logs`** | Sign-ins, deletions, role changes and similar events | `(actor_id, created_at)`, `created_at` (expires) |
| **`repositories`** | Source, branch, commit, status, statistics | `(owner_id, created_at)`, `(source.owner, source.name)` |
| **`repo_members`** | Who may open a repository, and with which role | `(repo_id, user_id)` (unique), `user_id` |
| **`repo_overviews`** | Generated overview per commit | `(repo_id, commit_sha)` (unique) |
| **`jobs`** | Progress of imports, updates and reviews | `user_id`, `(repo_id, created_at)`, `(status, created_at)` |
| **`files`** | Path, language, size, metrics (the content stays on disk) | `(repo_id, path)` (unique), `(repo_id, metrics.pagerank)` |
| **`skipped_files`** | Files that were not indexed, and why | `repo_id` |
| **`symbols`** | Functions, classes, methods with their lines | `(repo_id, name_lower)`, `(repo_id, qualified_name)`, `(repo_id, path)` |
| **`chunks`** | Text pieces that search returns | `(repo_id, path)`, `(repo_id, chunk_type)` |
| **`graph_edges`** | Imports and calls between files | `(repo_id, source)`, `(repo_id, target)` |
| **`embedding_cache`** | Vectors of texts already embedded | `used_at` (expires) |
| **`conversations`** | Chats, with optional share token | `(user_id, repo_id, updated_at)`, `share_token` (unique) |
| **`messages`** | Questions, answers, citations, confidence, feedback | `(conversation_id, created_at)`, `(user_id, created_at)` |
| **`reviews`** | Findings, risk level, walkthrough | `(repo_id, created_at)` |
| **`webhook_deliveries`** | GitHub deliveries already handled | `delivery_id` (unique), `received_at` (expires) |
| **`benchmarks`**, **`eval_runs`**, **`eval_results`** | Evaluation questions, runs and results | `name` (unique); `created_at`, `repo_id`; `(run_id, strategy)` |
