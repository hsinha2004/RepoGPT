# -*- coding: utf-8 -*-
"""Part II: Software Requirements Specification (Sections 1 and 2) for RepoGPT."""

def get_part2():
    return r"""% =========================================================
% PART II: SOFTWARE REQUIREMENTS SPECIFICATION
% =========================================================
\newpage
% Part II numbers its own sections, tables and figures (1.1, 2.1, ...), independent of Part I.
\setcounter{section}{0}
\renewcommand{\thesection}{\arabic{section}}
\counterwithin{table}{section}
\counterwithin{figure}{section}
\fancyhead[L]{\textit{Software Requirements Specification}}
\fancyhead[R]{\textit{RepoGPT}}

\begin{titlepage}
\begin{center}
\vspace*{1.0cm}
{\Large \textbf{PART II}}\\[0.8cm]
{\Huge \textbf{Software Requirements}}\\[0.3cm]
{\Huge \textbf{Specification}}\\[1.0cm]
{\Large \textbf{for}}\\[1.0cm]
{\Huge \textbf{RepoGPT}}\\[0.4cm]
{\Large An Agentic AI System for Codebase Understanding,\\Developer Onboarding, and Context-Aware Code Review}\\[1.5cm]

{\large \textbf{October 2026 \quad \textbar \quad Version 2.0}}\\[2.0cm]

{\large \textbf{Prepared by}}\\[0.4cm]
\begin{tabular}{|C{3.2cm}|C{2.6cm}|C{3.6cm}|C{1.8cm}|}
\hline
\textbf{Specialization} & \textbf{SAP ID} & \textbf{Name} & \textbf{Batch} \\ \hline
Data Science & 500120229 & Harsh Sinha & 02 \\ \hline
Data Science & 500122770 & Anshuman Patel & 01 \\ \hline
\end{tabular}\\[1.5cm]

{\normalsize Under the guidance of}\\[0.2cm]
{\Large \textbf{Dr. Archana Kumari}}\\[1.2cm]

{\large School of Computer Science}\\[0.2cm]
{\Large \textbf{UNIVERSITY OF PETROLEUM \& ENERGY STUDIES,}}\\[0.2cm]
{\large DEHRADUN -- 248007, Uttarakhand}
\end{center}
\end{titlepage}

% ---------------------------------------------------------
% SRS REVISION HISTORY
% ---------------------------------------------------------
\newpage
\noindent{\Large \textbf{REVISION HISTORY}}\\[-2pt]
\noindent\rule{\textwidth}{1pt}\\[12pt]

\begin{table}[H]
\centering
\begin{tabularx}{\textwidth}{|C{2.2cm}|X|X|C{2.2cm}|}
\hline
\rowcolor{lightgray}
\textbf{Date} & \textbf{Change} & \textbf{Reason for Changes} & \textbf{Mentor Signature} \\ \hline
Tue, 6 Oct 2026 & Version 1.0. First complete draft: introduction, scope, objectives, references, data, algorithms, SWOT analysis, features and user classes. & First submission for mentor review and baseline sign-off. & \\ \hline
Thu, 8 Oct 2026 & Version 1.1. Added design constraints, layered architecture and data pipeline diagrams, PERT and Gantt charts, all non-functional requirements and appendices. & Incorporated measurable engineering targets, timing models, and complete UML/DFD analysis diagrams. & \\ \hline
Mon, 12 Oct 2026 & Version 2.0 (current). Incorporated Phase 2 code review specifications, updated test counts from fresh runs, marked benchmark results as pending; reviewed issues list. & Final version for SRS milestone attached to project report. & \\ \hline
\end{tabularx}
\end{table}

\vspace{0.5cm}
\noindent\textbf{Document conventions used in this SRS}
\begin{itemize}[leftmargin=1.5em]
  \item Requirements are written with the normative verb ``shall''. Each requirement carries a unique identifier such as \textbf{FR-06} (functional) or \textbf{NFR-P1} (non-functional, performance) for full bidirectional traceability.
  \item Priorities are classified as \textbf{High} (mandatory for core release), \textbf{Medium} (essential for complete workflow), and \textbf{Low} (enhancement).
  \item Code paths, symbols, and citations are formatted in monospace or $[S\#]$ provenance notation.
  \item Numbers in square brackets, for example [6], refer to the formal references listed in Section 1.4 of this SRS.
\end{itemize}

% ---------------------------------------------------------
% 1. INTRODUCTION (SRS)
% ---------------------------------------------------------
\newpage
\section{INTRODUCTION}

\noindent RepoGPT is a software platform engineered to streamline software comprehension, developer onboarding, and pull-request code reviews for complex codebases. It processes git repositories without executing user code, constructs concrete syntax tree symbol tables, builds multi-tier indices (vectors, BM25 tokens, and call graphs), answers developer queries via a cyclic LangGraph state machine with verifiable inline citations, renders interactive structural dependency graphs, and executes context-aware pull-request reviews.

\vspace{0.2cm}
\noindent This document constitutes the formal Software Requirements Specification (SRS) for RepoGPT. It establishes the complete functional capabilities, data characteristics, reference algorithms, system constraints, quality attributes, and architectural models governing implementation and verification. The structure follows the guidance of IEEE Std 830-1998 [19] and ISO/IEC/IEEE 29148:2018 [20].

\subsection{Purpose of the Project}
Understanding unfamiliar source code is the largest single consumer of developer time [30]. Developers frequently spend days tracing call chains, deciphering framework abstractions, and locating configuration entry points. Standard LLMs suffer from severe hallucinations on private codebases, and existing static linters lack cross-file semantic awareness.

\begin{problembox}
Software engineers spend more than half of their working time understanding code they did not write [30]. Standard conversational AI tools suffer from hallucinated API contracts, context window saturation, and a lack of verifiable line-level citations linking explanations to source code. Furthermore, conventional code review tools remain context-blind, failing to analyze cross-file blast radiuses and subtle logic regressions introduced in pull requests.
\end{problembox}

\noindent\textbf{Motivation.} Four core engineering convictions guided this project:
\begin{enumerate}[leftmargin=2em]
  \item \textbf{Grounding over Parametric Guesswork:} An engineer cannot trust an explanation without seeing the exact lines supporting each claim.
  \item \textbf{Syntax-Aware Chunking:} Code must be sliced along Concrete Syntax Tree (AST) boundaries rather than arbitrary line counts to preserve logical encapsulation.
  \item \textbf{Deterministic Hybrid Search:} Lexical precision (exact identifiers, error codes) and semantic density must be combined via principled rank fusion.
  \item \textbf{Human-in-the-Loop Review:} Automated AI reviews must never commit or merge autonomously; they must empower engineers through structured triage.
\end{enumerate}

\subsection{Target Beneficiary}
Table 1.1 enumerates the primary stakeholders and how RepoGPT addresses the specific needs of each user persona.

\begin{table}[H]
\centering
\caption{Target beneficiaries and the benefit to each}
\begin{tabularx}{\textwidth}{|L{3.2cm}|X|X|}
\hline
\rowcolor{lightgray}
\textbf{Beneficiary} & \textbf{Who they are} & \textbf{How RepoGPT helps} \\ \hline
Junior \& Onboarding Engineers & Developers joining a project or exploring an open-source codebase & Provides automated tech stack detection, guided reading orders, entry-point tours, and grounded conversational Q\&A. \\ \hline
Senior Engineers \& Reviewers & Staff engineers inspecting PRs and maintaining architectural boundaries & Surfaces downstream callers in the blast radius of changed lines and highlights security/logic defects for triage. \\ \hline
Open-Source Contributors & External developers submitting patches to unfamiliar repos & Explains codebase conventions, locates relevant test suites, and validates diffs prior to submission. \\ \hline
Engineering Leads \& Architects & Tech leads tracking technical debt and codebase maintainability & Renders interactive dependency graphs, flags circular import cycles, and highlights high-centrality files. \\ \hline
Security \& Compliance Auditors & Teams ensuring code privacy and credential hygiene & Automatically detects and redacts high-entropy API keys and secrets prior to vector embedding and LLM exposure. \\ \hline
Platform Operators & System administrators managing multi-user infrastructure & Provides isolated background job monitoring, Redis task queue health checks, and immutable audit logging. \\ \hline
\end{tabularx}
\end{table}

\subsection{Project Scope}
RepoGPT covers repository ingestion, AST concrete parsing, multi-tier indexing, agentic Q\&A, interactive dependency visualization, benchmark evaluation, and context-aware pull request review.

\vspace{0.2cm}
\noindent\textbf{Area of Application}
\begin{itemize}[leftmargin=1.5em]
  \item \textbf{Engineering Domains:} Software development, open-source onboarding, enterprise code maintenance, automated code review, and academic program analysis.
  \item \textbf{Supported Languages (Tier-1):} Python, TypeScript, JavaScript, Java, and Go (with fallback window chunking for other plain text).
  \item \textbf{Deployment Formats:} Containerized Docker Compose stack behind Caddy auto-TLS, supporting cloud instances (AWS EC2) and local developer machines.
\end{itemize}

\noindent\textbf{Benefits}
\begin{itemize}[leftmargin=1.5em]
  \item Reduced onboarding ramp-up time from weeks to hours through automated architecture overviews.
  \item Elimination of LLM hallucination risk through strictly verified inline $[S\#]$ citations linked to exact line spans.
  \item Prevention of breaking changes and regressions via automated call-graph blast-radius traversal during PR reviews.
  \item Complete zero-key offline execution capability, enabling local development without cloud subscription costs.
\end{itemize}

\noindent\textbf{Objectives and Measurable Goals}
\begin{table}[H]
\centering
\caption{Project objectives and how each one will be measured}
\begin{tabularx}{\textwidth}{|C{1.2cm}|X|X|}
\hline
\rowcolor{lightgray}
\textbf{ID} & \textbf{Objective} & \textbf{Measurable Goal} \\ \hline
O1 & Deterministic Ingestion \& AST Parsing & Ingests 10,000 LOC repository in $<45$s; extracts functions, classes, and imports across 5 languages with zero code execution. \\ \hline
O2 & Secret Redaction & Redact known token formats and secret-looking values of sensitive keys before indexing; verified by a test suite of common formats and false-positive cases. \\ \hline
O3 & Hybrid Retrieval with RRF & Target: $\ge 90\%$ Hit@5 on the TaskFlow 30Q benchmark using RRF ($k=60$) and cross-encoder reranking. \\ \hline
O4 & Agentic Cyclic Q\&A & LangGraph state machine evaluates context sufficiency ($\tau = 0.30$) and triggers HyDE query expansion on deficit. \\ \hline
O5 & Verifiable Inline Citations & Answers carry $[S\#]$ citations; citations that point to no retrieved source are removed and the answer gets an LLM grounding verdict. \\ \hline
O6 & Confidence Calibration & Emits four-factor calibrated scalar confidence score ($C \in [0.0, 1.0]$) with a target Expected Calibration Error $<0.10$. \\ \hline
O7 & Interactive Dependency Graph & Computes NetworkX PageRank centrality, fan-in/fan-out, and detects simple cycles ($\le 50$) rendered with ELK auto-layout. \\ \hline
O8 & Blast-Radius PR Review & Detect seeded security and architectural defects at the correct lines (within three lines); LLM-mode results pending. \\ \hline
O9 & Human-in-the-Loop Triage & Enables Accept/Reject/Edit workflows and publishes approved comments to GitHub PR threads via REST API. \\ \hline
\end{tabularx}
\end{table}

\noindent\textbf{Functional Requirements Matrix}
\begin{table}[H]
\centering
\caption{Functional requirements of RepoGPT}
\begin{tabularx}{\textwidth}{|C{1.4cm}|L{3.4cm}|X|C{1.6cm}|}
\hline
\rowcolor{lightgray}
\textbf{ID} & \textbf{Requirement Title} & \textbf{The system shall\dots} & \textbf{Priority} \\ \hline
FR-01 & Multi-Language Parsing & parse Python, TypeScript, JavaScript, Java, and Go using Tree-sitter CSTs without executing code. & High \\ \hline
FR-02 & Secret Redaction & scan and redact AWS keys, GitHub PATs, JWTs, and high-entropy strings prior to indexing. & High \\ \hline
FR-03 & Multi-Index Store & generate 384-d FastEmbed vectors, code-aware BM25s inverted indices, and NetworkX call graphs. & High \\ \hline
FR-04 & Hybrid Retrieval & execute concurrent BM25 and vector queries, merging top candidates via RRF ($k=60$). & High \\ \hline
FR-05 & Cross-Encoder Rerank & rerank top 30 candidates using \texttt{ms-marco-MiniLM-L-6-v2} down to top 8 context windows. & High \\ \hline
FR-06 & LangGraph Agent QA & route queries, evaluate context sufficiency ($\tau = 0.30$), trigger HyDE expansion, and stream answers via SSE. & High \\ \hline
FR-07 & Citation Verification & extract $[S\#]$ citations, keep only those pointing to retrieved chunks, and run a grounding check. & High \\ \hline
FR-08 & Confidence Scoring & compute composite confidence from retrieval relevance, citation validity, question coverage, and grounding. & High \\ \hline
FR-09 & Dependency Graph & render interactive file/module graphs with PageRank, degree metrics, and cycle warnings. & Medium \\ \hline
FR-10 & Onboarding Overview & synthesize tech stack detection, entry points, reading orders, and suggested questions. & High \\ \hline
FR-11 & Context-Aware PR Review & parse git diff hunks, map touched symbols to callers, run Ruff, and flag defects. & High \\ \hline
FR-12 & Human Review Triage & provide Accept/Reject/Edit controls and publish approved review comments to GitHub PR threads. & High \\ \hline
\end{tabularx}
\end{table}

\noindent\textbf{Resources Needed.} Modern development laptop (16 GB RAM, 4 CPU cores), Python 3.12+, Node.js 22+, Docker Engine 24+, and Git. No paid GPU or proprietary cloud AI subscriptions are strictly required; local execution runs via FastEmbed CPU runtimes and Ollama/fake providers.

\noindent\textbf{Project Deliverables}
\begin{table}[H]
\centering
\caption{Project deliverables}
\begin{tabularx}{\textwidth}{|C{1.2cm}|L{3.6cm}|X|}
\hline
\rowcolor{lightgray}
\textbf{No.} & \textbf{Deliverable} & \textbf{Description} \\ \hline
D1 & Web Application (SPA) & React 19, TypeScript, and Vite single-page application with complete UI features. \\ \hline
D2 & Backend REST API & FastAPI asynchronous service with 33 scoped endpoints and OpenAPI 3.1 contract. \\ \hline
D3 & Parsing \& Ingestion Engine & Tree-sitter multi-language extractors and entropy-based secret scanner. \\ \hline
D4 & Agentic RAG Engine & LangGraph StateGraph agent with RRF fusion, reranking, and citation verifier. \\ \hline
D5 & PR Review Engine & Git diff hunk mapper, call-graph blast-radius analyzer, and GitHub publisher. \\ \hline
D6 & Multi-Index Store & ChromaDB vector collections, \texttt{bm25s} inverted indices, and NetworkX call graphs. \\ \hline
D7 & Evaluation Framework & TaskFlow 30Q benchmark runner, metrics calculator, and comparison reporting CLI. \\ \hline
D8 & Production Compose Kit & Hardened Docker Compose stack (FastAPI, Celery, MongoDB 8, Redis 7, Caddy 2). \\ \hline
D9 & Quality \& Test Suites & 230 pytest backend tests, 24 Vitest frontend tests, and seeded PR patch suite. \\ \hline
D10 & Documentation \& Report & This SRS, final project report, user guide, deployment guide, and demo video. \\ \hline
\end{tabularx}
\end{table}

\subsection{References}
The formal scholarly and technical references for this SRS correspond to items [1] through [30] listed in the project report references.

% ---------------------------------------------------------
% 2. PROJECT DESCRIPTION (SRS)
% ---------------------------------------------------------
\newpage
\section{PROJECT DESCRIPTION}

\subsection{Reference Algorithm / Technical Concepts}
RepoGPT decomposes codebase intelligence into mathematically rigorous, transparent algorithms. Table 2.1 maps core engineering challenges to the specific techniques employed.

\begin{table}[H]
\centering
\caption{Engineering questions and the method used to answer each}
\begin{tabularx}{\textwidth}{|X|X|L{3.8cm}|}
\hline
\rowcolor{lightgray}
\textbf{Engineering Challenge} & \textbf{Algorithmic Method} & \textbf{System Component} \\ \hline
How to chunk code without breaking syntax boundaries? & Concrete Syntax Tree (CST) symbol slicing with context headers & \texttt{ParserRegistry}, \texttt{CodeChunker} \\ \hline
How to merge sparse lexical and dense semantic scores? & Reciprocal Rank Fusion ($k=60$) & \texttt{backend/app/services/retrieval/fusion.py} \\ \hline
How to refine candidate relevance efficiently? & Cross-Encoder deep neural reranking (\texttt{ms-marco-MiniLM-L-6-v2}) & \texttt{backend/app/services/retrieval/reranker/} \\ \hline
How to handle ambiguous or underspecified queries? & LangGraph cyclic state machine with HyDE query reformulation & \texttt{backend/app/agents/qa\_graph.py} \\ \hline
How to eliminate LLM hallucinations in answers? & $[S\#]$ extraction checked against the retrieved sources, plus an LLM grounding verdict & \texttt{backend/app/services/chat/citations.py} \\ \hline
How to quantify answer reliability? & Four-factor calibrated confidence metric ($R, C, K, G$) & \texttt{backend/app/services/chat/confidence.py} \\ \hline
How to identify architectural bottlenecks? & NetworkX PageRank centrality and cycle detection & \texttt{backend/app/services/graph/analyzer.py} \\ \hline
How to evaluate cross-file pull request impact? & Git diff hunk symbol mapping with call-graph blast radius & \texttt{backend/app/services/review/context.py} \\ \hline
\end{tabularx}
\end{table}

\subsubsection{A. Concrete Syntax Tree Parsing and Symbol Extraction}
Source files are parsed using Tree-sitter grammars into Concrete Syntax Trees (CSTs). For each AST node $n \in T$, functions, classes, and imports are extracted:
\begin{equation}
\text{Symbol}(n) = \langle \text{name}, \text{kind}, \text{line}_{\text{start}}, \text{line}_{\text{end}}, \text{docstring}, \text{signature} \rangle
\end{equation}
Symbols exceeding 800 tokens are split into sub-symbol windows of $\le 512$ tokens with a 3-line syntactic overlap.

\subsubsection{B. Entropy-Based Secret Scanning}
Values assigned to sensitive keys are scored with Shannon entropy $H(s)$:
\begin{equation}
H(s) = -\sum_{i=1}^k P(c_i) \log_2 P(c_i)
\end{equation}
Such values with $H(s) \ge 3.5$ (or shorter values mixing letters with digits or symbols), and anything matching a known token signature (AWS keys, GitHub PATs, private keys), are replaced with \texttt{<REDACTED\_SECRET:kind>} before chunking and vector persistence. Detection is pattern-based, so unusual secret formats can still slip through.

\subsubsection{C. Code-Aware Lexical Tokenization and BM25s}
Tokens are split along camelCase, PascalCase, snake\_case, and dot-separated boundaries. For query $q$ and document $d$:
\begin{equation}
BM25(d, q) = \sum_{t \in q} IDF(t) \cdot \frac{f(t, d) \cdot (k_1 + 1)}{f(t, d) + k_1 \cdot \left(1 - b + b \cdot \frac{|d|}{\text{avgdl}}\right)}
\end{equation}
Tokens matching repository file paths receive an explicit $2.0\times$ weight boost.

\subsubsection{D. Dense Semantic Vector Embeddings}
Code chunks are embedded into 384-dimensional dense vectors using FastEmbed ONNX runtimes (\texttt{BAAI/bge-small-en-v1.5}):
\begin{equation}
\vec{v}_d = \text{Embed}(d) \in \mathbb{R}^{384}, \quad \|\vec{v}_d\|_2 = 1.0
\end{equation}
Vectors are indexed within ChromaDB using HNSW cosine distance spaces.

\subsubsection{E. Reciprocal Rank Fusion (RRF)}
Disparate ranking distributions between BM25 scores ($\mathbb{R}^+$) and vector similarities ($[-1, 1]$) are aggregated using Cormack et al.'s formula [6]:
\begin{equation}
RRF\_Score(d \in D) = \sum_{m \in M} \frac{1}{k + r_m(d)}, \quad k = 60
\end{equation}
where $M = \{\text{Dense Vector}, \text{BM25s}\}$ and $r_m(d)$ represents the 1-indexed rank of document $d$.

\subsubsection{F. Cross-Encoder Context Reranking}
The top 30 RRF candidate chunks undergo sequence-pair scoring via a cross-encoder:
\begin{equation}
s_{\text{rerank}}(d) = \sigma\left(\text{CrossEncoder}(q, d)\right)
\end{equation}
The 8 highest-scoring chunks are selected for context assembly.

\subsubsection{G. LangGraph Cyclic State Machine and Context Sufficiency}
The retrieval graph evaluates context sufficiency:
\begin{equation}
\text{Sufficiency} = \frac{1}{3} \sum_{d \in \text{top-3}} \text{rel}(d), \quad \text{rel}(d) = \begin{cases} \sigma(\text{CrossEncoder}(q,d)) & \text{if reranked} \\ \text{RRF}(d) / \text{RRF}_{\max} & \text{otherwise} \end{cases}
\end{equation}
If $\text{Sufficiency} < 0.30$, the state machine transitions to HyDE query expansion and executes a second retrieval iteration.

\begin{algorithmbox}{Algorithm 1: LangGraph Agentic RAG with Sufficiency Feedback}
1. \textbf{Receive Query:} Ingest user query $q$; normalize whitespace and extract symbol tokens.\\
2. \textbf{Intent Routing:} Classify intent with heuristic rules (optionally refined by the LLM) $\to$ \{vector, hybrid, hybrid + rerank\}.\\
3. \textbf{Parallel Retrieval:} Fetch up to 50 candidates each from ChromaDB ($\vec{v}_q$), the BM25s index and symbol lookup.\\
4. \textbf{Reciprocal Rank Fusion:} Aggregate candidate ranks using $RRF(d) = \sum \frac{1}{60 + r_m(d)}$.\\
5. \textbf{Neural Reranking:} Score candidates via cross-encoder; select top 8 context chunks.\\
6. \textbf{Sufficiency Assessment:} Compute mean relevance. If $<0.30$ and retry $=0$, generate HyDE expansion $q'$ and repeat steps 3--5.\\
7. \textbf{Synthesis:} Generate the answer with required $[S\#]$ citations.\\
8. \textbf{Citation Verification:} Cross-validate $[S\#]$ tokens against retrieved chunks; strip invalid spans.\\
9. \textbf{Confidence Calibration:} Calculate composite score $C = 0.35R + 0.20C_{val} + 0.15K + 0.30G$.\\
10. \textbf{Finalize:} Deliver the verified answer progressively over SSE, then \texttt{citations}, \texttt{confidence} and \texttt{done} events; persist the answer with its sources and confidence.
\end{algorithmbox}

\subsubsection{H. Four-Factor Confidence Calibration}
Answers are assigned a scalar confidence metric $C \in [0.0, 1.0]$:
\begin{equation}
Confidence = 0.35 R + 0.20 C_{val} + 0.15 K + 0.30 G
\end{equation}
where $R$ is the mean relevance of the cited sources (sigmoid of the cross-encoder score, or the normalised fusion score when no reranker ran), $C_{val} = \frac{|\text{citations pointing to a retrieved source}|}{|\text{citations emitted}|}$, $K$ is the share of paragraphs and list items carrying a valid citation, and $G$ is an LLM grounding verdict on the whole answer (supported 1.0, partial 0.5, unsupported 0). Without a verdict, $G$ is dropped and the other weights are renormalised; the score is capped at 0.35 when retrieval was insufficient.

\subsubsection{I. Dependency Graph Analysis and PageRank}
The dependency graph $G = (V, E)$ models files and modules as vertices and imports/calls as directed edges. Stationary PageRank distribution $\mathbf{p}$ satisfies:
\begin{equation}
\mathbf{p} = \left(\frac{1 - d}{|V|}\right) \mathbf{1} + d \mathbf{M} \mathbf{p}, \quad d = 0.85
\end{equation}
Simple cycles are detected via Johnson's algorithm, alerting users to circular architectural couplings.

\subsubsection{J. Pull Request Blast-Radius Expansion}
Given diff hunks $H = \{h_1, \dots, h_m\}$ touching lines $[l_s, l_e]$ in file $F$, touched AST symbols are extracted:
\begin{equation}
S_{\text{touched}} = \{s \in \text{Symbols}(F) \mid [l_s, l_e] \cap [s.l_s, s.l_e] \ne \emptyset\}
\end{equation}
Callers are retrieved via a 1-hop reverse traversal of the file dependency graph:
\begin{equation}
\text{BlastRadius}(S_{\text{touched}}) = \{u \in V \mid (u, F) \in E\}
\end{equation}

\noindent\textbf{Data Structures Used}
\begin{table}[H]
\centering
\caption{Main data structures and where they are used}
\begin{tabularx}{\textwidth}{|L{3.8cm}|X|}
\hline
\rowcolor{lightgray}
\textbf{Data Structure} & \textbf{Usage in RepoGPT} \\ \hline
Tree-sitter CST / AST & Concrete syntax tree representations across 5 supported programming languages. \\ \hline
Pydantic v2 Models & Typed runtime validation for API schemas, AST symbols, chunks, and findings. \\ \hline
Inverted BM25 Index & Token postings lists with document frequency arrays for exact lexical matching. \\ \hline
HNSW Vector Index & Hierarchical Navigable Small World graphs for fast 384-d approximate nearest neighbors. \\ \hline
NetworkX DiGraph & Directed multi-graph storing file and symbol dependencies with PageRank calculations. \\ \hline
LangGraph StateGraph & Cyclic state machine holding query context, retry counts, and retrieval candidates. \\ \hline
Redis Pub/Sub Queue & Real-time Server-Sent Events (SSE) progress broadcasting and Celery task broker. \\ \hline
\end{tabularx}
\end{table}

\subsection{Data / Data Characteristics}
RepoGPT processes structured and unstructured source code artifacts:
\begin{itemize}[leftmargin=1.5em]
  \item \textbf{Source Files:} Code files spanning Python, TypeScript, JavaScript, Java, Go, JSON, YAML, and Markdown.
  \item \textbf{Unified Diffs:} Standard git patch files detailing added, modified, and removed line hunks.
  \item \textbf{AST Symbols:} Structural records containing identifiers, signatures, line ranges, and docstrings.
\end{itemize}

\begin{table}[H]
\centering
\caption{Primary data sources}
\begin{tabularx}{\textwidth}{|L{2.8cm}|X|X|C{2.0cm}|}
\hline
\rowcolor{lightgray}
\textbf{Source} & \textbf{What it provides} & \textbf{Acquisition Method} & \textbf{Frequency} \\ \hline
GitHub REST API & Repository tarballs, pull request diffs, metadata, and webhooks & HTTPS via \texttt{httpx} with optional user PAT & On-demand / Webhook \\ \hline
ZIP Upload & Complete repository source trees & Multipart HTTP POST form upload & On-demand \\ \hline
Developer Input & Natural-language queries, review triage actions, and settings & REST API requests with JWT authentication & Continuous \\ \hline
Static Linters & Syntax and security warning diagnostics (E9, F, B, S) & Subprocess invocation of Ruff (E9, F, B, S rules) & Per PR review \\ \hline
\end{tabularx}
\end{table}

\noindent\textbf{Baseline Dataset Reuse.} To ensure reproducible benchmarking, RepoGPT includes two standardized baseline repositories:
\begin{enumerate}[leftmargin=2em]
  \item \textbf{TaskFlow Fixture Repository:} A complete 37-file multi-tier application incorporating a FastAPI backend, React 19 frontend, Go background worker, Java reporting CLI, and Docker configurations.
  \item \textbf{TaskFlow 30Q Ground-Truth Benchmark:} 30 multifaceted questions covering architecture, authentication lifecycle, database transactions, background workers, and error models.
\end{enumerate}

\begin{table}[H]
\centering
\caption{Characteristics of the TaskFlow baseline dataset}
\begin{tabularx}{\textwidth}{|L{4.2cm}|X|}
\hline
\rowcolor{lightgray}
\textbf{Characteristic} & \textbf{Value in Baseline Snapshot} \\ \hline
Total Files & 37 source and configuration files \\ \hline
Total Lines & 1,224 lines across all files \\ \hline
Lines by Language & Python 518, TypeScript/TSX 282, Go 103, Java 72, configuration and docs 249 \\ \hline
Symbols and Chunks & Reported by the ingestion job; recorded with the benchmark run \\ \hline
\end{tabularx}
\end{table}

\begin{table}[H]
\centering
\caption{Planted defect patches in the Phase 2 code review benchmark}
\begin{tabularx}{\textwidth}{|C{1.0cm}|L{3.4cm}|C{2.4cm}|X|}
\hline
\rowcolor{lightgray}
\textbf{ID} & \textbf{Defect Pattern} & \textbf{Severity Tier} & \textbf{Target Verification Goal} \\ \hline
01 & Raw SQL string interpolation & Critical / Security & Tests detection of SQL injection vulnerabilities. \\ \hline
02 & Missing auth dependency & Critical / Security & Tests detection of authorization bypass regressions. \\ \hline
03 & Shared state race condition & High / Concurrency & Tests detection of thread safety and locking errors. \\ \hline
04 & Sensitive token logging & High / Privacy & Tests detection of credential leaks in log outputs. \\ \hline
05 & Breaking caller contract & Medium / Contract & Tests detection of cross-file caller signature mismatch. \\ \hline
06 & N+1 query loop & Medium / Performance & Tests detection of repeated database calls in loops. \\ \hline
\end{tabularx}
\end{table}

\subsection{SWOT Analysis}
Table 2.6 summarizes the strategic strengths, weaknesses, opportunities, and threats associated with the RepoGPT platform.

\begin{table}[H]
\centering
\caption{SWOT analysis of RepoGPT}
\begin{tabularx}{\textwidth}{|X|X|}
\hline
\rowcolor{lightgray}
\textbf{STRENGTHS (Internal)} & \textbf{WEAKNESSES (Internal)} \\ \hline
\begin{itemize}[leftmargin=1.0em]
  \item Deterministic AST symbol chunking preserves syntax integrity.
  \item Verifiable $[S\#]$ inline citations prevent ungrounded assertions.
  \item Four-factor confidence calibration provides transparent reliability metrics.
  \item 100\% zero-key offline execution capability.
  \item 230 automated backend tests passing (about 72\% coverage).
\end{itemize} &
\begin{itemize}[leftmargin=1.0em]
  \item Full AST parsing limited to 5 languages (others use window fallback).
  \item Single-repository scope per workspace (multi-repo cross-indexing planned).
  \item CPU embedding latency scales linearly with file count on large archives.
\end{itemize} \\ \hline
\rowcolor{lightgray}
\textbf{OPPORTUNITIES (External)} & \textbf{THREATS (External)} \\ \hline
\begin{itemize}[leftmargin=1.0em]
  \item Growing developer demand for verifiable, auditable AI coding assistants.
  \item High enterprise interest in automated PR review and onboarding tools.
  \item Integration with self-hosted Ollama runtimes for sovereign data security.
\end{itemize} &
\begin{itemize}[leftmargin=1.0em]
  \item Rapid emergence of proprietary enterprise AI coding assistants.
  \item Frequent updates to upstream Tree-sitter grammar specifications.
  \item GitHub REST API rate limits on unauthenticated IP addresses.
\end{itemize} \\ \hline
\end{tabularx}
\end{table}

\noindent\textbf{Justification.} RepoGPT's core defensibility rests on deterministic grounding, verifiable line citations, and caller blast-radius PR reviews. By treating code as structured syntax trees rather than unstructured text, RepoGPT provides a reliable, open-source alternative to black-box commercial tools.

\subsection{Project Features}
Figure 2.1 depicts the Level-2 use case model of RepoGPT, showing the interactions between software engineers, system administrators, and external cloud services.

\begin{figure}[H]
\centering
\begin{tikzpicture}[scale=0.88, every node/.style={transform shape}]
  \tikzstyle{actor} = [draw, circle, minimum size=0.8cm, line width=0.8pt]
  \tikzstyle{usecase} = [ellipse, draw=upesnavy, fill=blue!4, text width=3.4cm, text centered, minimum height=0.7cm, font=\scriptsize, line width=0.6pt]
  \tikzstyle{sysbox} = [draw=gray!80, fill=white, rounded corners=4pt, line width=0.8pt]

  % System Boundary
  \draw[sysbox] (0,-0.5) rectangle (10.5,10.0);
  \node[font=\small\bfseries\color{upesnavy}] at (5.25,9.6) {RepoGPT Code Intelligence Platform};

  % Actors
  \node[actor] (dev) at (-2.0, 5.0) {};
  \node[below=0.1cm of dev, font=\scriptsize\bfseries] {Developer / Reviewer};

  \node[actor] (admin) at (-2.0, 1.5) {};
  \node[below=0.1cm of admin, font=\scriptsize\bfseries] {System Admin};

  \node[draw=orange!80!black, fill=orange!5, rounded corners=2pt, font=\scriptsize\bfseries] (gh) at (12.5, 7.5) {GitHub API};
  \node[draw=purple!80!black, fill=purple!5, rounded corners=2pt, font=\scriptsize\bfseries] (llm) at (12.5, 3.5) {LLM Providers};

  % Use Cases
  \node[usecase] (uc1) at (5.25, 8.8) {Ingest Repository (URL / ZIP)};
  \node[usecase] (uc2) at (5.25, 7.8) {Inspect Architecture \& Overview};
  \node[usecase] (uc3) at (5.25, 6.8) {Ask RepoGPT (Grounded Q\&A)};
  \node[usecase] (uc4) at (5.25, 5.8) {Explore AST Symbol Tree \& Lines};
  \node[usecase] (uc5) at (5.25, 4.8) {Visualize Dependency Call Graph};
  \node[usecase] (uc6) at (5.25, 3.8) {Submit PR Diff for Review};
  \node[usecase] (uc7) at (5.25, 2.8) {Triage Review Findings};
  \node[usecase] (uc8) at (5.25, 1.8) {Publish Review Comments to GitHub};
  \node[usecase] (uc9) at (5.25, 0.8) {Run Retrieval Benchmarks};
  \node[usecase] (uc10) at (5.25, -0.2) {Monitor Worker Queues \& Users};

  % Associations
  \draw[->, line width=0.6pt] (dev) -- (uc1);
  \draw[->, line width=0.6pt] (dev) -- (uc2);
  \draw[->, line width=0.6pt] (dev) -- (uc3);
  \draw[->, line width=0.6pt] (dev) -- (uc4);
  \draw[->, line width=0.6pt] (dev) -- (uc5);
  \draw[->, line width=0.6pt] (dev) -- (uc6);
  \draw[->, line width=0.6pt] (dev) -- (uc7);
  \draw[->, line width=0.6pt] (dev) -- (uc8);
  \draw[->, line width=0.6pt] (dev) -- (uc9);

  \draw[->, line width=0.6pt] (admin) -- (uc10);
  \draw[->, line width=0.6pt] (admin) -- (uc9);

  \draw[<-, dashed, line width=0.6pt] (uc1) -- (gh);
  \draw[->, dashed, line width=0.6pt] (uc8) -- (gh);
  \draw[<->, dashed, line width=0.6pt] (uc3) -- (llm);
  \draw[<->, dashed, line width=0.6pt] (uc6) -- (llm);
\end{tikzpicture}
\caption{Level-2 use case model of the RepoGPT platform}
\label{fig:use_case_diagram}
\end{figure}

\begin{table}[H]
\centering
\caption{Feature modules of RepoGPT}
\begin{tabularx}{\textwidth}{|L{3.4cm}|X|}
\hline
\rowcolor{lightgray}
\textbf{Module} & \textbf{Functional Responsibilities} \\ \hline
Archive Ingestion & Validates repository URLs and ZIP files; applies security filters; extracts files safely. \\ \hline
AST Concrete Parsing & Parses 5 languages via Tree-sitter CSTs; extracts classes, functions, and docstrings. \\ \hline
Secret Redaction & Known token patterns plus sensitive-key assignments (entropy and shape checks); redacts before indexing. \\ \hline
Code Chunking & Slices symbols into $\le 512$ token blocks, prepending file and module metadata headers. \\ \hline
Multi-Tier Indexing & Builds FastEmbed vectors (384-d), inverted BM25s tokens, and NetworkX call graphs. \\ \hline
Adaptive Query Router & Routes developer questions to keyword, dense vector, or hybrid reranked retrieval. \\ \hline
Hybrid RRF Retrieval & Merges BM25 lexical scores and vector similarities using Reciprocal Rank Fusion ($k=60$). \\ \hline
Cross-Encoder Reranker & Refines candidate chunks using \texttt{ms-marco-MiniLM-L-6-v2} down to top 8 context windows. \\ \hline
LangGraph QA Agent & 10-node state machine managing context sufficiency, HyDE reformulation, and SSE tokens. \\ \hline
Citation Verifier & Verifies $[S\#]$ tokens against retrieved chunks; calculates 4-factor calibrated confidence. \\ \hline
Interactive Visualizer & Renders React Flow/ELK dependency graphs, PageRank centrality, and cycle alerts. \\ \hline
Blast-Radius PR Review & Retrieves code from files that import or call the changed file (1-hop); runs Ruff; triages findings. \\ \hline
\end{tabularx}
\end{table}

\subsection{User Classes and Characteristics}
\begin{table}[H]
\centering
\caption{User classes and their characteristics}
\begin{tabularx}{\textwidth}{|L{2.8cm}|X|C{2.0cm}|C{2.0cm}|L{2.8cm}|}
\hline
\rowcolor{lightgray}
\textbf{User Class} & \textbf{Description} & \textbf{Tech Skill} & \textbf{Frequency} & \textbf{Primary Access} \\ \hline
Junior Developer & Onboarding engineer exploring architecture and call flows & Medium & Daily & Overview, Chat, Explorer, Graph \\ \hline
Senior Reviewer & Staff engineer evaluating PR diffs and caller blast radiuses & High & Daily & PR Reviews, Triage, Graph, Chat \\ \hline
Open-Source Contributor & External contributor submitting patches & Medium & Occasional & Chat, Overview, Explorer \\ \hline
System Administrator & Manages users, worker queues, and infrastructure & High & Daily & Admin console, telemetry, audit logs \\ \hline
Security Auditor & Inspects secret redaction logs and data access boundaries & High & Rare & Audit logs, secret logs, settings \\ \hline
\end{tabularx}
\end{table}

\subsection{Design and Implementation Constraints}
\noindent\textbf{Hardware Boundary Conditions}
\begin{itemize}[leftmargin=1.5em]
  \item \textbf{Reference Server:} 2 virtual CPUs, 4 GB RAM, 20 GB SSD running Docker Compose. Ingestion of 15,000 LOC repositories operates within 2.5 GB memory limits.
  \item \textbf{Development Workstation:} 8 GB RAM, modern multi-core x86\_64 or ARM64 processor, Chrome or Firefox browser.
  \item \textbf{CPU-Only Embeddings:} FastEmbed ONNX runtime operates without requiring GPU or CUDA drivers.
\end{itemize}

\noindent\textbf{Reference Software Model}
\begin{itemize}[leftmargin=1.5em]
  \item \textbf{Process Model:} Iterative and incremental milestone methodology across 13 stages (M0--M12).
  \item \textbf{Architecture:} Layered client-server architecture with separation between API routers (\texttt{app/api}), services (\texttt{app/services}), agentic state graphs (\texttt{app/agents}), persistence (\texttt{app/db}) and schemas (\texttt{app/schemas}).
\end{itemize}

\begin{table}[H]
\centering
\caption{Interfaces to external systems}
\begin{tabularx}{\textwidth}{|L{3.2cm}|L{3.2cm}|X|}
\hline
\rowcolor{lightgray}
\textbf{External System} & \textbf{Protocol / Format} & \textbf{Purpose and Operating Rule} \\ \hline
GitHub REST API & HTTPS / JSON & Ingests tarballs, fetches PR diffs, and publishes review comments via authenticated PAT. \\ \hline
LLM Inference APIs & HTTPS / REST & Streams generated tokens and answers (Gemini, Claude, OpenAI, Ollama). \\ \hline
Tree-sitter Grammars & C FFI bindings & Incremental parsing of concrete syntax trees into Python symbol dictionaries. \\ \hline
ChromaDB Server & HTTP / REST & Vector persistence and HNSW approximate nearest neighbor search. \\ \hline
Redis 7 & RESP protocol & Distributed Celery task brokering, rate-limit counters, and SSE pub/sub channels. \\ \hline
\end{tabularx}
\end{table}

\begin{table}[H]
\centering
\caption{Technologies and tools}
\begin{tabularx}{\textwidth}{|L{3.0cm}|X|}
\hline
\rowcolor{lightgray}
\textbf{Area} & \textbf{Specific Technologies and Pinned Tooling} \\ \hline
Backend Core & Python 3.12, FastAPI 0.115, Uvicorn, Pydantic v2, PyMongo Async (MongoDB 8.0) \\ \hline
Agentic RAG & LangGraph StateGraph, FastEmbed ONNX (bge-small, 384-d), bm25s, TextCrossEncoder \\ \hline
Code Analysis & Tree-sitter + Language Pack (Python, TS, JS, Java, Go), NetworkX, unidiff, Ruff \\ \hline
Web Frontend & React 19, TypeScript strict, Vite, Tailwind CSS v4, Radix UI, TanStack Query v5, Zustand \\ \hline
Graph Visualization & @xyflow/react, ELKjs hierarchical layout, Recharts \\ \hline
Security & Argon2id (\texttt{argon2-cffi}), PyJWT, Cryptography (Fernet: AES-128-CBC + HMAC-SHA256) \\ \hline
DevOps & Docker Compose v2, Caddy 2 reverse proxy, GitHub Actions, pre-commit, Gitleaks \\ \hline
\end{tabularx}
\end{table}

\noindent\textbf{Parallel Operations and Concurrency}
\begin{itemize}[leftmargin=1.5em]
  \item Ingestion jobs execute asynchronously via Celery distributed workers, broadcasting live progress over Redis pub/sub to frontend SSE listeners.
  \item Repository operations are protected by distributed locks (\texttt{lock:repo:\{id\}}), preventing concurrent corrupting mutations.
  \item Retrieval and reranking utilize multi-threaded ONNX CPU runtimes for parallel vector inference.
\end{itemize}

\subsection{Design Diagrams}

\subsubsection{Layered Architecture Diagram}
Figure 2.2 details the six architectural tiers of RepoGPT, showing the flow of control and data across clients, gateway, application core, agentic intelligence, persistence, and external services.

\begin{figure}[H]
\centering
\begin{tikzpicture}[scale=0.9, every node/.style={transform shape}]
  \tikzstyle{tier} = [draw=upesnavy, fill=blue!3, rounded corners=3pt, text width=14.0cm, minimum height=1.1cm, inner sep=6pt, font=\scriptsize, line width=0.7pt]

  \node[tier, fill=green!4, draw=accentgreen!80!black] (t1) {
    \textbf{Presentation Layer (Clients)}\\
    React 19 SPA \textbar\ TypeScript \textbar\ Tailwind CSS v4 \textbar\ Zustand \textbar\ Command Palette (Cmd+K) \textbar\ @xyflow/react Graph
  };

  \node[tier, below=0.35cm of t1, fill=gray!8, draw=gray!60] (t2) {
    \textbf{Gateway \& Reverse Proxy Tier}\\
    Caddy 2 Reverse Proxy \textbar\ Automatic TLS \textbar\ Security Headers (CSP, HSTS) \textbar\ Static Asset Caching \textbar\ SSE Proxy
  };

  \node[tier, below=0.35cm of t2] (t3) {
    \textbf{Application \& Interface Tier (FastAPI Core)}\\
    Async REST API (/api/v1) \textbar\ JWT Authentication \textbar\ Rate Limiting \textbar\ Scoped Route Guard \textbar\ SSE Event Streaming
  };

  \node[tier, below=0.35cm of t3, fill=blue!6] (t4) {
    \textbf{Agentic Intelligence \& Worker Tier}\\
    LangGraph StateGraph \textbar\ Hybrid RRF ($k=60$) \textbar\ Cross-Encoder \textbar\ Tree-sitter CST \textbar\ Celery Workers \textbar\ Ruff
  };

  \node[tier, below=0.35cm of t4, fill=orange!4, draw=orange!80!black] (t5) {
    \textbf{Data Persistence \& Storage Tier}\\
    MongoDB 8.0 (Documents) \textbar\ Redis 7 (Broker/Cache) \textbar\ ChromaDB / FAISS (384-d Vectors) \textbar\ Local Snapshots
  };

  \node[tier, below=0.35cm of t5, fill=purple!4, draw=purple!80!black] (t6) {
    \textbf{External Systems Tier}\\
    GitHub REST API (Tarballs, PRs, Webhooks) \textbar\ LLM Providers (Gemini, Claude, OpenAI, Ollama)
  };

  \draw[->, line width=0.8pt] (t1) -- (t2);
  \draw[->, line width=0.8pt] (t2) -- (t3);
  \draw[->, line width=0.8pt] (t3) -- (t4);
  \draw[->, line width=0.8pt] (t4) -- (t5);
  \draw[<->, dashed, line width=0.8pt] (t4) -- (t6);
\end{tikzpicture}
\caption{Layered architecture of the RepoGPT platform}
\label{fig:layered_architecture}
\end{figure}

\subsubsection{Data-to-Intelligence Pipeline}
Figure 2.3 maps the complete end-to-end data processing lifecycle from raw repository code to grounded developer intelligence.

\begin{figure}[H]
\centering
\begin{tikzpicture}[scale=0.85, every node/.style={transform shape}]
  \tikzstyle{pstep} = [rectangle, draw=upesnavy, fill=blue!4, rounded corners=2pt, text width=2.4cm, text centered, minimum height=1.1cm, font=\tiny, line width=0.6pt]
  \tikzstyle{parrow} = [draw=upesnavy, -{Latex[length=1.8mm]}, line width=0.7pt]

  % Row 1
  \node[pstep] (s1) {\textbf{1. Fetch}\\{GitHub tarball / ZIP archive}};
  \node[pstep, right=0.4cm of s1] (s2) {\textbf{2. Sanitize}\\{Filter files, redact secrets}};
  \node[pstep, right=0.4cm of s2] (s3) {\textbf{3. Parse CST}\\{Tree-sitter AST symbol extraction}};
  \node[pstep, right=0.4cm of s3] (s4) {\textbf{4. Chunk}\\{Symbol-aware blocks with headers}};
  \node[pstep, right=0.4cm of s4] (s5) {\textbf{5. Multi-Index}\\{384-d FastEmbed + BM25s + NetworkX}};

  % Row 2
  \node[pstep, below=1.2cm of s5] (s6) {\textbf{6. Query Route}\\{Intent classifier $\to$ Keyword/Vector/RRF}};
  \node[pstep, left=0.4cm of s6] (s7) {\textbf{7. Rerank}\\{Cross-Encoder top 30 $\to$ top 8}};
  \node[pstep, left=0.4cm of s7] (s8) {\textbf{8. Sufficiency}\\{Assess score $\ge 0.30$ or HyDE expand}};
  \node[pstep, left=0.4cm of s8] (s9) {\textbf{9. Synthesize}\\{Answer with $[S\#]$ citations}};
  \node[pstep, left=0.4cm of s9] (s10) {\textbf{10. Verify}\\{Validate citations \& calibrate confidence}};

  % Arrows
  \path[parrow] (s1) -- (s2);
  \path[parrow] (s2) -- (s3);
  \path[parrow] (s3) -- (s4);
  \path[parrow] (s4) -- (s5);
  \path[parrow] (s5) -- (s6);
  \path[parrow] (s6) -- (s7);
  \path[parrow] (s7) -- (s8);
  \path[parrow] (s8) -- (s9);
  \path[parrow] (s9) -- (s10);
\end{tikzpicture}
\caption{Data-to-intelligence processing pipeline of RepoGPT}
\label{fig:data_pipeline}
\end{figure}

\subsubsection{PERT Project Schedule Analysis}
The project was executed over 16 calendar weeks (3 August to 20 November 2026). Table 2.11 defines the activity dependencies, durations, early/late times, and slack. The critical path comprises activities \textbf{A $\to$ D $\to$ E $\to$ F $\to$ G $\to$ J $\to$ M $\to$ N} (16 weeks, zero slack), shown in Figure 2.4.

\begin{table}[H]
\centering
\caption{PERT activity table (durations in weeks)}
\begin{tabularx}{\textwidth}{|C{0.8cm}|X|C{1.0cm}|C{1.4cm}|C{0.8cm}|C{0.8cm}|C{0.8cm}|C{0.8cm}|C{1.0cm}|}
\hline
\rowcolor{lightgray}
\textbf{ID} & \textbf{Activity Description} & \textbf{Dur.} & \textbf{Predecessor} & \textbf{ES} & \textbf{EF} & \textbf{LS} & \textbf{LF} & \textbf{Slack} \\ \hline
A & Problem formulation \& requirement gathering & 1 & -- & 0 & 1 & 0 & 1 & \textbf{0} \\ \hline
B & Literature review \& technology selection & 2 & A & 1 & 3 & 4 & 6 & 3 \\ \hline
C & TaskFlow fixture repository \& baseline data & 2 & A & 1 & 3 & 2 & 4 & 1 \\ \hline
D & Foundation: FastAPI, Celery, Auth, Security & 3 & A & 1 & 4 & 1 & 4 & \textbf{0} \\ \hline
E & Tree-sitter AST parsing \& secret redaction & 2 & C, D & 4 & 6 & 4 & 6 & \textbf{0} \\ \hline
F & Multi-index store: ChromaDB, BM25s, Graph & 3 & B, E & 6 & 9 & 6 & 9 & \textbf{0} \\ \hline
G & LangGraph Agentic QA, RRF, Cross-Encoder & 2 & F & 9 & 11 & 9 & 11 & \textbf{0} \\ \hline
H & React 19 SPA frontend shell \& Explorer UI & 3 & D & 4 & 7 & 6 & 9 & 2 \\ \hline
I & Citation verification \& confidence calibration & 2 & E, H & 7 & 9 & 9 & 11 & 2 \\ \hline
J & Phase 2: Context-aware PR review engine & 2 & G, I & 11 & 13 & 11 & 13 & \textbf{0} \\ \hline
K & Caddy proxy, Docker Compose \& EC2 scripts & 2 & D & 4 & 6 & 11 & 13 & 7 \\ \hline
L & SRS preparation \& mentor review milestones & 2 & B & 3 & 5 & 13 & 15 & 10 \\ \hline
M & Multi-strategy evaluation \& security audit & 2 & J, K & 13 & 15 & 13 & 15 & \textbf{0} \\ \hline
N & Final project report, demo video \& defense & 1 & L, M & 15 & 16 & 15 & 16 & \textbf{0} \\ \hline
\end{tabularx}
\end{table}

\begin{figure}[H]
\centering
\resizebox{\textwidth}{!}{%
\begin{tikzpicture}[scale=0.82, every node/.style={transform shape}]
  \tikzstyle{pnode} = [rectangle, draw=upesnavy, fill=white, rounded corners=2pt, minimum width=2.4cm, minimum height=1.1cm, inner sep=3pt, font=\tiny, line width=0.6pt]
  \tikzstyle{critnode} = [rectangle, draw=accentred, fill=red!4, rounded corners=2pt, minimum width=2.4cm, minimum height=1.1cm, inner sep=3pt, font=\tiny, line width=1.0pt]
  \tikzstyle{critarrow} = [draw=accentred, -{Latex[length=2.2mm]}, line width=1.2pt]
  \tikzstyle{normarrow} = [draw=gray!80, -{Latex[length=2.0mm]}, line width=0.7pt]

  % Macro for PERT box
  % #1=ID, #2=Name, #3=Dur, #4=ES, #5=EF, #6=LS, #7=LF, #8=Slack
  \newcommand{\pertbox}[8]{%
    \begin{tabular}{|c|c|c|}
      \hline
      #4 & #3 & #5 \\ \hline
      \multicolumn{3}{|c|}{\textbf{#1}: #2} \\ \hline
      #6 & #8 & #7 \\ \hline
    \end{tabular}%
  }

  % Nodes
  \node[critnode] (A) at (0, 4) {\pertbox{A}{Problem Study}{1}{0}{1}{0}{1}{0}};
  \node[critnode] (D) at (3.5, 4) {\pertbox{D}{Foundation}{3}{1}{4}{1}{4}{0}};
  \node[pnode] (B) at (3.5, 7) {\pertbox{B}{Literature}{2}{1}{3}{4}{6}{3}};
  \node[pnode] (C) at (3.5, 1) {\pertbox{C}{TaskFlow Data}{2}{1}{3}{2}{4}{1}};

  \node[critnode] (E) at (7.0, 4) {\pertbox{E}{AST Parsing}{2}{4}{6}{4}{6}{0}};
  \node[pnode] (H) at (7.0, 1) {\pertbox{H}{React UI Shell}{3}{4}{7}{6}{9}{2}};
  \node[pnode] (K) at (7.0, 7) {\pertbox{K}{Docker/Caddy}{2}{4}{6}{11}{13}{7}};

  \node[critnode] (F) at (10.5, 4) {\pertbox{F}{Multi-Index}{3}{6}{9}{6}{9}{0}};
  \node[pnode] (I) at (10.5, 1) {\pertbox{I}{Citations}{2}{7}{9}{9}{11}{2}};
  \node[pnode] (L) at (10.5, 7) {\pertbox{L}{SRS Prep}{2}{3}{5}{13}{15}{10}};

  \node[critnode] (G) at (14.0, 4) {\pertbox{G}{LangGraph QA}{2}{9}{11}{9}{11}{0}};
  \node[critnode] (J) at (17.5, 4) {\pertbox{J}{PR Review}{2}{11}{13}{11}{13}{0}};
  \node[critnode] (M) at (21.0, 4) {\pertbox{M}{Evaluation}{2}{13}{15}{13}{15}{0}};
  \node[critnode] (N) at (24.5, 4) {\pertbox{N}{Final Report}{1}{15}{16}{15}{16}{0}};

  % Critical Path Arrows (Red)
  \path[critarrow] (A) -- (D);
  \path[critarrow] (D) -- (E);
  \path[critarrow] (E) -- (F);
  \path[critarrow] (F) -- (G);
  \path[critarrow] (G) -- (J);
  \path[critarrow] (J) -- (M);
  \path[critarrow] (M) -- (N);

  % Non-critical arrows (Gray)
  \path[normarrow] (A) |- (B);
  \path[normarrow] (A) |- (C);
  \path[normarrow] (B) -| (F);
  \path[normarrow] (C) -- (E);
  \path[normarrow] (D) |- (H);
  \path[normarrow] (D) |- (K);
  \path[normarrow] (E) |- (I);
  \path[normarrow] (H) -- (I);
  \path[normarrow] (I) |- (J);
  \path[normarrow] (K) |- (M);
  \path[normarrow] (B) -- (L);
  \path[normarrow] (L) -| (N);
\end{tikzpicture}}
\caption{PERT network of the RepoGPT project (critical path in red)}
\label{fig:pert_network}
\end{figure}

\begin{figure}[H]
\centering
\resizebox{\textwidth}{!}{%
\begin{tikzpicture}[scale=0.82, every node/.style={transform shape}]
  % Calendar header
  \draw[fill=gray!15, line width=0.5pt] (0, 7.5) rectangle (16, 8.2);
  \node[font=\scriptsize\bfseries] at (2, 7.85) {August 2026};
  \node[font=\scriptsize\bfseries] at (6, 7.85) {September 2026};
  \node[font=\scriptsize\bfseries] at (10, 7.85) {October 2026};
  \node[font=\scriptsize\bfseries] at (14, 7.85) {November 2026};

  \foreach \w in {1,...,16} {
    \draw[gray!30, line width=0.4pt] (\w-1, 0) -- (\w-1, 7.5);
    \node[font=\tiny] at (\w-0.5, 7.2) {\w};
  }
  \draw[gray!30, line width=0.4pt] (16, 0) -- (16, 7.5);

  % Task bars
  % Macro: y, start, dur, color, label
  \newcommand{\ganttbar}[5]{%
    \draw[fill=#4, line width=0.5pt] (#2, #1) rectangle (#2+#3, #1+0.35);
    \node[left, font=\tiny\bfseries] at (#2-0.1, #1+0.18) {#5};
  }

  \ganttbar{6.6}{0}{1}{accentred!80}{A. Problem study}
  \ganttbar{6.1}{1}{2}{headerblue!60}{B. Literature review}
  \ganttbar{5.6}{1}{2}{headerblue!60}{C. TaskFlow fixture}
  \ganttbar{5.1}{1}{3}{accentred!80}{D. Foundation (FastAPI/Auth)}
  \ganttbar{4.6}{4}{2}{accentred!80}{E. Tree-sitter AST}
  \ganttbar{4.1}{4}{3}{headerblue!60}{H. React SPA shell}
  \ganttbar{3.6}{4}{2}{headerblue!60}{K. Docker/Caddy stack}
  \ganttbar{3.1}{6}{3}{accentred!80}{F. Multi-index store}
  \ganttbar{2.6}{7}{2}{headerblue!60}{I. Citation verification}
  \ganttbar{2.1}{9}{2}{accentred!80}{G. LangGraph QA engine}
  \ganttbar{1.6}{3}{2}{headerblue!60}{L. SRS preparation}
  \ganttbar{1.1}{11}{2}{accentred!80}{J. Phase 2 PR review}
  \ganttbar{0.6}{13}{2}{accentred!80}{M. Benchmark evaluation}
  \ganttbar{0.1}{15}{1}{accentred!80}{N. Final report \& defense}
\end{tikzpicture}}
\caption{Gantt chart of the RepoGPT project schedule (critical path in red)}
\label{fig:gantt_chart}
\end{figure}

\subsection{Assumptions and Dependencies}
\noindent\textbf{Assumptions}
\begin{enumerate}[leftmargin=2em]
  \item Ingested repositories follow standard software project layouts with accessible source files.
  \item Developers have access to standard web browsers (Chrome, Firefox) with JavaScript enabled.
  \item The TaskFlow 30Q ground truth accurately reflects developer codebase comprehension queries.
\end{enumerate}

\noindent\textbf{Dependencies}
\begin{enumerate}[leftmargin=2em]
  \item GitHub REST API v3 for tarball downloads and pull request diff retrieval.
  \item Pinned Tree-sitter language parsers for concrete syntax tree parsing.
  \item FastEmbed ONNX runtimes for 384-d vector embedding generation.
  \item Compliance with India's Digital Personal Data Protection Act, 2023 [22] regarding secret redaction.
\end{enumerate}
"""
