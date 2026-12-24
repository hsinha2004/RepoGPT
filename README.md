# RepoGPT — Agentic AI Codebase Intelligence & Autonomous Code Review

[![CI](https://github.com/hsinha2004/RepoGPT/actions/workflows/ci.yml/badge.svg)](https://github.com/hsinha2004/RepoGPT/actions)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)
[![React 19](https://img.shields.io/badge/React-19-61dafb.svg)](https://react.dev/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)](https://fastapi.tiangolo.com/)
[![MongoDB 8](https://img.shields.io/badge/MongoDB-8.0-47A248.svg)](https://www.mongodb.com/)
[![LangGraph](https://img.shields.io/badge/LangGraph-StateGraph-FF6F00.svg)](https://langchain-ai.github.io/langgraph/)

> **RepoGPT** is an agentic, production-grade artificial intelligence platform engineered for deterministic codebase understanding, automated developer onboarding, and context-aware pull-request code review. Built on concrete syntax trees (Tree-sitter AST), multi-tier indexing (Vector, BM25, and Dependency Graphs), and stateful LangGraph agentic workflows, RepoGPT synthesizes natural-language code explanations grounded with **verifiable inline citations down to exact files and line numbers**.

---

## 👥 Academic & Project Metadata

| Field | Detail |
|---|---|
| **Institution** | School of Computer Science, University of Petroleum and Energy Studies (UPES), Dehradun, India |
| **Programme** | Bachelor of Technology in Computer Science & Engineering (Specialisation in Data Science) |
| **Course** | Major Project (Final Year Capstone) |
| **Project Title** | RepoGPT: An Agentic AI System for Codebase Understanding, Developer Onboarding, and Intelligent Code Review |
| **Team Members** | **Harsh Sinha** <br> **Anshuman Patel** |
| **Project Supervisor** | **Dr. Archana Kumari**, Associate Professor, School of Computer Science, UPES |
| **Academic Year** | 2026 – 2027 |

---

## 📑 Table of Contents

1. [Executive Summary & Problem Statement](#1-executive-summary--problem-statement)
2. [Software Requirements Specification (SRS — IEEE 830)](#2-software-requirements-specification-srs--ieee-830)
   - [2.1 Purpose, Scope & Definitions](#21-purpose-scope--definitions)
   - [2.2 User Classes & Personas](#22-user-classes--personas)
   - [2.3 Functional Requirements (FR-01 to FR-13)](#23-functional-requirements-fr-01-to-fr-13)
   - [2.4 Non-Functional Requirements (NFR-01 to NFR-08)](#24-non-functional-requirements-nfr-01-to-nfr-08)
   - [2.5 System Constraints & Design Assumptions](#25-system-constraints--design-assumptions)
3. [System Architecture & Engineering Design](#3-system-architecture--engineering-design)
   - [3.1 High-Level Architecture Topology](#31-high-level-architecture-topology)
   - [3.2 Deterministic Ingestion & AST Parsing Activity Flow](#32-deterministic-ingestion--ast-parsing-activity-flow)
   - [3.3 LangGraph Agentic RAG State Machine](#33-langgraph-agentic-rag-state-machine)
   - [3.4 Context-Aware PR Review Sequence](#34-context-aware-pr-review-sequence)
   - [3.5 Data Models & MongoDB Schemas](#35-data-models--mongodb-schemas)
4. [Mathematical Formulations & Algorithmic Foundations](#4-mathematical-formulations--algorithmic-foundations)
   - [4.1 Reciprocal Rank Fusion (RRF)](#41-reciprocal-rank-fusion-rrf)
   - [4.2 Four-Factor Confidence Calibration](#42-four-factor-confidence-calibration)
   - [4.3 Information Retrieval & Calibration Metrics](#43-information-retrieval--calibration-metrics)
5. [Technology Stack & Architectural Trade-off Analysis](#5-technology-stack--architectural-trade-off-analysis)
6. [Empirical Results & Benchmark Validation](#6-empirical-results--benchmark-validation)
   - [6.1 Search and answer benchmark (TaskFlow, 44 questions; psf/requests, 15)](#61-search-and-answer-benchmark-taskflow-44-questions-psfrequests-15)
   - [6.2 PR review on seeded patches](#62-pr-review-on-seeded-patches)
7. [Installation, Reproduction & Operations Guide](#7-installation-reproduction--operations-guide)
   - [7.1 Prerequisites](#71-prerequisites)
   - [7.2 Quickstart in 4 Steps](#72-quickstart-in-4-steps)
   - [7.3 Environment Configuration Reference](#73-environment-configuration-reference)
   - [7.4 Quality Gates & Automated Verification](#74-quality-gates--automated-verification)
8. [Documentation Index & Project Report Artifacts](#8-documentation-index--project-report-artifacts)
9. [Scholarly References (IEEE Format)](#9-scholarly-references-ieee-format)

---

## 1. Executive Summary & Problem Statement

### 1.1 The Industry Problem
In contemporary software engineering organizations and open-source ecosystems, developers spend up to **60% of their engineering time** reading, tracing, and understanding unfamiliar codebases rather than writing new business logic. This cognitive friction is exacerbated by:
1. **Lack of Verifiable Grounding in Generic LLMs:** Standard general-purpose LLMs (e.g., vanilla ChatGPT, Claude) suffer from hallucinated API contracts, nonexistent function signatures, and stale parametric knowledge when queried about private, domain-specific repositories.
2. **Context Window Exhaustion:** Complex multi-service repositories span hundreds of thousands of lines of code, far exceeding effective attention limits of large context windows.
3. **Absence of Line-Level Traceability:** Typical retrieval-augmented generation (RAG) platforms output unverified conversational prose without verifiable citations linking claims to exact file paths and line ranges.
4. **Context-Blind Code Reviews:** Conventional CI/CD static linters (Ruff, ESLint, SonarQube) detect syntactic or local stylistic defects, but cannot reason about cross-file behavioral regressions, breaking caller contracts, or semantic security vulnerabilities introduced in Pull Requests.

### 1.2 The RepoGPT Solution
RepoGPT addresses these challenges through a two-phased, agentic architecture:
- **Phase 1: Deterministic Codebase Intelligence & Onboarding:** Ingests repositories via GitHub REST tarballs or zip archives, parses concrete syntax trees (Tree-sitter AST) across 11 programming languages (Python, TypeScript, JavaScript, Java, Go, C, C++, C#, PHP, Ruby, Rust), extracts structural symbol hierarchies, redacts recognisable secrets before indexing, and builds a vector index (ChromaDB or FAISS), a sparse lexical index (`bm25s`), and a file dependency graph (NetworkX). A LangGraph state machine orchestrates query routing, hybrid Reciprocal Rank Fusion, cross-encoder reranking, a context-sufficiency check with query reformulation, and answers whose `[S#]` citations are checked against the retrieved sources and scored with a four-factor confidence metric.
- **Phase 2: Context-Aware Autonomous Pull Request Review:** Ingests unified git diffs, maps touched hunks to AST symbols, retrieves code from files that import or call the changed file (1-hop blast radius), runs Ruff static analysis (including its flake8-bandit `S` security rules), flags security and logic defects, and enforces a **Human-in-the-Loop** verification workflow prior to publishing comments to GitHub.
- **Pre-deployment Security Check:** A plain-English report for people who are not security specialists. Before deploying, it answers three questions: are passwords and API keys hidden (keys typed into code, committed `.env` or private-key files, a `.gitignore` that misses `.env`), are there common security holes (SQL built from strings, unverified login tokens, `eval`, shell commands, HTTPS checks off, debug mode on, CORS open to every site, unsafe deserialisation, raw HTML, weak password hashing), and does the project follow good habits (tests, README, lockfile, `.env.example`). Each finding says why it matters and how to fix it, and links to the file and line. It reports where a secret is, never its value, and a short AI summary is written from the finding titles only.

### 1.3 Working With a Repository
- **Ask about one file, a folder or several repositories.** A chat can be limited to chosen files, or search up to four more of your repositories. A chat can be shared with a read-only link, and the link can be turned off again.
- **What breaks if this changes?** Every file shows the files that use it, directly or through others, and marks the tests among them.
- **Stay up to date.** A GitHub webhook can sync a repository after every push. The repository settings then show what the last sync changed: new, removed and changed files, functions and signatures.
- **Reviews on GitHub.** Pull requests can be reviewed when they are opened. The result can appear as a check mark on the pull request; comments are posted only after a person approves them.
- **Known holes in packages.** The security page looks up the packages from the lock files in the public database [osv.dev](https://osv.dev) and names the version that fixes each hole. Only package names and versions leave the server.
- **Use it from Claude Code or Cursor.** A small MCP server ([`repogpt_mcp.py`](frontend/public/repogpt_mcp.py), Python 3.9+, no other packages) lets these tools search and read your repositories with a read-only access token.
- **Learn from bad answers.** A thumbs-down can name the files with the right answer. The question then joins the repository's search benchmark.

The [user guide](docs/user-guide.md) explains each of these.

---

## 2. Software Requirements Specification (SRS — IEEE 830)

### 2.1 Purpose, Scope & Definitions
- **Purpose:** Specifies the functional and non-functional requirements for the RepoGPT system, serving as the formal reference for system implementation, acceptance testing, and academic project evaluation.
- **Scope:** Covers repository ingestion, parsing, multi-index persistence, agentic question-answering, graph visualization, the pre-deployment security check, offline retrieval benchmarks, and human-in-the-loop PR review.
- **Acronyms & Definitions:**
  - **AST (Abstract Syntax Tree):** A structural tree representation of the abstract syntactic structure of source code.
  - **RAG (Retrieval-Augmented Generation):** Enhancing LLM prompts with relevant external documents retrieved from an indexed knowledge base.
  - **RRF (Reciprocal Rank Fusion):** An rank aggregation algorithm combining disparate retrieval scores without score normalization.
  - **MRR (Mean Reciprocal Rank):** Statistical measure evaluating the position of the first relevant retrieved document.
  - **nDCG (Normalized Discounted Cumulative Gain):** Measure of ranking quality accounting for the graded relevance of items and their positions.
  - **ECE (Expected Calibration Error):** Difference in expectation between confidence and accuracy.
  - **PAT (Personal Access Token):** GitHub authentication credential used for API interactions.
  - **SSE (Server-Sent Events):** Monodirectional HTTP streaming protocol for real-time token transmission.

### 2.2 User Classes & Personas
1. **Junior Developer / Onboarding Engineer:** Needs high-level architecture overviews, guided reading orders, and conversational Q&A to navigate unfamiliar codebases quickly.
2. **Senior Engineer / Code Reviewer:** Inspects complex dependencies, executes cross-file impact analysis, and reviews automated PR findings before merging code.
3. **System Administrator / DevOps Lead:** Monitors worker queues, background job health, user accounts, system telemetry, and compliance audit logs.
4. **Security & Compliance Auditor:** Examines automated secret redaction logs, STRIDE security controls, and ensures private repository isolation.

### 2.3 Functional Requirements (FR-01 to FR-13)

```
+---------------------------------------------------------------------------------------------------------+
|                                  FUNCTIONAL REQUIREMENTS MATRIX                                         |
+-------+----------------------------------+--------------------------------------------------------------+
| ID    | Requirement Title                | Core Functional Specification                                |
+-------+----------------------------------+--------------------------------------------------------------+
| FR-01 | Multi-Language AST Parsing       | Parse Python, TypeScript, JavaScript, Java, Go, C, C++, C#,  |
|       |                                  | PHP, Ruby and Rust using Tree-sitter. Extract functions,     |
|       |                                  | classes, imports, and calls.                                 |
| FR-02 | Entropy Secret Redaction         | Scan and redact AWS keys, GitHub PATs, JWTs, and private keys|
|       |                                  | prior to chunking, vector embedding, or LLM exposure.        |
| FR-03 | Multi-Index Representation       | Generate dense vector embeddings (384-d FastEmbed bge-small),|
|       |                                  | sparse BM25s tokens, and NetworkX dependency graphs.         |
| FR-04 | Hybrid Retrieval & RRF           | Execute concurrent BM25 and vector queries, aggregating top  |
|       |                                  | candidate chunks using Reciprocal Rank Fusion (k=60).        |
| FR-05 | Cross-Encoder Reranking          | Rerank top 30 candidates using Xenova/ms-marco-MiniLM-L-6-v2 |
|       |                                  | down to top 8 context windows.                               |
| FR-06 | LangGraph Agentic QA Workflow    | Route queries adaptively, test context sufficiency (>0.30),  |
|       |                                  | trigger HyDE query expansion on deficit, and stream answers. |
| FR-07 | Inline Citation Verification     | Require [S#] citations; keep only citations that point to a  |
|       |                                  | retrieved source; LLM grounding check on the final answer.   |
| FR-08 | 4-Factor Confidence Calibration  | Compute composite score from Retrieval Relevance, Citation   |
|       |                                  | Validity, Question Coverage, and Grounding Ratio.            |
| FR-09 | ELK Dependency Graph Visualizer  | Render interactive file/module graphs with PageRank, degree  |
|       |                                  | centrality, and circular import cycle detection.             |
| FR-10 | Automated Onboarding Overview    | Synthesize tech stack detection, entry points, reading order,|
|       |                                  | and suggested questions upon repository ingestion.           |
| FR-11 | Context-Aware PR Review (Phase 2)| Parse git diff hunks, map touched symbols to callers, run    |
|       |                                  | static analysis, and classify findings into 4 severity tiers.|
| FR-12 | Human-in-the-Loop PR Approval    | Provide Accept/Reject/Edit controls; publish accepted review |
|       |                                  | findings to GitHub PR comments via REST API.                 |
| FR-13 | Pre-deployment Security Check    | Scan the repository snapshot for exposed secrets, committed  |
|       |                                  | secret files, common vulnerabilities and missing good habits;|
|       |                                  | explain each in plain English with file:line locations.      |
+-------+----------------------------------+--------------------------------------------------------------+
```

### 2.4 Non-Functional Requirements (NFR-01 to NFR-08)
- **NFR-01 (Performance & Latency):** Targets: index a 10,000 LOC repository in under 45 seconds; hybrid retrieval in under 120 ms (p50). Answers are streamed while the model writes them, and the citations are checked at the end. These targets have not yet been measured end to end.
- **NFR-02 (Reliability & Fault Tolerance):** LLM calls retry with exponential backoff (3 attempts). Ingestion runs as a Celery task without automatic retries; a failed job is marked failed, and the import can be started again from the dashboard or the admin console. Without an LLM API key the system runs on the deterministic offline provider.
- **NFR-03 (Security & Zero Code Execution):** Ingested repositories are strictly treated as inert text. Under no circumstances does RepoGPT execute, compile, build, or run user repository scripts. Personal Access Tokens are encrypted at rest with Fernet (AES-128-CBC with HMAC-SHA256) and are never sent through the job queue.
- **NFR-04 (Scalability & Multi-Tenancy):** Backend API and Celery workers are stateless, sharing persistence across MongoDB 8, Redis 7, and ChromaDB. Data is partitioned by `repo_id`, and every repository-scoped endpoint checks the caller's role on that repository, answering 404 for anything they cannot access (covered by `test_tenant_isolation.py`).
- **NFR-05 (Usability & Accessibility):** Frontend UI must adhere to WCAG 2.1 AA standards, featuring light and dark themes (a header toggle; the first visit follows the system setting), short page transitions that respect reduced-motion settings, responsive layouts, labelled form fields, accessible dialogs (focus trap, Escape), and keyboard access (global `Cmd+K` / `Ctrl+K` command palette).
- **NFR-06 (Portability & Hardware Independence):** Core embedding generation uses `FastEmbed` ONNX CPU runtimes, eliminating mandatory GPU or CUDA hardware requirements for on-premise deployments.
- **NFR-07 (Auditability & Compliance):** All authentication events, administrative operations, repository deletions, and PR review publications must write immutable records to the `audit_logs` collection.
- **NFR-08 (Maintainability & Clean Architecture):** Layered architecture separating API routes (`app/api`), services (`app/services`), agent graphs (`app/agents`), persistence (`app/db`), schemas (`app/schemas`), and cross-cutting core (`app/core`).

### 2.5 System Constraints & Design Assumptions
- **Language Boundaries:** Functions, classes and imports are read in Python, TypeScript, JavaScript, Java, Go, C, C++, C#, PHP, Ruby and Rust. Calls between files are resolved most exactly in the first five. Best-effort token chunking applies to other plain-text formats.
- **Memory Ceiling:** Default Docker Compose development profile is configured to operate within 4GB RAM total system allocation.
- **Human Review Principle:** The automated PR review pipeline intentionally omits automated merge or commit capabilities; all findings require explicit human sign-off.

---

## 3. System Architecture & Engineering Design

### 3.1 High-Level Architecture Topology

```mermaid
flowchart TB
  subgraph Client_Layer ["Client Layer (Presentation)"]
    SPA["React 19 SPA (Vite, Tailwind v4, Zustand)"]
    CP["Command Palette (Cmd+K)"]
    GraphUI["React Flow & ELK Dependency Graph"]
  end

  subgraph Gateway_Layer ["Gateway & Reverse Proxy"]
    Caddy["Caddy 2 Reverse Proxy (Auto-HTTPS)"]
  end

  subgraph Application_Layer ["Application & Worker Layer"]
    FastAPI["FastAPI Backend (Python 3.12, Async)"]
    Celery["Celery Distributed Workers (Redis Broker)"]
    LangGraph["LangGraph StateGraph Agent Engine"]
  end

  subgraph Storage_Layer ["Data Persistence & Storage Layer"]
    Mongo[("MongoDB 8.0: Metadata, Users, Conversations")]
    Redis[("Redis 7.0: Celery Queue, Token Cache, Rate Limiting")]
    Chroma[("ChromaDB / FAISS: 384-d Vector Embeddings")]
    Disk[("Shared Volume: Repositories, BM25s, Snapshots")]
  end

  subgraph External_Services ["External Cloud Services"]
    GitHub["GitHub REST API (Tarballs, PRs, Webhooks)"]
    LLMs["LLM Providers (Gemini, Anthropic, OpenAI, Ollama)"]
  end

  SPA -->|HTTPS / SSE| Caddy
  Caddy -->|/api/*| FastAPI
  Caddy -->|Static Assets| SPA
  FastAPI -->|Enqueue Jobs| Redis
  FastAPI --> LangGraph
  FastAPI --> Mongo
  FastAPI --> Chroma
  FastAPI --> Disk
  Celery --> Redis
  Celery --> Mongo
  Celery --> Chroma
  Celery --> Disk
  Celery --> GitHub
  FastAPI --> GitHub
  LangGraph --> LLMs
  Celery --> LLMs
```

### 3.2 Deterministic Ingestion & AST Parsing Activity Flow

```mermaid
flowchart TD
  A([Start Ingestion: GitHub URL or ZIP]) --> B[Download Tarball / Safe Extract, links skipped]
  B --> C[Filter Files: .gitignore, Binary, Max 1 MB]
  C --> E{File Language?}
  E -->|Python, TS, JS, Java, Go, C, C++, C#, PHP, Ruby, Rust| F[Tree-Sitter AST Concrete Parsing]
  E -->|Other Supported| G[Fallback Line-Aware Window Chunking]
  F --> H[Extract Symbol Hierarchy: Classes, Functions, Calls]
  H --> D[Secret Redaction of file text]
  G --> D
  D --> I[Generate AST-Aligned Chunks from redacted text]
  I --> J[Compute 384-d Embeddings via FastEmbed]
  I --> K[Tokenize & Build BM25s Inverted Index]
  H --> L[Build NetworkX Dependency Graph & Run PageRank]
  J --> M[Persist ChromaDB Collection]
  K --> N[Persist BM25 Index to Storage]
  L --> O[Persist Graph Nodes & Edges to MongoDB]
  M & N & O --> P([Ingestion Complete: State Ready])
```

### 3.3 LangGraph Agentic RAG State Machine

```mermaid
stateDiagram-v2
  [*] --> QueryRouting: User Query Received

  state QueryRouting {
    [*] --> ClassifyIntent
    ClassifyIntent --> VectorOnly: Conceptual Question
    ClassifyIntent --> KeywordOnly: Identifier / Symbol Name
    ClassifyIntent --> HybridRerank: Complex Architectural / Call-Flow Question
  }

  QueryRouting --> HybridRetrieval: Route Dispatched

  state HybridRetrieval {
    [*] --> ParallelFetch
    ParallelFetch --> DenseSearch: ChromaDB (384-d Cosine)
    ParallelFetch --> SparseSearch: BM25s (Lexical Tokens)
    DenseSearch --> RRF_Merge: Reciprocal Rank Fusion
    SparseSearch --> RRF_Merge
    RRF_Merge --> CrossEncoder: Rerank Top 30 Candidates
    CrossEncoder --> TopK: Select Top 8 Context Chunks
  }

  HybridRetrieval --> ContextSufficiencyCheck: Evaluate Relevance

  state ContextSufficiencyCheck {
    [*] --> ScoreSufficiency
    ScoreSufficiency --> Sufficient: Score >= 0.30
    ScoreSufficiency --> Insufficient: Score < 0.30
    Insufficient --> QueryExpansion: HyDE / Query Reformulation
    QueryExpansion --> ParallelFetch: Re-retrieve Context
  }

  ContextSufficiencyCheck --> AnswerGeneration: Context Satisfied

  state AnswerGeneration {
    [*] --> Generate: LLM Answer With [S#] Citations
    Generate --> ParseCitations: Keep Only [S#] Pointing to Retrieved Sources
    ParseCitations --> VerifyGrounding: LLM Grounding Verdict on the Answer
    VerifyGrounding --> CalibrateConfidence: Compute 4-Factor Score
    CalibrateConfidence --> Deliver: Send Progressively via SSE
  }

  AnswerGeneration --> [*]: Final Response Delivered
```

### 3.4 Context-Aware PR Review Sequence

```mermaid
sequenceDiagram
  autonumber
  actor User as Developer / Reviewer
  participant API as FastAPI Backend (review service)
  participant AST as Tree-Sitter & Graph Store
  participant LLM as LangGraph Review Agent
  participant GH as GitHub REST API

  User->>API: Submit PR URL / Upload .diff (or GitHub webhook with auto_review on)
  API->>API: Parse Unified Diff (unidiff), apply to indexed snapshot
  API->>AST: Map Diff Hunks to Changed Symbols
  AST->>API: Files that import/call the changed file (1-hop), related tests, conventions
  API->>API: Run Ruff on changed Python files (E9, F, B, S rules)
  API->>LLM: Invoke Review StateGraph (Diff + Context + Linter Output)
  LLM->>API: Structured Findings (Severity, File, Line, Suggestion)
  API->>User: Review Dashboard (findings pending triage)
  User->>API: Accept / Reject / Edit Findings
  User->>API: Trigger Publish to GitHub
  API->>GH: POST /repos/{owner}/{repo}/pulls/{number}/reviews
  GH-->>User: Review Comments Visible on GitHub PR
```

### 3.5 Data Models & MongoDB Schemas

RepoGPT persists state into MongoDB 8 utilizing typed Pydantic models. Core collections include:

```
+----------------------------------------------------------------------------------------------------+
|                                    MONGODB COLLECTION SCHEMAS                                      |
+-------------------+--------------------------------------------------------------------------------+
| Collection Name   | Primary Fields & Types                                                         |
+-------------------+--------------------------------------------------------------------------------+
| users             | _id, email (unique), password_hash (Argon2id), name, role ("user" | "admin"),   |
|                   | is_active, github_pat_encrypted (Fernet), failed_login_count, locked_until,    |
|                   | api_token {hash, last4}, password_reset {token_hash, expires_at}               |
+-------------------+--------------------------------------------------------------------------------+
| sessions          | token_hash (SHA-256 of refresh token), family_id, user_id, expires_at (TTL),   |
|                   | replaced_by, revoked_at  (refresh rotation with reuse detection)               |
+-------------------+--------------------------------------------------------------------------------+
| repositories      | _id, owner_id, source {type, owner, name, ref}, commit_sha, status, stats,     |
|                   | embedding {provider, model}, indexed_with {version}, settings {auto_review,    |
|                   | auto_sync, commit_status, extra_ignore_patterns}                               |
+-------------------+--------------------------------------------------------------------------------+
| repo_members      | repo_id, user_id, role ("viewer" | "editor" | "owner")                         |
+-------------------+--------------------------------------------------------------------------------+
| files             | repo_id, path, language, kind, loc, card, imports, redaction_count,            |
|                   | metrics {pagerank, fan_in, fan_out, in_cycle}  (content stays on disk)         |
+-------------------+--------------------------------------------------------------------------------+
| symbols / chunks  | repo_id, path, name/kind/lines (symbols); redacted text, embed_text (chunks)   |
+-------------------+--------------------------------------------------------------------------------+
| graph_edges       | repo_id, source (file), target (file), type ("imports" | "calls")              |
+-------------------+--------------------------------------------------------------------------------+
| conversations     | repo_id, extra_repo_ids, user_id, title, message_count, share_token            |
| messages          | conversation_id, role, content, sources, citations, confidence, route, usage   |
+-------------------+--------------------------------------------------------------------------------+
| reviews           | repo_id, user_id, source {type, pr_url, pr_number}, status, risk_level,        |
|                   | findings[] (status pending/accepted/rejected/edited), published_to_github      |
+-------------------+--------------------------------------------------------------------------------+
| benchmarks /      | questions with expected files and symbols; per-run strategy metrics and        |
| eval_runs         | per-question results                                                           |
+-------------------+--------------------------------------------------------------------------------+
| audit_logs        | actor_id, action, target_type, target_id, ip, created_at (TTL 180 days)        |
+-------------------+--------------------------------------------------------------------------------+
```

---

## 4. Mathematical Formulations & Algorithmic Foundations

### 4.1 Reciprocal Rank Fusion (RRF)
To unify disparate scoring scales between dense cosine vector similarity ($\in [-1, 1]$) and sparse BM25 scores ($\in [0, \infty)$), RepoGPT implements Cormack et al.'s Reciprocal Rank Fusion:

$$RRF\_Score(d \in D) = \sum_{m \in M} \frac{1}{k + r_m(d)}$$

Where:
- $M$ is the set of retrieval models ($M = \{\text{Dense Vector}, \text{BM25s}\}$).
- $r_m(d)$ represents the ordinal rank of document $d$ within retriever $m$ (1-indexed).
- $k$ is the smoothing constant set to $k = 60$ (mitigating rank sensitivity for top-tier candidates).

### 4.2 Four-Factor Confidence Calibration
Every generated answer gets a confidence score $C \in [0.0, 1.0]$ (`backend/app/services/chat/confidence.py`):

$$Confidence = 0.35\,R + 0.20\,C + 0.15\,K + 0.30\,G$$

1. **$R$ (Retrieval relevance):** mean relevance of the cited sources (or the top 3 if none are cited). When reranking ran, a source's relevance comes from its cross-encoder probability $p$, moved and widened because the reranker learned on web pages and gives right code low values: $\sigma\left((\ln\frac{p}{1-p} + 5)/1.5\right)$. Otherwise it is its normalised fusion score (its RRF score divided by the best score achievable from the retrievers that ran, so 1.0 means ranked first by all of them).
2. **$C$ (Citation validity):** $\frac{|\text{citations pointing to a retrieved source}|}{|\text{citations emitted}|}$.
3. **$K$ (Citation coverage):** fraction of paragraphs and list items that carry at least one valid citation.
4. **$G$ (Grounding):** an LLM verdict on the whole answer against the sources: supported = 1.0, partial = 0.5, unsupported = 0. If the check is disabled or fails, $G$ is left out and the other weights are renormalised ($0.35/0.70$, $0.20/0.70$, $0.15/0.70$).

When retrieval is judged insufficient (mean relevance of the top 3 below 0.30 after the reformulation attempt), the score is capped at 0.35. Labels: High $\ge 0.75$, Medium $\ge 0.50$, otherwise Low. These weights are design choices. Measured on 220 TaskFlow answers, the calibration error (ECE) is 0.09–0.20, so the label is a useful hint but not a probability (§6.1).

### 4.3 Information Retrieval & Calibration Metrics
During benchmarking, the evaluation harness calculates:

- **Mean Reciprocal Rank (MRR):**
  $$MRR = \frac{1}{|Q|} \sum_{i=1}^{|Q|} \frac{1}{\text{rank}_i}$$
- **Normalized Discounted Cumulative Gain (nDCG@K):**
  $$DCG@K = \sum_{i=1}^K \frac{2^{rel_i} - 1}{\log_2(i + 1)}, \quad nDCG@K = \frac{DCG@K}{IDCG@K}$$
- **Expected Calibration Error (ECE):**
  $$ECE = \sum_{b=1}^B \frac{|B_b|}{N} |\text{acc}(B_b) - \text{conf}(B_b)|$$

---

## 5. Technology Stack & Architectural Trade-off Analysis

```
+--------------------------------------------------------------------------------------------------------------+
|                                    TECHNOLOGY STACK COMPARISON MATRIX                                        |
+--------------------+-------------------+-----------------------+---------------------------------------------+
| Layer              | Selected Choice   | Alternative Evaluated | Engineering Justification                   |
+--------------------+-------------------+-----------------------+---------------------------------------------+
| Backend Framework  | FastAPI           | Django, Flask         | Native async/await event loop, Pydantic v2  |
|                    | (Python 3.12)     |                       | auto-validation, high SSE streaming speed.  |
| Agent Orchestration| LangGraph         | LlamaIndex Workflows, | Cyclic state graph semantics, fine-grained  |
|                    | StateGraph        | AutoGen               | state persistence, sufficiency re-routing.  |
| Metadata Storage   | MongoDB 8.0       | PostgreSQL + JSONB    | Flexible schema for nested AST symbols and  |
|                    | (AsyncMongoClient)|                       | graph nodes; high throughput document write.|
| Vector Database    | ChromaDB + FAISS  | Pinecone, Milvus      | Dual support: local embedded FAISS or       |
|                    | (Dual Interface)  |                       | containerized Chroma; zero cloud dependency.|
| Lexical Search     | bm25s             | Elasticsearch, Tantivy| Lightweight in-memory/disk inverted index   |
|                    | (Code Tokenizer)  |                       | tailored for camelCase/snake_case tokens.   |
| Embeddings Engine  | FastEmbed (ONNX)  | PyTorch SentenceTrans.| CPU inference without CUDA or PyTorch in the|
|                    | 384-d bge-small   |                       | container image.                            |
| Code AST Parsing   | Tree-sitter       | ANTLR, PyCG           | Concrete incremental syntax trees across 11 |
|                    | Language Packs    |                       | languages with microsecond parse times.     |
| Frontend Framework | React 19 + Vite   | Next.js, Nuxt         | Fast client-side SPA rendering; instant HMR |
|                    | TypeScript Strict |                       | dev experience; optimized Docker static build|
| UI Styling System  | Tailwind CSS v4   | CSS Modules, MUI      | Modern utility-first CSS; strict responsive |
|                    | Lucide Icons      |                       | layout; high-contrast light and dark themes.|
+--------------------+-------------------+-----------------------+---------------------------------------------+
```

---

## 6. Empirical Results & Benchmark Validation

### 6.1 Search and answer benchmark (TaskFlow, 44 questions; psf/requests, 15)
**Measured on 24 December 2026.** Every question was asked with each of the five search methods, and the model wrote every answer. Full tables are in [`docs/report/results/report.md`](docs/report/results/report.md) (TaskFlow) and [`docs/report/results-psf/report.md`](docs/report/results-psf/report.md) (psf/requests), with one row per question in `results.csv` and `results.json`. The earlier results and every change since then are in [docs/evaluation.md §5](docs/evaluation.md).

Setup: answers by the local `repogpt-qwen3.5` model (Qwen3.5 4B on Ollama, 8k context); embeddings `jinaai/jina-embeddings-v2-base-code`; the fine-tuned reranker (`repogpt/rerank`, top 30 candidates). Everything ran on one laptop with an NVIDIA RTX 3050 (4 GB), one question at a time, so the times include the local model.

Each answer gets two scores. **Strict**: the answer mentions at least 60% of the question's required terms and cites a right file, or mentions at least 80% of them. **Correct** also accepts a "where is X" answer that names the right file. Both are automatic checks; no person or AI judge has read the answers.

**TaskFlow** (run `6b2c320ec2de99d7f7cd186f`, 220 answers):

| Search method | Right file first (Hit@1) | Right file in top 5 | MRR | Citation precision | Strict | Correct | ECE | Time per answer (p50) |
|---|---|---|---|---|---|---|---|---|
| Words only (keyword) | 0.70 | 0.95 | 0.81 | 0.65 | 0.89 | 0.91 | 0.214 | 3.8 s |
| Meaning only (vector) | 0.86 | 1.00 | 0.93 | 0.68 | 0.98 | **1.00** | 0.314 | 4.4 s |
| Words + meaning (hybrid) | 0.77 | 0.98 | 0.87 | 0.66 | 0.95 | 0.98 | 0.282 | **3.7 s** |
| Hybrid + reranker | 0.80 | 1.00 | 0.88 | 0.74 | 0.93 | 0.98 | 0.250 | 4.6 s |
| Auto (router picks) | 0.80 | 1.00 | 0.88 | 0.69 | 0.93 | 0.98 | 0.234 | 4.5 s |

**psf/requests** (run `6b2c38e46d6f1e6473bf9ec6`, 75 answers; a real repository; its questions were used only to set the limit for weak evidence):

| Search method | Hit@1 | Right file in top 5 | MRR | Citation precision | Strict | Correct | Time (p50) |
|---|---|---|---|---|---|---|---|
| Words only (keyword) | 0.40 | 0.73 | 0.52 | 0.32 | 0.73 | 0.87 | 6.6 s |
| Meaning only (vector) | 0.73 | 0.87 | 0.78 | 0.56 | 0.80 | 0.87 | 6.8 s |
| Words + meaning (hybrid) | 0.53 | 0.87 | 0.67 | 0.54 | 0.73 | 0.87 | 6.7 s |
| Hybrid + reranker | **0.87** | **0.93** | **0.90** | **0.58** | 0.80 | 0.87 | 7.4 s |
| Auto (router picks) | 0.80 | 0.93 | 0.85 | 0.56 | 0.80 | 0.87 | 8.6 s |

**The model before and now.** Until December the answers came from `qwen2.5-coder:3b`. Both models got the same questions, the same search results (hybrid) and the same scoring:

| Questions | Qwen2.5-Coder 3B, correct | Qwen3.5 4B, correct | Time per answer (p50) |
|---|---|---|---|
| TaskFlow and psf/requests (59) | 51 (86%) | **56 (95%)** | not compared |
| Flask (14, new) | 5 (36%) | **9 (64%)** | 4.0 → 7.8 s |
| HTTPX (14, new) | 7 (50%) | **8 (57%)** | 3.1 → 6.9 s |
| gorilla/mux (14, new) | 5 (36%) | **10 (71%)** | 4.6 → 8.5 s |

How to read it:
- **The larger model explains better.** On TaskFlow, "explain" questions went from 70% to 93% correct, "how does a request flow" from 53% to 90% and architecture from 72% to 92% (all search methods together; the search also improved a little in between).
- **It is slower.** A typical answer now takes about 4 seconds on TaskFlow and 7 to 9 seconds on larger repositories, roughly twice as long as before or more. The chat needs a few seconds more, because it also rewrites follow-up questions and checks the finished answer against the code (§7.3.1).
- **Expect less on an unknown repository.** The three new question sets are the fairest check: they had not been used to improve RepoGPT before this run, and the reranker, which was trained on these projects, is off here. 27 of 42 answers are correct (17 with the old model). "Where is X" works (8 of 9), "how does it flow" is the weak spot (7 of 15).
- **psf/requests did not get better.** The best result was 0.93 with the old model and is 0.87 now. With 15 questions, that is one question.
- **The right file is nearly always found** on TaskFlow (95–100% in the top 5). On psf/requests, the reranker puts it first more often.
- **Confidence is a hint, not a probability.** On TaskFlow it is now too low (about 0.71 on average, although 97% of the answers are correct); on the three new repositories it fits better (0.67 and 64%). It is therefore left as it is.
- **Question types are recognised better now.** The app sorts questions into types such as "where is" and "how does it flow", and Auto uses the type to choose how to search. New rules get 68 of 80 questions about other projects right (85%), the old ones 29 (36%). The Auto rows above were measured with the old rules. Details: [docs/evaluation.md §5.7](docs/evaluation.md).
- **The search for flow and architecture questions is better.** Tests and changelogs no longer take places among the sources, and architecture questions also get overviews of the longest source files. Where the sources changed, 44 of 54 answers were right (39 before). This was measured after the tables above. Details: [docs/evaluation.md §5.8](docs/evaluation.md).
- **Answers to "what happens step by step" questions are better.** Below the sources, the AI now sees which functions the found code calls, in order. On 31 questions about unfamiliar projects, 15 answers were right (11 before), at the same speed. Half are still not right, so check these answers against the sources. Details: [docs/evaluation.md §5.9](docs/evaluation.md).
- **Limits:** few questions, most of them "where is X"; the scoring looks for expected words and files, so a person should also read a sample of the answers.

Reproduce: import the TaskFlow sample, then `make eval REPO_ID=<its id>` and `make eval-report` (see [docs/evaluation.md](docs/evaluation.md)).

### 6.2 PR review on seeded patches
`eval/patches/` holds 20 changes to the TaskFlow sample: 16 with one bug each (Python, Go, TypeScript and Java) and 4 without a bug, which must not be reported. Without an LLM key the review graph uses a **rule-based offline reviewer** whose patterns were written for the first 6; it finds those 6 within the harness's ±3-line tolerance. That result checks the pipeline end to end but is **not** evidence of general review quality.

**With a local model, measured on 24 December 2026** on all 20 patches, with the same steps as a real review. Both models had to answer in the exact form RepoGPT expects:

| Model | Bugs found | Found with the right category | Findings on a real bug | Findings in total | Patches without a bug that were flagged | Time for all 20 |
|---|---|---|---|---|---|---|
| Qwen3.5 4B (current) | **14 of 16 (88%)** | 10 of 16 (63%) | 81% | 36 | 4 of 4 | 177 s |
| Qwen2.5-Coder 3B (before) | 13 of 16 (81%) | 10 of 16 (63%) | 81% | 16 | **3 of 4** | 81 s |

"Found" means that a finding points at the right lines (±3), not that a person confirmed its text. **Both models raise false alarms:** they reported something in nearly every patch without a bug. Use the findings as hints for a human reviewer, not as a verdict. A larger hosted model (set `LLM_PROVIDER`) has not been measured.

**Long files:** the local model can read about 8,000 tokens at once. RepoGPT reviews a longer change to one file in parts, so a problem that is only visible when two distant parts are read together can be missed. Lines that could not be reviewed are listed in the result.

---

## 7. Installation, Reproduction & Operations Guide

### 7.1 Prerequisites
- **Operating System:** Linux (Ubuntu 22.04+), macOS (13+), or Windows 11 with WSL2 / PowerShell.
- **Container Runtime:** Docker Engine 24+ and Docker Compose v2.
- **Local Dev Runtimes (if running natively):** Python 3.12+, Node.js 22+, Git.

### 7.2 Quickstart in 4 Steps

```bash
# 1. Clone the repository
git clone https://github.com/hsinha2004/RepoGPT.git
cd RepoGPT

# 2. Generate cryptographically secure secrets and .env configuration
make setup

# 3. Launch all services via Docker Compose
make dev

# 4. Seed system administrator and sample TaskFlow repository
make seed
```
Access the application at `http://localhost:5173`. Sign in with the administrator credentials generated during `make setup`.

### 7.3 Environment Configuration Reference

All settings are managed via `.env` (validated by Pydantic Settings at startup):

| Variable | Description | Default / Options |
|---|---|---|
| `LLM_PROVIDER` | Active LLM inference provider (falls back to `fake` when no API key is set) | `gemini`, `anthropic`, `openai`, `groq`, `openrouter`, `ollama`, `openai_compatible`, `fake`. An unknown name stops the app at start. |
| `LLM_API_KEY` | Remote LLM provider API key | Required for remote APIs; empty for `ollama` / `fake` |
| `LLM_MODEL` | Primary reasoning model name | empty: a current model of the provider is used (listed in `.env.example`) |
| `EMBEDDING_PROVIDER` | Vector embedding engine | `fastembed` (ONNX CPU default), `openai`, `gemini`, `fake` |
| `EMBEDDING_MODEL` | Embedding model identifier (used for new repositories; each repository keeps the model it was indexed with) | `BAAI/bge-small-en-v1.5` (384-d) |
| `RERANKER_PROVIDER` | Model that puts the best search results first | `fastembed`, `fake`, or `none` (saves memory and time; results are a little worse on large repositories) |
| `VECTOR_STORE` | Primary vector database | `chroma` (Containerized) or `faiss` (File-based) |
| `EMBEDDING_MODEL_PATH` / `RERANKER_MODEL_PATH` | Folders of fine-tuned ONNX models (see `training/README.md`) | empty (use the downloaded models) |
| `TUNED_PARAMS_PATH` | Search settings and confidence calibration learned by `app.services.eval.tune` | empty |
| `FEATURE_PR_REVIEW` | Enable the Phase 2 code review API (all review routes return 404 when off) | `true` or `false` |
| `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, … | Email account that sends password reset links | empty: "Forgot password?" says that the server cannot send email |
| `GITHUB_WEBHOOK_SECRET` | Secret for the GitHub webhook (automatic sync and reviews) | generated by `make setup` |
| `DEFAULT_QUOTA_…_PER_DAY` | Daily limits per user: questions, imports, syncs, reviews and tokens | see `.env.example` |
| `JWT_SECRET` | Signing secret for access tokens (the app refuses to start in production with the placeholder) | generated by `make setup` |
| `MONGODB_URI` | MongoDB connection URI (optional; built from `MONGO_*` values if empty) | empty |
| `REDIS_URL` | Redis URL (optional; built from `REDIS_*` values if empty; db 0 broker, db 1 cache) | empty |

Put comments in `.env` on their own lines: Docker takes text behind an empty value as the value.

After an update, run `docker compose exec api python -m app.scripts.reindex`. It builds the search index again for repositories whose index was made by an older version, and says `Nothing to do` otherwise.

### 7.3.1 Run fully local (no API key)

RepoGPT can answer with a small model on your own machine through [Ollama](https://ollama.com). With an NVIDIA GPU of 4 GB, `qwen3.5:4b` fits. In the chat, the first words appear after about 4 to 6 seconds and the checked answer is complete after 8 to 15; the first question after a break takes about 10 seconds longer, because Ollama loads the model. It is weaker than a large hosted model, but no code leaves the machine and there are no rate limits.

1. Install Ollama for Windows, macOS or Linux.
2. Create RepoGPT's model: Qwen3.5 4B without its image part, which RepoGPT never uses, and with an 8k context window, so the code snippets aren't cut off. The first time, Ollama downloads 3.3 GB. On Windows, use Git Bash:
   ```bash
   bash deploy/ollama/create.sh
   ```
3. In `.env` set `LLM_PROVIDER=ollama`, `LLM_BASE_URL=http://host.docker.internal:11434/v1`, `LLM_MODEL=repogpt-qwen3.5`, `LLM_FAST_MODEL=repogpt-qwen3.5`, `LLM_TIMEOUT_SECONDS=180`, then recreate the containers.
4. **Switch off Ollama's prompt store.** Ollama keeps past prompts in normal memory, up to 8 GB (about 200 MB per question), until the model has been idle for 5 minutes. This model gains nothing from it. On Windows run `setx LLAMA_ARG_CACHE_RAM 0` once, then quit and start Ollama; on Linux and macOS set the same variable for the Ollama service.

On a weaker computer, the smaller `qwen2.5-coder:3b` is about twice as fast, but its answers to "explain" and "how does it flow" questions are clearly worse (§6.1): `ollama pull` it, create a copy with `PARAMETER num_ctx 8192`, and put its name in `.env`.

To fine-tune the search models and calibrate the confidence score on your own data, see [training/README.md](training/README.md).

**Measured results of the fine-tuning (1 December 2026).** Training data: 2,836 question/code pairs from pallets/flask, encode/httpx and gorilla/mux (none from TaskFlow). Test: the 30 TaskFlow benchmark questions, which the models never saw.

| Search on TaskFlow | MRR | Right file in top 5 |
|---|---|---|
| Words + meaning (jina embedder), no reranker | 0.827 | 95.0% |
| + stock reranker (`ms-marco-MiniLM-L-6-v2`) | 0.797 | 98.3% |
| + **fine-tuned reranker** | **0.876** | **99.2%** |

| Meaning-only search on TaskFlow | MRR | Right file in top 5 |
|---|---|---|
| jina-embeddings-v2-base-code (current) | 0.933 | 98.3% |
| bge-small-en-v1.5, stock | 0.900 | 96.7% |
| bge-small-en-v1.5, fine-tuned | 0.836 | 97.2% |

The fine-tuned reranker is worth using (`RERANKER_MODEL=repogpt/rerank`, `RERANKER_MODEL_PATH=/models/finetuned/repogpt-rerank`). The fine-tuned embedder improved on held-out pairs from its own training repositories (MRR 0.826 → 0.929) but lost on unseen code, most likely because the generated training questions are repetitive, so jina stays. A grid search of the fusion settings (`app.services.eval.tune search`) did not beat the defaults on the 10 held-out questions (MRR 0.850 both), so `TUNED_PARAMS_PATH` stays empty.

Confidence calibration (2 December 2026): a TaskFlow run that wrote answers with the local `qwen2.5-coder:3b` model scored 73% correct answers (MRR 0.876, right file in top 5 for every question) but a poor calibration error (ECE 0.237): eleven answers rated about 26% confident were 73% right. Fitting `app.services.eval.tune calibrate` on 20 questions made the 10 held-out questions worse (ECE 0.265 → 0.311); 30 answers are too few for an isotonic fit, so no calibration is enabled. A larger answer set (more benchmark questions or several runs) is needed before this is worth turning on.

Rechecked on 4 December 2026 with 220 TaskFlow answers: the raw confidence is better calibrated (ECE 0.09–0.20), but fitting on 20 questions still made the 24 held-out questions worse (ECE 0.116 → 0.131), so calibration stays off. With the new model (24 December 2026) the confidence is too low on TaskFlow but about right on the three new repositories (§6.1), so a fit on TaskFlow would make it too sure of itself elsewhere.

Reranker candidate count (`RERANK_TOP_N`, 2 December 2026, retrieval only, words + meaning, double-checked):

| Candidates | TaskFlow MRR / right file in top 5 / time | psf/requests v2.32.3 MRR / top 5 |
|---|---|---|
| 30 (kept) | 0.876 / 100% / 5.6 s | 0.856 / 93% |
| 20 | — | 0.742 / 80% |
| 15 | 0.879 / 100% / 1.9 s | 0.742 / 80% |

Fewer candidates are much faster and fine on the small TaskFlow repository, but on psf/requests the right file is often ranked 16th–30th before reranking, so `RERANK_TOP_N` stays at 30. The psf/requests benchmark needs psf/requests v2.32.3 imported (`psf/requests`, ref `v2.32.3`); asked against another repository every question scores 0.

### 7.4 Quality Gates & Automated Verification

Execute full quality checks locally prior to committing:

```bash
# Execute unit and integration tests (Backend pytest + Frontend vitest)
make test

# Execute code formatting and linting (Ruff check + ESLint)
make lint

# Execute strict static type checking (mypy + tsc --noEmit)
make typecheck

# Run system health doctor (Ports, storage volumes, container status)
make doctor

# Browser tests of every page at desktop and phone width (needs the dev stack running).
# They fail on any console error or failed API call. CI runs them with fake AI models.
cd frontend && npm run test:e2e
```

The first run signs up `e2e-check@example.com` and imports the TaskFlow sample; set `E2E_EMAIL` / `E2E_PASSWORD` to use an existing account, `E2E_SEND_CHAT=0` to skip the tests that use the AI model, and `E2E_ADMIN_PASSWORD` to test the administration page too. Each run imports up to four small projects, so raise `DEFAULT_QUOTA_INGESTIONS_PER_DAY` when you run it often. The suite sends more than the default 120 requests a minute, so for local runs set `RATE_LIMIT_PER_MINUTE=2000` and `RATE_LIMIT_AUTH_PER_MINUTE=100` in `.env` (as CI does) and restart the API, or tests fail with "Too many requests".

---

## 8. Documentation Index & Project Report Artifacts

Comprehensive engineering documentation and diagram sources are indexed in the repository:

- [**Complete System Specification (SPEC.md)**](docs/SPEC.md): 120KB technical build specification covering milestones M1 to M20.
- [**Architectural Overview & LangGraph Topology**](docs/architecture.md): In-depth state transitions and memory management.
- [**REST API & SSE Protocol Reference**](docs/api.md): Complete OpenAPI endpoint documentation and streaming events.
- [**Production Deployment & Hardening Guide**](docs/deployment.md): AWS EC2 setup, SSL termination, and disaster recovery.
- [**Evaluation Methodology & Mathematical Proofs**](docs/evaluation.md): Metric definitions, calibration curves, and reproduction steps.
- [**Security Threat Model & STRIDE Analysis**](docs/security.md): Threat mitigation, secret redaction, and token protection.
- [**Mermaid Report Diagrams Collection**](docs/report/):
  - [System Architecture Diagram](docs/report/system-architecture.mmd)
  - [Component Architecture](docs/report/component.mmd)
  - [Ingestion Activity Flowchart](docs/report/ingestion-activity.mmd)
  - [LangGraph Q&A Agent Flow](docs/report/qa-langgraph.mmd)
  - [Context-Aware Review Flow](docs/report/review-flow.mmd)
  - [Chat Streaming Sequence](docs/report/chat-sequence.mmd)
  - [Data Model & Entities](docs/report/data-model.mmd)
  - [Container Deployment Topology](docs/report/deployment.mmd)
  - [Engineering Methodology Flow](docs/report/methodology.mmd)
  - [Use Case Actor Model](docs/report/use-case.mmd)

---

## 9. Scholarly References (IEEE Format)

1. P. Lewis et al., "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks," in *Advances in Neural Information Processing Systems (NeurIPS)*, vol. 33, pp. 9459–9474, 2020.
2. Z. Feng et al., "CodeBERT: A Pre-Trained Model for Programming and Natural Languages," in *Findings of the Association for Computational Linguistics (EMNLP)*, pp. 1536–1547, 2020.
3. D. Guo et al., "GraphCodeBERT: Pre-training Code Representations with Data Flow," in *International Conference on Learning Representations (ICLR)*, 2021.
4. Y. Gao et al., "Retrieval-Augmented Generation for Large Language Models: A Survey," *arXiv preprint arXiv:2312.10997*, 2023.
5. S. Robertson and H. Zaragoza, "The Probabilistic Relevance Framework: BM25 and Beyond," *Foundations and Trends in Information Retrieval*, vol. 3, no. 4, pp. 333–342, 2009.
6. G. V. Cormack, C. L. A. Clarke, and S. Buettcher, "Reciprocal Rank Fusion Outperforms Condorcet and Individual Rank Learning Methods," in *Proc. 32nd International ACM SIGIR Conference on Research and Development in Information Retrieval*, pp. 758–759, 2009.
7. L. Gao, Z. Dai, and J. Callan, "Precise Zero-Shot Dense Retrieval without Relevance Labels (HyDE)," in *Proc. 61st Annual Meeting of the Association for Computational Linguistics (ACL)*, 2023.
8. R. Nogueira and K. Cho, "Passage Re-ranking with BERT," *arXiv preprint arXiv:1901.04085*, 2019.
9. Tree-sitter Authors, "An Incremental Parsing System for Programming Tools," *Tree-sitter Documentation*, 2024. [Online]. Available: https://tree-sitter.github.io/tree-sitter/
10. LangChain Inc., "LangGraph: Building Stateful Multi-Actor Applications with LLMs," 2024. [Online]. Available: https://langchain-ai.github.io/langgraph/

---

## 📜 License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.  
Copyright (c) 2026 Harsh Sinha & Anshuman Patel.
