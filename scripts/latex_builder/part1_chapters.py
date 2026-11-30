# -*- coding: utf-8 -*-
"""Part I Chapters for RepoGPT Major Project Report."""

def get_part1():
    return r"""% =========================================================
% PART I: PROJECT REPORT
% =========================================================
\newpage
\pagenumbering{arabic}
\setcounter{page}{1}

% ---------------------------------------------------------
% CHAPTER 1: INTRODUCTION
% ---------------------------------------------------------
\chapter{Introduction}

\section{Background and Problem}
In modern software engineering, software systems are large, distributed, and evolve at a rapid pace. A large field study of professional developers found that about 58\% of their time goes to program comprehension rather than authoring new features [30]. When engineers join a new engineering team or when developers contribute to complex open-source ecosystems, this onboarding cognitive friction translates into weeks of lost productivity and delayed release cycles.

\vspace{0.2cm}
General-purpose Large Language Models (LLMs) have demonstrated impressive coding aptitude. However, when applied naively to private, proprietary codebases, they present fatal limitations. First, off-the-shelf models exhibit hallucinations: they invent plausible-sounding function signatures, non-existent configuration keys, and obsolete imports because they lack real-time access to the active codebase [4]. Second, complex repositories span hundreds of thousands of lines of code, exceeding the effective attention limits of large context windows. Third, conversational assistants provide prose explanations without line-level provenance, making it difficult for engineers to verify assertions. Fourth, in continuous integration (CI) workflows, conventional static linters detect superficial syntax or style rules but fail to reason about multi-file behavioral changes, caller blast radius, or semantic regression vulnerabilities in pull requests.

\begin{problembox}
Software engineers spend more than half of their working time understanding code they did not write [30]. Standard conversational AI tools suffer from hallucinated API contracts, context window saturation, and a lack of verifiable line-level citations linking explanations to source code. Furthermore, conventional code review tools remain context-blind, failing to analyze cross-file blast radiuses and subtle logic regressions introduced in pull requests.
\end{problembox}

\section{Objectives}
RepoGPT was engineered with nine concrete, measurable objectives:
\begin{enumerate}[leftmargin=2em]
  \item \textbf{Deterministic Multi-Language Parsing:} Ingest public/private GitHub repositories and ZIP archives, extracting Concrete Syntax Trees (CST) across five core programming languages without compiling or executing user code.
  \item \textbf{Multi-Tier Indexing:} Generate dense 384-d vector embeddings, sparse code-aware BM25 lexical indices, and NetworkX dependency graphs per repository snapshot.
  \item \textbf{Agentic Query Routing:} Adaptively route natural-language developer queries between keyword, dense vector, and hybrid strategies based on query intent.
  \item \textbf{Context Sufficiency \& Re-querying:} Formally score retrieved context relevance ($\ge 0.30$) and trigger Hypothetical Document Embeddings (HyDE) query expansion upon retrieval deficit.
  \item \textbf{Strict Inline Citations:} Enforce verifiable $[S\#]$ citations in generated answers, mapping each claim to exact file paths and line ranges and removing citations that point to no retrieved source.
  \item \textbf{Four-Factor Confidence Calibration:} Compute an explainable composite confidence score based on retrieval relevance, citation validity, question coverage, and factual grounding.
  \item \textbf{Structural Architecture Visualization:} Construct interactive dependency graphs rendering caller chains, PageRank centrality, degree distributions, and circular import cycles.
  \item \textbf{Context-Aware PR Review:} Parse git diff hunks, map them to changed symbols, retrieve code from dependent files (1-hop), run sandboxed static analysis, and categorize defects by severity.
  \item \textbf{Human-in-the-Loop Triage \& Publishing:} Provide granular triage controls (Accept, Reject, Edit) and publish approved review comments directly to GitHub PR threads.
\end{enumerate}

\section{Scope}
\noindent\textbf{In scope.} Git repositories and source archives in Python, TypeScript, JavaScript, Java, and Go; AST extraction of classes, functions, and import statements; entropy-based secret redaction; hybrid RRF retrieval ($k=60$) with cross-encoder reranking; LangGraph stateful multi-step reasoning; automated onboarding overview synthesis; interactive dependency graph visualization; pull request diff parsing and human-in-the-loop triage; and deployment as a containerized multi-tier stack with Caddy auto-TLS.

\vspace{0.2cm}
\noindent\textbf{Out of scope.} RepoGPT is not an automated code execution sandbox or compiler. It strictly does not build, run tests, or execute user repository code. In Phase 2 PR reviews, RepoGPT never merges pull requests, creates branches, or commits code changes autonomously; all actions require human approval.

\section{Our Contribution}
While vector databases and RAG concepts exist individually, RepoGPT introduces an integrated, verifiable engineering architecture tailored specifically for code intelligence:
\begin{itemize}[leftmargin=1.5em]
  \item \textbf{Deterministic AST Chunking with Header Enriched Context:} Unlike naive text splitters that break syntax boundaries, RepoGPT slices code at symbol boundaries (classes, functions), prepending module paths and signature cards to maintain semantic clarity.
  \item \textbf{Hybrid Reciprocal Rank Fusion ($k=60$) with Neural Reranking:} Combining sparse lexical tokens (BM25s with code-token splitting) and dense 384-d semantic representations (FastEmbed bge-small), refined by a cross-encoder reranker.
  \item \textbf{LangGraph Cyclic Agent with Context Sufficiency Check:} A 10-node state machine that evaluates retrieved context sufficiency and automatically executes HyDE query reformulation when context is inadequate.
  \item \textbf{Verifiable Inline Citation \& Confidence Calibration Pipeline:} A post-processor that keeps only $[S\#]$ references pointing to a retrieved source, runs an LLM grounding check, and calculates a calibrated scalar confidence score ($0.35R + 0.20C + 0.15K + 0.30G$).
  \item \textbf{Blast-Radius PR Review with Human Sign-off:} An automated PR review pipeline that maps touched lines to AST symbols, retrieves code from files that depend on the changed file, runs Ruff, and presents structured findings for human review prior to GitHub publishing.
  \item \textbf{Zero-Key Offline Execution Mode:} Fully functional local execution using CPU-based FastEmbed ONNX models and deterministic mock providers, requiring zero paid external API keys.
\end{itemize}

\section{Organisation of the Report}
The remainder of this report is organized as follows: Chapter 2 reviews foundational academic literature and existing tools; Chapter 3 discusses requirement analysis and feasibility; Chapter 4 presents the high-level system architecture and security design; Chapter 5 details technical implementation and user interfaces; Chapter 6 reports empirical benchmark evaluation results and system latency; and Chapter 7 concludes the report and discusses future directions. Part II contains the complete Software Requirements Specification (SRS).

% ---------------------------------------------------------
% CHAPTER 2: BACKGROUND STUDY
% ---------------------------------------------------------
\chapter{Background Study}

\section{Developer Cognitive Load and Code Understanding}
Davenport and Harris argue that analytical systems create value only when people act on their outputs [16]. For mission-critical engineering workflows, Rudin argued that when interpretable, explainable models perform on par with black-box architectures, interpretable systems must always be preferred [17]. Ribeiro et al. showed that explaining the evidence behind individual predictions helps people decide whether to trust a model [18]. In software development, an engineer deciding whether to merge a pull request or refactor an authentication module requires verifiable line-level citations, not ungrounded conversational prose.

\section{Methods We Build On}
Table 2.1 summarizes the foundational concepts from the academic literature and how RepoGPT incorporates each into its architecture.

\begin{table}[H]
\centering
\caption{Ideas from the literature and how RepoGPT uses them}
\begin{tabularx}{\textwidth}{|L{3.0cm}|X|X|}
\hline
\rowcolor{lightgray}
\textbf{Research Area} & \textbf{Foundational Literature} & \textbf{Implementation in RepoGPT} \\ \hline
Retrieval-Augmented Generation & Lewis et al. (NeurIPS 2020) [1]; Gao et al. (Survey 2023) [4] & Grounding LLM code synthesis on dynamic repository chunks instead of static parametric weights. \\ \hline
Bi-Modal Code Representations & Feng et al. (CodeBERT 2020) [2]; Guo et al. (GraphCodeBERT 2021) [3] & Using 384-d code-aware embeddings (bge-small-en-v1.5) to align natural-language queries with AST tokens. \\ \hline
Sparse Lexical Retrieval & Robertson and Zaragoza (BM25 2009) [5] & Exact matching of identifiers, error codes, and camelCase tokens via \texttt{bm25s} with path boosting. \\ \hline
Rank Aggregation & Cormack et al. (RRF 2009) [6] & Reciprocal Rank Fusion ($k=60$) combining BM25 lexical scores and dense cosine similarities. \\ \hline
Zero-Shot Query Expansion & Gao et al. (HyDE 2023) [7] & Hypothetical code document generation for query reformulation when sufficiency falls below 0.30. \\ \hline
Cross-Encoder Reranking & Nogueira and Cho (BERT Rerank 2019) [8] & Deep contextual cross-attention model scoring top 30 candidates down to top 8 context chunks. \\ \hline
Concrete Syntax Trees & Tree-sitter Authors (2024) [9] & Incremental concrete parsing across 5 languages extracting function and class hierarchies. \\ \hline
Cyclic State Machines & LangGraph Authors (LangChain 2024) [10] & Stateful cyclic graph orchestration for iterative retrieval, evaluation, and citation verification. \\ \hline
\end{tabularx}
\end{table}

\section{Existing Tools and the Gap}
Table 2.2 compares RepoGPT against existing code intelligence and review solutions available to software teams.

\begin{table}[H]
\centering
\caption{RepoGPT compared with existing tools}
\begin{tabularx}{\textwidth}{|X|C{2.6cm}|C{2.6cm}|C{2.6cm}|C{2.6cm}|}
\hline
\rowcolor{lightgray}
\textbf{Capability} & \textbf{General LLMs (ChatGPT/Claude)} & \textbf{IDE Copilots (Inline Auto)} & \textbf{Static Linters (SonarQube)} & \textbf{RepoGPT} \\ \hline
Ingests full private git repositories & No (manual paste) & Active buffer only & Yes & Yes (URL or ZIP) \\ \hline
Concrete Syntax Tree (AST) chunking & No & No & AST parsing & Yes (5 languages) \\ \hline
Deterministic hybrid retrieval (RRF) & No & No & No & Yes ($k=60$ + Rerank) \\ \hline
Line-level verifiable citations & No & No & Line warnings & Yes ($[S\#]$ verified) \\ \hline
Calibrated confidence scoring & No & No & No & Yes (4-factor metric) \\ \hline
Interactive dependency call graph & No & No & Static reports & Yes (ELK layout) \\ \hline
Caller blast-radius PR review & No & No & Local hunk only & Yes (AST callers) \\ \hline
Human-in-the-loop GitHub publish & No & No & CI check pass/fail & Yes (Triage + REST) \\ \hline
Zero-key offline execution & No & No & Yes & Yes (FastEmbed/Fake) \\ \hline
\end{tabularx}
\end{table}

\noindent General LLMs hold extensive general programming knowledge but hallucinate on private architectures. IDE copilots excel at line completion but lack full repository context. Static linters catch syntactic violations but cannot reason about cross-file architectural regressions. RepoGPT bridges this gap by unifying deterministic multi-index retrieval, verified line-level citations, and context-aware blast-radius PR reviews into an open, auditable platform.

% ---------------------------------------------------------
% CHAPTER 3: REQUIREMENT ANALYSIS AND FEASIBILITY
% ---------------------------------------------------------
\chapter{Requirement Analysis and Feasibility}

\section{How We Gathered the Requirements}
We followed a systematic four-stage requirements engineering methodology:
\begin{enumerate}[leftmargin=2em]
  \item \textbf{Developer Onboarding Field Study:} We analyzed onboarding bottlenecks experienced by junior engineers and open-source contributors, identifying that navigating unfamiliar architectural call chains and locating key entry points consume the majority of onboarding time.
  \item \textbf{Code Review Defect Pattern Analysis:} We examined common pull request regression patterns, noting that subtle bugs often originate from changed function signatures breaking callers in distant, uninspected files.
  \item \textbf{User Story Synthesis:} Requirements were formalized as user stories (e.g., ``As a junior engineer, I want conversational answers with verifiable file and line citations, so that I can independently verify the explanation against source code'').
  \item \textbf{Standards-Compliant Specification:} Stories were decomposed into functional requirements (FR-01 to FR-12) with explicit priority rankings (High, Medium, Low) conforming to IEEE Std 830-1998 [19] and ISO/IEC/IEEE 29148:2018 [20].
\end{enumerate}

\section{Requirements at a Glance}
The system defines 12 core functional requirements: multi-language AST parsing (FR-01), entropy-based secret scanning (FR-02), multi-index representation (FR-03), hybrid RRF retrieval (FR-04), cross-encoder reranking (FR-05), LangGraph agentic QA (FR-06), verifiable citation extraction (FR-07), four-factor confidence calibration (FR-08), ELK dependency graph visualizer (FR-09), automated onboarding overview (FR-10), context-aware PR review (FR-11), and human-in-the-loop PR publishing (FR-12). Non-functional requirements set targets such as sub-120~ms retrieval latency, zero code execution security, multi-tenant database isolation, and WCAG 2.1 AA accessibility.

\section{Feasibility Study}
A formal feasibility assessment [23] was conducted prior to implementation, as summarized in Table 3.1.

\begin{table}[H]
\centering
\caption{Feasibility of the RepoGPT project}
\begin{tabularx}{\textwidth}{|L{2.6cm}|X|C{2.4cm}|}
\hline
\rowcolor{lightgray}
\textbf{Dimension} & \textbf{Evaluation and Findings} & \textbf{Verdict} \\ \hline
Technical & All core modules utilize mature, production-grade open-source technologies (FastAPI, Tree-sitter, LangGraph, ChromaDB, bm25s, React 19, NetworkX). ONNX-based FastEmbed eliminates CUDA/GPU requirements. & Highly Feasible \\ \hline
Economic & Built entirely on open-source frameworks. CPU-only embeddings and local LLM options (Ollama, deterministic fake provider) allow full execution with zero API subscription costs. & Highly Feasible (Zero Cost) \\ \hline
Operational & Integrates naturally into existing developer workflows via standard GitHub repository URLs, ZIP archives, diff uploads, and webhooks without modifying local developer environments. & Highly Feasible \\ \hline
Legal \& Security & Ingested code is treated strictly as passive text with zero code execution. Sensitive API tokens and credentials are encrypted at rest using Fernet (AES-128-CBC with HMAC-SHA256), in line with the DPDP Act 2023 [22]. & Feasible with controls \\ \hline
Schedule & Planned and delivered across 16 weeks (3 August to 20 November 2026) adhering to a 13-milestone critical path (SRS Table 2.11). & Feasible on schedule \\ \hline
\end{tabularx}
\end{table}

\section{Software Process Model}
RepoGPT was developed using an iterative and incremental process model [24, 25]. Development was structured into 13 vertical milestones (M0 through M12), each progressing through the four-stage cycle depicted in Figure 3.1. Each increment delivered a functional slice (API, data model, tests, and user interface) guarded by strict quality gates before advancing to subsequent milestones.

\begin{figure}[H]
\centering
\begin{tikzpicture}[node distance=1.8cm, auto]
  \tikzstyle{block} = [rectangle, draw=upesnavy, fill=blue!5, text width=3.4cm, text centered, rounded corners=3pt, minimum height=1.2cm, font=\small, line width=0.8pt]
  \tikzstyle{line} = [draw=upesnavy, -{Latex[length=2.5mm]}, line width=1pt]

  \node [block] (plan) {\textbf{1. Plan Milestone}\\{Specify requirements \& update PROGRESS.md}};
  \node [block, right=2.0cm of plan] (build) {\textbf{2. Build Slice}\\{Services, AST parsers, API \& React UI}};
  \node [block, below=1.4cm of build] (test) {\textbf{3. Automated Test}\\{Unit, integration, mypy, lint \& Vitest}};
  \node [block, below=1.4cm of plan] (review) {\textbf{4. Review \& Record}\\{Verify exit criteria \& record ADR in DECISIONS.md}};

  \path [line] (plan) -- (build);
  \path [line] (build) -- (test);
  \path [line] (test) -- (review);
  \path [line] (review) -- (plan);
\end{tikzpicture}
\caption{The iterative and incremental cycle used for every milestone}
\label{fig:process_cycle}
\end{figure}

% ---------------------------------------------------------
% CHAPTER 4: SYSTEM DESIGN
% ---------------------------------------------------------
\chapter{System Design}

\section{Design Goals}
Five architectural principles governed the design of RepoGPT:
\begin{enumerate}[leftmargin=2em]
  \item \textbf{Verifiable Grounding:} Every factual statement must cite exact repository files and line numbers $[S\#]$; no assertion is accepted without provenance.
  \item \textbf{Zero Code Execution:} Ingested repositories are treated strictly as inert text. The system never executes, builds, or imports user code.
  \item \textbf{Strict Multi-Tenancy:} All database records and vector embeddings are partitioned by repository ID (\texttt{repo\_id}); one shared access check guards every repository-scoped endpoint.
  \item \textbf{Provider Adaptability:} Pluggable abstractions decouple the core engine from external LLM vendors, vector databases, and embedding models.
  \item \textbf{Explainable Confidence:} Confidence is computed as a transparent, four-factor mathematical score rather than an opaque model output.
\end{enumerate}

\section{Architecture at a Glance}
Figure 4.1 illustrates the high-level system architecture of RepoGPT, showing the flow of information from external source inputs to presentation layers.

\begin{figure}[H]
\centering
\begin{tikzpicture}[node distance=1.2cm, auto]
  \tikzstyle{sourcebox} = [rectangle, draw=gray!80, fill=white, rounded corners=2pt, text width=2.8cm, text centered, minimum height=0.9cm, font=\scriptsize, line width=0.6pt]
  \tikzstyle{corebox} = [rectangle, draw=upesnavy, fill=blue!4, rounded corners=2pt, text width=3.8cm, text centered, minimum height=0.9cm, font=\scriptsize, line width=0.8pt]
  \tikzstyle{uibox} = [rectangle, draw=accentgreen!80!black, fill=green!4, rounded corners=2pt, text width=2.8cm, text centered, minimum height=0.9cm, font=\scriptsize, line width=0.6pt]
  \tikzstyle{arrow} = [draw=upesnavy, -{Latex[length=2mm]}, line width=0.8pt]

  % Sources (Left)
  \node [sourcebox] (gh) {\textbf{GitHub REST}\\{Tarballs, PRs, Webhooks}};
  \node [sourcebox, below=0.4cm of gh] (zip) {\textbf{ZIP Archive}\\{Local source upload}};
  \node [sourcebox, below=0.4cm of zip] (pr) {\textbf{Unified Diff}\\{PR patch files}};
  \node [sourcebox, below=0.4cm of pr] (user) {\textbf{Developer Query}\\{Natural-language questions}};

  % Core Pipeline (Center)
  \node [corebox, right=1.6cm of gh] (c1) {\textbf{1. Ingest \& Sanitize}\\{Filter, ignore, redact secrets}};
  \node [corebox, below=0.4cm of c1] (c2) {\textbf{2. Parse \& Index}\\{Tree-sitter CST, FastEmbed, BM25s}};
  \node [corebox, below=0.4cm of c2] (c3) {\textbf{3. Agentic RAG Engine}\\{LangGraph, RRF ($k=60$), Cross-Encoder}};
  \node [corebox, below=0.4cm of c3] (c4) {\textbf{4. Blast-Radius Review}\\{Touched symbols, callers, linters}};

  % UI Outputs (Right)
  \node [uibox, right=1.6cm of c1] (ui_chat) {\textbf{Ask RepoGPT}\\{Grounded chat, verified $[S\#]$}};
  \node [uibox, below=0.4cm of ui_chat] (ui_graph) {\textbf{Dependency Graph}\\{ELK layout, PageRank, cycles}};
  \node [uibox, below=0.4cm of ui_graph] (ui_exp) {\textbf{Code Explorer}\\{Symbol outline, line permalinks}};
  \node [uibox, below=0.4cm of ui_exp] (ui_rev) {\textbf{PR Review Dashboard}\\{Human triage, publish to GitHub}};

  % Connections
  \path [arrow] (gh) -- (c1);
  \path [arrow] (zip) -- (c1);
  \path [arrow] (pr) -- (c4);
  \path [arrow] (user) -- (c3);

  \path [arrow] (c1) -- (c2);
  \path [arrow] (c2) -- (c3);
  \path [arrow] (c2) -- (c4);

  \path [arrow] (c3) -- (ui_chat);
  \path [arrow] (c2) -- (ui_graph);
  \path [arrow] (c2) -- (ui_exp);
  \path [arrow] (c4) -- (ui_rev);
\end{tikzpicture}
\caption{RepoGPT at a glance: data acquisition, processing core, and interface surfaces}
\label{fig:arch_glance}
\end{figure}

\section{Modules}
The functional modules of RepoGPT correspond directly to the developer decision and intelligence lifecycle: Understand, Explore, Query, Review, and Benchmark (Figure 4.2).

\begin{figure}[H]
\centering
\begin{tikzpicture}[node distance=0.6cm, auto]
  \tikzstyle{header} = [rectangle, draw=upesnavy, fill=upesnavy, text=white, text width=2.4cm, text centered, minimum height=0.6cm, font=\scriptsize\bfseries]
  \tikzstyle{mod} = [rectangle, draw=gray!60, fill=gray!5, text width=2.4cm, text centered, minimum height=0.65cm, font=\tiny]

  % Columns
  \node [header] (h1) {Understand};
  \node [header, right=0.3cm of h1] (h2) {Explore};
  \node [header, right=0.3cm of h2] (h3) {Query (RAG)};
  \node [header, right=0.3cm of h3] (h4) {Review (PR)};
  \node [header, right=0.3cm of h4] (h5) {Benchmark};

  % Column 1
  \node [mod, below=0.3cm of h1] (m11) {Archive Ingestion};
  \node [mod, below=0.2cm of m11] (m12) {Tree-sitter AST};
  \node [mod, below=0.2cm of m12] (m13) {Secret Redaction};
  \node [mod, below=0.2cm of m13] (m14) {Overview Generator};

  % Column 2
  \node [mod, below=0.3cm of h2] (m21) {Code Explorer};
  \node [mod, below=0.2cm of m21] (m22) {Symbol Outline};
  \node [mod, below=0.2cm of m22] (m23) {Dependency Graph};
  \node [mod, below=0.2cm of m23] (m24) {Cycle Detection};

  % Column 3
  \node [mod, below=0.3cm of h3] (m31) {Intent Router};
  \node [mod, below=0.2cm of m31] (m32) {Hybrid RRF ($k=60$)};
  \node [mod, below=0.2cm of m32] (m33) {Cross-Encoder};
  \node [mod, below=0.2cm of m33] (m34) {LangGraph QA};

  % Column 4
  \node [mod, below=0.3cm of h4] (m41) {Diff Parser (unidiff)};
  \node [mod, below=0.2cm of m41] (m42) {AST Blast-Radius};
  \node [mod, below=0.2cm of m42] (m43) {Static Linters};
  \node [mod, below=0.2cm of m43] (m44) {Triage \& Publish};

  % Column 5
  \node [mod, below=0.3cm of h5] (m51) {TaskFlow 30Q Suite};
  \node [mod, below=0.2cm of m51] (m52) {Hit@K \& MRR / nDCG};
  \node [mod, below=0.2cm of m52] (m53) {ECE Calibration};
  \node [mod, below=0.2cm of m53] (m54) {Seeded Patch Eval};
\end{tikzpicture}
\caption{RepoGPT functional modules arranged by developer intelligence workflow}
\label{fig:modules_flow}
\end{figure}

\section{Data and Security Design}
RepoGPT persists data into MongoDB 8.0, Redis 7, and ChromaDB:
\begin{itemize}[leftmargin=1.5em]
  \item \textbf{MongoDB Document Schemas:} The main collections are \texttt{users}, \texttt{sessions}, \texttt{repositories}, \texttt{repo\_members}, \texttt{files}, \texttt{symbols}, \texttt{chunks}, \texttt{graph\_edges}, \texttt{conversations}, \texttt{messages}, \texttt{reviews}, \texttt{eval\_runs} and \texttt{audit\_logs}. Data is partitioned by \texttt{repo\_id}, and every repository-scoped endpoint checks the caller's role on that repository, answering 404 otherwise.
  \item \textbf{Authentication \& Session Security:} Passwords are hashed using Argon2id. Sessions use signed JSON Web Tokens (15-minute expiry) with refresh token family rotation and theft detection.
  \item \textbf{Secret Protection:} Personal Access Tokens (PATs) are encrypted at rest with Fernet (\texttt{cryptography.fernet}: AES-128-CBC with HMAC-SHA256) and are never placed in the job queue.
  \item \textbf{Container Hardening:} The API and worker containers run as a non-root user (\texttt{UID 10001}) with read-only root filesystems, dropped Linux capabilities (\texttt{cap\_drop: [ALL]}), and dedicated network isolation.
\end{itemize}

% ---------------------------------------------------------
% CHAPTER 5: IMPLEMENTATION
% ---------------------------------------------------------
\chapter{Implementation}

\section{Technology and Size}
Table 5.1 outlines the primary technologies and approximate source code volume (lines, rounded) of each component of RepoGPT.

\begin{table}[H]
\centering
\caption{Technologies and size of each component in RepoGPT}
\begin{tabularx}{\textwidth}{|L{3.2cm}|X|R{2.4cm}|}
\hline
\rowcolor{lightgray}
\textbf{Component} & \textbf{Technology Stack} & \textbf{Lines of Code} \\ \hline
Backend API, Core \& Persistence & Python 3.12, FastAPI, Pydantic v2, PyMongo Async, Celery & 7,900 \\ \hline
Ingestion, Parsing \& Indexing & Tree-sitter Language Pack, Tiktoken, Pathspec, FastEmbed, bm25s & 5,900 \\ \hline
Agentic RAG \& Retrieval & LangGraph, cross-encoder reranker, LLM providers & 4,000 \\ \hline
PR Review Engine & Unidiff, Ruff, GitHub REST Client & 1,900 \\ \hline
Graph, Analysis \& Evaluation & NetworkX, metrics and evaluation harness & 3,000 \\ \hline
Web Application (SPA) & React 19, TypeScript, Vite, Tailwind CSS v4, @xyflow/react, ELKjs & 13,100 \\ \hline
Infrastructure \& CI & Docker Compose v2, Caddy 2, GitHub Actions Workflows & 1,400 \\ \hline
Backend Tests & pytest, pytest-asyncio, respx & 6,000 \\ \hline
\textbf{Total} & \textbf{Hand-written source (excluding generated API types and test fixtures)} & \textbf{about 43,000} \\ \hline
\end{tabularx}
\end{table}

\section{The Ingestion and AST Parsing Layer}
The ingestion engine processes repository tarballs or ZIP archives without executing user code. Ingested archives are checked against security rules: path traversals (\texttt{..}) and zip-bomb ratios ($> 100:1$) reject the archive, while symlinks and special files are skipped and never extracted. File text is redacted before chunking: known token formats (AWS keys, GitHub/GitLab/Slack/Stripe tokens, JWTs, PEM private keys, connection-string passwords) and values assigned to sensitive keys such as \texttt{SECRET\_KEY} or \texttt{DB\_PASSWORD}, quoted or in \texttt{.env}/YAML form, when they are high-entropy ($H \ge 3.5$) or mix letters with digits or symbols.

\vspace{0.2cm}
Parsing uses Tree-sitter across Python, TypeScript, JavaScript, Java, and Go via \texttt{ParserRegistry}. Concrete Syntax Trees extract functions, classes, imports, and docstrings. The \texttt{CodeChunker} slices symbols into chunks ($\le 512$ tokens), prepending deterministic file and module metadata headers to preserve context during embedding generation.

\section{How the Agentic RAG and Retrieval Work}
RepoGPT uses a multi-tier agentic retrieval pipeline:
\begin{enumerate}[leftmargin=2em]
  \item \textbf{Intent Routing:} Heuristic rules (optionally refined by the LLM) classify the query intent and pick a strategy: locate, explain and flow questions use hybrid retrieval with reranking, configuration and dependency questions use hybrid retrieval, and architecture questions use dense vectors with directory summaries.
  \item \textbf{Hybrid Retrieval \& RRF:} Dense cosine vector similarity from ChromaDB and lexical BM25 scores from \texttt{bm25s} are fused using Reciprocal Rank Fusion:
  \begin{equation}
    RRF\_Score(d) = \sum_{m \in \{\text{Vector}, \text{BM25}\}} \frac{1}{60 + r_m(d)}
  \end{equation}
  \item \textbf{Cross-Encoder Reranking:} Each retriever returns up to 50 candidates; after fusion the top 30 are reranked with \texttt{ms-marco-MiniLM-L-6-v2} and the best 8 form the context.
  \item \textbf{Context Sufficiency Assessment:} The LangGraph state machine evaluates context relevance. If the sufficiency score is below 0.30, the agent executes HyDE query reformulation and repeats retrieval.
  \item \textbf{Citation Verification \& Calibration:} Emitted $[S\#]$ citations are kept only if they point to a retrieved source, and an LLM grounding check reviews the answer. Answers are assigned an explainable four-factor confidence score:
  \begin{equation}
    Confidence = 0.35 R + 0.20 C_{val} + 0.15 K + 0.30 G
  \end{equation}
  where $R$ is retrieval relevance, $C_{val}$ is citation validity, $K$ is citation coverage (share of paragraphs with a valid citation), and $G$ is an LLM grounding verdict (left out and the weights renormalised when unavailable).
\end{enumerate}

\section{Autonomous Context-Aware PR Review}
The Phase 2 review engine accepts pull request diffs via webhook or direct upload. Diffs are parsed into hunks via \texttt{unidiff} and mapped to AST symbols to determine touched classes and functions. RepoGPT looks up files that import or call the changed file in the dependency graph (1-hop) and retrieves their code that uses the changed symbols, plus related tests and project conventions. Modified Python files undergo sandboxed static analysis via an isolated Ruff runner (rules E9, F, B and the flake8-bandit S rules). Findings are synthesized into four severity tiers (Critical, High, Medium, Low) and presented in an interactive dashboard for human triage (Accept, Reject, Edit) before comments are published to GitHub.

\section{Screens of the Working Product}
Figure 5.1 lists the main screens of the product. The panels below are placeholders describing each screen; replace them with screenshots captured from a running instance before submission.

\begin{figure}[H]
\centering
\begin{subfigure}[b]{0.48\textwidth}
  \screenpreview{Figure 5.1: Overview Dashboard}{Language breakdown, indexed lines, symbol and chunk counts, automated architecture tour, and entry points.}
  \caption{Overview: system tour and stack}
  \label{fig:screen_overview}
\end{subfigure}
\hfill
\begin{subfigure}[b]{0.48\textwidth}
  \screenpreview{Figure 5.2: Grounded Chat Assistant}{Agentic conversational interface with verified [S\#] citations, inline code chips, and suggested questions.}
  \caption{Ask RepoGPT: grounded Q\&A}
  \label{fig:screen_chat}
\end{subfigure}

\vspace{0.3cm}
\begin{subfigure}[b]{0.48\textwidth}
  \screenpreview{Figure 5.3: Retrieval Evidence \& Trace}{Retrieved candidate chunks, cross-encoder scores, citation validity check, and 4-factor confidence gauge.}
  \caption{Evidence panel: trace \& confidence}
  \label{fig:screen_evidence}
\end{subfigure}
\hfill
\begin{subfigure}[b]{0.48\textwidth}
  \screenpreview{Figure 5.4: Interactive Dependency Graph}{ELK-layout module dependency graph, PageRank centrality colors, degree counters, and cycle alerts.}
  \caption{Dependency graph: AST call chains}
  \label{fig:screen_graph}
\end{subfigure}

\vspace{0.3cm}
\begin{subfigure}[b]{0.48\textwidth}
  \screenpreview{Figure 5.5: Codebase Explorer}{3-pane file tree, concrete syntax symbol outline, syntax-highlighted viewer, and line deep-links.}
  \caption{Explorer: tree \& symbol outline}
  \label{fig:screen_explorer}
\end{subfigure}
\hfill
\begin{subfigure}[b]{0.48\textwidth}
  \screenpreview{Figure 5.6: Context-Aware PR Review}{Diff viewer with touched symbol mapping, caller blast-radius expansion, and Ruff static analysis.}
  \caption{PR Review: blast-radius analysis}
  \label{fig:screen_review}
\end{subfigure}

\vspace{0.3cm}
\begin{subfigure}[b]{0.48\textwidth}
  \screenpreview{Figure 5.7: Human-in-the-Loop Triage}{Accept, Reject, and Edit controls for review findings with live preview and GitHub publish trigger.}
  \caption{Review triage: human sign-off}
  \label{fig:screen_triage}
\end{subfigure}
\hfill
\begin{subfigure}[b]{0.48\textwidth}
  \screenpreview{Figure 5.8: Benchmark Evaluation View}{Multi-strategy comparison charts (Hit@K, MRR, nDCG), latency breakdown, and 10-bin calibration curve.}
  \caption{Evaluation: TaskFlow benchmark}
  \label{fig:screen_eval}
\end{subfigure}
\caption{User interface views of the RepoGPT platform across core developer workflows}
\label{fig:screenshots}
\end{figure}

% ---------------------------------------------------------
% CHAPTER 6: TESTING AND RESULTS
% ---------------------------------------------------------
\chapter{Testing and Results}

\section{How We Tested}
We implemented a multi-tier test pyramid: unit tests for single functions, integration tests against in-memory database fakes, an OpenAPI route-enumeration test plus a tenant-isolation test with real (existing) resources, Vitest component tests, and benchmark evaluations against the TaskFlow 30-question ground-truth repository and six seeded PR vulnerability patches.

\section{Test Results}
The automated test suites were executed on the final code revision, as summarized in Table 6.1.

\begin{table}[H]
\centering
\caption{Results of the automated test suites}
\begin{tabularx}{\textwidth}{|L{3.6cm}|C{1.8cm}|C{1.8cm}|X|C{2.0cm}|}
\hline
\rowcolor{lightgray}
\textbf{Suite} & \textbf{Files} & \textbf{Tests} & \textbf{Result} & \textbf{Execution Time} \\ \hline
Backend (pytest, asyncio) & 39 & 230 & 230 passed, 0 failed, 0 skipped & 2 min 51 s \\ \hline
Frontend (Vitest) & 7 & 24 & 24 passed, 0 failed & 9 s \\ \hline
Seeded PR Review Patches & 6 & 6 & 6 of 6 found within 3 lines (rule-based offline reviewer) & $<$1 s \\ \hline
Tenant Isolation & 2 & 15 & Route enumeration (401/404) plus non-member access to existing resources (404) & $<$2 s \\ \hline
\end{tabularx}
\end{table}

\section{Sample Test Cases}
Table 6.2 lists representative automated test cases verifying core system behaviors.

\begin{table}[H]
\centering
\caption{Sample test cases and their results}
\begin{tabularx}{\textwidth}{|C{1.5cm}|X|L{3.8cm}|C{1.6cm}|}
\hline
\rowcolor{lightgray}
\textbf{ID} & \textbf{What is checked} & \textbf{Test Module} & \textbf{Result} \\ \hline
TC-01 & A non-member gets 404 on another user's repository, job, review and conversations. & \texttt{test\_tenant\_isolation.py} & Pass \\ \hline
TC-02 & Archive extraction strictly rejects path traversal (\texttt{../}). & \texttt{test\_archive\_security.py} & Pass \\ \hline
TC-03 & Common secret formats are redacted; ordinary code and placeholders are not. & \texttt{test\_redaction.py} & Pass \\ \hline
TC-04 & Reciprocal Rank Fusion ($k=60$) merges rankings and normalises scores. & \texttt{test\_retrieval\_fusion.py} & Pass \\ \hline
TC-05 & Citations pointing to no retrieved source are removed from answers. & \texttt{test\_citations\_and\_confidence.py} & Pass \\ \hline
TC-06 & Confidence factors, insufficiency cap, and non-reranked relevance are computed correctly. & \texttt{test\_citations\_and\_confidence.py} & Pass \\ \hline
TC-07 & A diff upload produces a review with findings anchored to changed lines. & \texttt{test\_reviews\_api.py} & Pass \\ \hline
TC-08 & GitHub webhook verifies constant-time HMAC-SHA256 signature. & \texttt{test\_webhooks.py} & Pass \\ \hline
\end{tabularx}
\end{table}

\section{Results on Benchmark Repositories}
The evaluation harness (\texttt{backend/app/services/eval}) runs the 30-question TaskFlow benchmark against five strategies (keyword, vector, hybrid, hybrid with reranking, and router-selected) and reports Hit@k, MRR, nDCG@k, citation precision and recall, answer correctness and Expected Calibration Error. Confidence in the evaluation is computed only from signals available at answer time, never from the benchmark's ground truth. The measured comparison is pending a full run; it is reproduced with \texttt{make dev}, \texttt{make seed} and \texttt{make eval-report}, which writes \texttt{docs/report/results/}. The table in this section will be filled from that output.

\vspace{0.2cm}
\noindent On the Phase 2 suite of six seeded defects (SQL injection, authentication bypass, race condition, error leak, breaking contract, N+1 query), the rule-based offline reviewer used when no LLM key is configured finds all six within the harness's three-line tolerance. Its patterns were written for this suite, so the result validates the pipeline end to end rather than general review quality; the LLM review path has not yet been benchmarked.

\section{Response Times}
Stage latencies (routing, retrieval, reranking, generation) are recorded per question by the evaluation harness and exported to Prometheus (\texttt{repogpt\_retrieval\_latency\_seconds}, \texttt{repogpt\_llm\_latency\_seconds}). Measured values will be reported together with the benchmark run above.

% ---------------------------------------------------------
% CHAPTER 7: CONCLUSION AND FUTURE WORK
% ---------------------------------------------------------
\chapter{Conclusion and Future Work}

\section{Conclusion}
RepoGPT demonstrates that combining concrete syntax tree analysis, hybrid rank fusion, and stateful agentic workflows effectively mitigates the cognitive burden of codebase exploration. By grounding every assertion in verifiable line-level citations $[S\#]$ and providing a calibrated four-factor confidence score, RepoGPT provides transparency that general-purpose conversational LLMs cannot offer. The context-aware pull request review pipeline maps diffs to symbols and retrieves code from dependent files; measuring its detection quality with a real LLM is the next evaluation step. The complete system passes all 230 backend tests and 24 frontend tests.

\section{Limitations and Future Work}
\begin{itemize}[leftmargin=1.5em]
  \item \textbf{Expanded Language Tier-1 Support:} While Python, TypeScript, JavaScript, Java, and Go have full AST support, expanding tier-1 extractors to Rust, C++, and C\# is planned for the next release.
  \item \textbf{Cross-Repository Multi-Service Indexing:} Currently, RepoGPT indexes single repositories per workspace. Future work includes indexing distributed microservice architectures across multiple interrelated repositories.
  \item \textbf{Domain-Specific Fine-Tuned Rerankers:} Replacing general cross-encoders with rerankers fine-tuned on code-specific retrieval datasets could further reduce candidate context windows.
  \item \textbf{Enterprise SAML/SSO Authentication:} Adding GitHub OAuth and SAML 2.0/Okta sign-in alongside the existing email/password and JWT sessions.
\end{itemize}

\section{What We Learned}
Our primary engineering takeaway is that grounding has to be checked, not assumed: citation verification, an explicit confidence score and tenant-scoped access checks each caught problems that end-to-end demos did not. Moreover, establishing strict human-in-the-loop triage boundaries in automated code reviews builds developer trust, transforming AI from an unpredictable generator into an auditable pair programmer.

% ---------------------------------------------------------
% REFERENCES
% ---------------------------------------------------------
\newpage
\begin{thebibliography}{30}

\bibitem{lewis2020rag}
P.~Lewis \emph{et~al.}, ``Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks,'' in \emph{Advances in Neural Information Processing Systems (NeurIPS)}, vol.~33, pp. 9459--9474, 2020.

\bibitem{feng2020codebert}
Z.~Feng \emph{et~al.}, ``CodeBERT: A Pre-Trained Model for Programming and Natural Languages,'' in \emph{Findings of the Association for Computational Linguistics (EMNLP)}, pp. 1536--1547, 2020.

\bibitem{guo2021graphcodebert}
D.~Guo \emph{et~al.}, ``GraphCodeBERT: Pre-training Code Representations with Data Flow,'' in \emph{International Conference on Learning Representations (ICLR)}, 2021.

\bibitem{gao2023ragsurvey}
Y.~Gao \emph{et~al.}, ``Retrieval-Augmented Generation for Large Language Models: A Survey,'' \emph{arXiv preprint arXiv:2312.10997}, 2023.

\bibitem{robertson2009bm25}
S.~Robertson and H.~Zaragoza, ``The Probabilistic Relevance Framework: BM25 and Beyond,'' \emph{Foundations and Trends in Information Retrieval}, vol.~3, no.~4, pp. 333--389, 2009.

\bibitem{cormack2009rrf}
G.~V. Cormack, C.~L.~A. Clarke, and S.~Buettcher, ``Reciprocal Rank Fusion Outperforms Condorcet and Individual Rank Learning Methods,'' in \emph{Proc. 32nd International ACM SIGIR Conference on Research and Development in Information Retrieval}, pp. 758--759, 2009.

\bibitem{gao2022hyde}
L.~Gao, X.~Ma, J.~Lin, and J.~Callan, ``Precise Zero-Shot Dense Retrieval without Relevance Labels,'' in \emph{Proc. 61st Annual Meeting of the Association for Computational Linguistics (ACL)}, 2023.

\bibitem{nogueira2019rerank}
R.~Nogueira and K.~Cho, ``Passage Re-ranking with BERT,'' \emph{arXiv preprint arXiv:1901.04085}, 2019.

\bibitem{treesitter2024}
Tree-sitter Authors, ``An Incremental Parsing System for Programming Tools,'' \emph{Tree-sitter Documentation}, 2024. [Online]. Available: https://tree-sitter.github.io/tree-sitter/

\bibitem{langgraph2024}
LangChain Inc., ``LangGraph: Building Stateful Multi-Actor Applications with LLMs,'' 2024. [Online]. Available: https://langchain-ai.github.io/langgraph/

\bibitem{chromadb2024}
Chroma Inc., ``ChromaDB: The AI-Native Open-Source Embedding Database,'' 2024. [Online]. Available: https://www.trychroma.com/

\bibitem{faiss2024}
Meta AI Research, ``FAISS: Efficient and Robust Approximate Nearest Neighbor Search,'' 2024. [Online]. Available: https://github.com/facebookresearch/faiss

\bibitem{githubapi2024}
GitHub Inc., ``GitHub REST API Documentation \& Webhook Specifications,'' 2024. [Online]. Available: https://docs.github.com/en/rest

\bibitem{fastapi2024}
S.~Ram{\'\i}rez, ``FastAPI: Modern, Fast Web Framework for Python,'' 2024. [Online]. Available: https://fastapi.tiangolo.com/

\bibitem{xyflow2024}
webkid GmbH, ``XYFlow / React Flow: Interactive Node-Based UI Components for React,'' 2024. [Online]. Available: https://reactflow.dev/

\bibitem{davenport2007analytics}
T.~H. Davenport and J.~G. Harris, \emph{Competing on Analytics: The New Science of Winning}. Boston, MA, USA: Harvard Business School Press, 2007.

\bibitem{rudin2019interpretable}
C.~Rudin, ``Stop explaining black box machine learning models for high stakes decisions and use interpretable models instead,'' \emph{Nature Machine Intelligence}, vol.~1, no.~5, pp. 206--215, 2019.

\bibitem{ribeiro2016trust}
M.~T. Ribeiro, S.~Singh, and C.~Guestrin, ``Why should I trust you? Explaining the predictions of any classifier,'' in \emph{Proc. 22nd ACM SIGKDD International Conference on Knowledge Discovery and Data Mining}, pp. 1135--1144, 2016.

\bibitem{ieee830}
IEEE, \emph{IEEE Recommended Practice for Software Requirements Specifications}, IEEE Std 830-1998, 1998.

\bibitem{iso29148}
ISO/IEC/IEEE, \emph{Systems and Software Engineering -- Life Cycle Processes -- Requirements Engineering}, ISO/IEC/IEEE 29148:2018, 2018.

\bibitem{owasp2021}
OWASP Foundation, ``OWASP Top 10:2021 Web Application Security Risks,'' 2021. [Online]. Available: https://owasp.org/Top10/

\bibitem{dpdp2023}
Government of India, \emph{The Digital Personal Data Protection Act, 2023} (Act No. 22 of 2023), 2023.

\bibitem{sommerville2016se}
I.~Sommerville, \emph{Software Engineering}, 10th~ed. Boston, MA, USA: Pearson, 2016.

\bibitem{larman2003agile}
C.~Larman and V.~R. Basili, ``Iterative and incremental development: A brief history,'' \emph{Computer}, vol.~36, no.~6, pp. 47--56, 2003.

\bibitem{cohn2009scrum}
M.~Cohn, \emph{Succeeding with Agile: Software Development Using Scrum}. Boston, MA, USA: Addison-Wesley, 2009.

\bibitem{jwt2015}
M.~Jones, J.~Bradley, and N.~Sakimura, ``JSON Web Token (JWT),'' IETF RFC 7519, 2015.

\bibitem{provos1999bcrypt}
N.~Provos and D.~Mazi{\`e}res, ``A future-adaptable password scheme,'' in \emph{Proc. USENIX Annual Technical Conference, FREENIX Track}, 1999.

\bibitem{iso25010}
ISO/IEC, \emph{Systems and Software Engineering -- Systems and Software Quality Requirements and Evaluation (SQuaRE) -- Product Quality Model}, ISO/IEC 25010:2023, 2023.

\bibitem{scikitlearn2011}
F.~Pedregosa \emph{et~al.}, ``Scikit-learn: Machine learning in Python,'' \emph{Journal of Machine Learning Research}, vol.~12, pp. 2825--2830, 2011.

\bibitem{xia2018comprehension}
X.~Xia, L.~Bao, D.~Lo, Z.~Xing, A.~E. Hassan, and S.~Li, ``Measuring Program Comprehension: A Large-Scale Field Study with Professionals,'' \emph{IEEE Transactions on Software Engineering}, vol.~44, no.~10, pp. 951--976, 2018.

\end{thebibliography}
"""
