# -*- coding: utf-8 -*-
"""Part II Section 3 (Non-Functional Requirements) and Appendices A, B, C for RepoGPT."""

def get_appendices():
    return r"""% ---------------------------------------------------------
% 3. NON-FUNCTIONAL REQUIREMENTS
% ---------------------------------------------------------
\newpage
\section{NON-FUNCTIONAL REQUIREMENTS}

\subsection{Performance Requirements}
Unless specified otherwise, performance targets apply to a standard multi-service repository (15,000 LOC, $\sim$500 symbols) running on the 4 GB RAM reference server with up to 20 concurrent users.

\begin{table}[H]
\centering
\caption{Performance requirements}
\begin{tabularx}{\textwidth}{|C{1.6cm}|X|L{4.2cm}|}
\hline
\rowcolor{lightgray}
\textbf{ID} & \textbf{Requirement Title} & \textbf{Target Metric} \\ \hline
NFR-P1 & Endpoint Latency (p95) & 95\% of read API requests complete in $<200$~ms \\ \hline
NFR-P2 & Archive Ingestion Throughput & 10,000 LOC ingested, parsed, and indexed in $<45$~seconds \\ \hline
NFR-P3 & Hybrid Retrieval Latency & Concurrent BM25 + Vector + RRF completes in $<120$~ms (p50) \\ \hline
NFR-P4 & Neural Reranker Latency & Cross-encoder top 30 rerank completes in $<150$~ms \\ \hline
NFR-P5 & Progress Feedback & SSE status events (routing, retrieving) within $<800$~ms; the verified answer follows (true token streaming is future work) \\ \hline
NFR-P6 & SPA Initial Load & Web bundle first paint in $<2.5$~seconds on standard 4G network \\ \hline
NFR-P7 & Background Task Isolation & Ingestion runs via Celery; PR reviews and evaluation runs currently run in the API process (planned move to Celery) \\ \hline
NFR-P8 & Concurrency Ceiling & Serves 20 concurrent users with 0\% server drop errors \\ \hline
NFR-P9 & Health Probe Latency & \texttt{/health/live} and \texttt{/health/ready} respond in $<50$~ms \\ \hline
NFR-P10 & Cache Hit Response Time & Cached question/embedding requests respond in $<30$~ms \\ \hline
NFR-P11 & PR Blast-Radius Traversal & Call-graph caller traversal completes in $<350$~ms for 10 diff hunks \\ \hline
\end{tabularx}
\end{table}

\subsection{Security Requirements}
RepoGPT handles private source code; security is a fundamental architectural prerequisite, not an afterthought. The system adheres to the OWASP Top 10 [21] and India's DPDP Act, 2023 [22].

\subsubsection{Authentication and Session Controls}
\begin{itemize}[leftmargin=1.5em]
  \item Passwords hashed exclusively using Argon2id with cryptographically random salts; plain text is never logged or stored.
  \item Sessions use signed JSON Web Tokens (15-minute expiry) and rotating refresh tokens with automatic theft reuse revocation.
  \item Personal Access Tokens (PATs) for GitHub are encrypted at rest with Fernet (AES-128-CBC with HMAC-SHA256) and are never placed in the job queue.
\end{itemize}

\subsubsection{Authorization and Anti-Enumeration}
\begin{itemize}[leftmargin=1.5em]
  \item Scoped resources (repositories, conversations, jobs, reviews, evaluation runs) are checked against the caller's role on the owning repository.
  \item Accessing unauthorized or nonexistent resources strictly returns HTTP 404 (eliminating resource enumeration attacks).
  \item Administrative endpoints enforce explicit \texttt{require\_role("admin")} validation.
\end{itemize}

\subsubsection{Zero Code Execution and Safe Public Surfaces}
\begin{itemize}[leftmargin=1.5em]
  \item Repositories are treated strictly as inert text. The backend never imports, builds, runs, or executes ingested code.
  \item Ruff runs in an isolated temporary directory with a timeout; it only parses the files, never executes them.
  \item Markdown renderers enforce strict HTML sanitization via \texttt{rehype-sanitize}, stripping executable scripts and inline event handlers.
\end{itemize}

\subsection{Software Quality Attributes}
Table 3.2 defines how RepoGPT satisfies the ISO/IEC 25010 product quality model [28].

\begin{table}[H]
\centering
\caption{Software quality attributes}
\begin{tabularx}{\textwidth}{|L{2.8cm}|X|}
\hline
\rowcolor{lightgray}
\textbf{Attribute} & \textbf{Architectural Fulfillment in RepoGPT} \\ \hline
Adaptability & Pluggable provider abstractions for LLM APIs (Gemini, Claude, OpenAI, Ollama) and vector databases (ChromaDB, FAISS). \\ \hline
Availability & Automatic Docker service restarts; decoupled Celery background worker queues; 99.5\% monthly uptime target. \\ \hline
Correctness & Answers must cite retrieved sources with $[S\#]$; invalid citations are removed and a four-factor confidence score reports grounding. \\ \hline
Maintainability & Layered architecture (routers, services, agents, persistence); mypy clean, with strict typing on the core and retrieval modules. \\ \hline
Portability & CPU-only FastEmbed embedding runtimes; zero mandatory CUDA/GPU dependencies; runs across Linux, macOS, and Windows. \\ \hline
Reliability & LLM calls retry with exponential backoff (3 attempts); failed ingestions are marked failed and can be retried by an admin; without an API key the system runs on the offline provider. \\ \hline
Robustness & Malicious ZIP archive extraction rejection (path traversal, symlinks, bombs); strict Pydantic v2 input boundary validation. \\ \hline
Testability & 230 backend pytest tests, 24 Vitest frontend tests, and 6 seeded defect PR benchmark patches. \\ \hline
Usability & Curated high-contrast UI; global command palette (Cmd+K); interactive ELK dependency graph; deep links to exact line ranges. \\ \hline
\end{tabularx}
\end{table}

% ---------------------------------------------------------
% APPENDIX A: GLOSSARY
% ---------------------------------------------------------
\newpage
\chapter*{Appendix A: Glossary}
\addcontentsline{toc}{chapter}{Appendix A: Glossary}
\setcounter{table}{0}\setcounter{figure}{0}
\renewcommand{\thetable}{A.\arabic{table}}\renewcommand{\thefigure}{A.\arabic{figure}}

\begin{table}[H]
\centering
\caption{Glossary of terms and abbreviations}
\begin{tabularx}{\textwidth}{|L{2.8cm}|X|}
\hline
\rowcolor{lightgray}
\textbf{Term} & \textbf{Definition and Context} \\ \hline
AST / CST & Abstract Syntax Tree / Concrete Syntax Tree: Structural syntax tree representation of code parsed via Tree-sitter. \\ \hline
BM25s & Optimized sparse lexical search algorithm implementing Okapi BM25 with code tokenization and path boosting. \\ \hline
Blast Radius & The set of downstream caller functions and modules transitively impacted by modified pull request code lines. \\ \hline
ChromaDB & Open-source AI-native embedding database providing persistent HNSW vector indexing. \\ \hline
Cross-Encoder & Deep neural ranking model that jointly scores sequence pairs (query and code chunk) for high-precision reranking. \\ \hline
ECE & Expected Calibration Error: Statistical metric measuring the difference between model confidence and empirical accuracy. \\ \hline
FastEmbed & Lightweight ONNX CPU embedding runtime generating 384-d vectors without PyTorch or CUDA dependencies. \\ \hline
HyDE & Hypothetical Document Embeddings: Query expansion technique synthesizing hypothetical code answers to improve recall. \\ \hline
LangGraph & Stateful cyclic agent orchestration framework from LangChain modeling multi-actor retrieval state machines. \\ \hline
MRR & Mean Reciprocal Rank: Information retrieval metric evaluating the reciprocal rank of the first relevant document. \\ \hline
nDCG@K & Normalized Discounted Cumulative Gain: Graded relevance retrieval metric measuring ranking quality. \\ \hline
PAT & Personal Access Token: Authenticated GitHub security credential used to query private repositories. \\ \hline
RRF & Reciprocal Rank Fusion: Algorithmic rank aggregation merging disparate scoring spaces ($k=60$). \\ \hline
SSE & Server-Sent Events: Monodirectional HTTP streaming protocol emitting real-time answer tokens and progress events. \\ \hline
Unidiff & Unified diff specification and Python parser for reading git patch hunks and line ranges. \\ \hline
\end{tabularx}
\end{table}

% ---------------------------------------------------------
% APPENDIX B: ANALYSIS MODEL
% ---------------------------------------------------------
\newpage
\chapter*{Appendix B: Analysis Model}
\addcontentsline{toc}{chapter}{Appendix B: Analysis Model}
\setcounter{table}{0}\setcounter{figure}{0}
\renewcommand{\thetable}{B.\arabic{table}}\renewcommand{\thefigure}{B.\arabic{figure}}

\noindent This appendix presents the formal structural and behavioral analysis models of RepoGPT: the context diagram (level-0 DFD), level-1 data flow diagram, entity-relationship diagram, sequence diagram for grounded Q\&A, and the state diagram of a pull-request review finding.

\vspace{0.4cm}
\subsubsection*{Figure B.1: Context Diagram (Level-0 DFD)}
\begin{figure}[H]
\centering
\begin{tikzpicture}[scale=0.88, every node/.style={transform shape}]
  \tikzstyle{entity} = [rectangle, draw=upesnavy, fill=blue!4, text width=2.8cm, text centered, minimum height=1.0cm, font=\scriptsize\bfseries, line width=0.8pt]
  \tikzstyle{proc} = [circle, draw=headerblue, fill=blue!8, text width=3.0cm, text centered, minimum height=3.0cm, font=\small\bfseries, line width=1.0pt]
  \tikzstyle{flow} = [draw=upesnavy, -{Latex[length=2mm]}, line width=0.7pt]

  % Central Process
  \node[proc] (p0) at (0,0) {0\\RepoGPT\\(Whole System)};

  % External Entities
  \node[entity] (dev) at (-6, 2) {Developer / Reviewer};
  \node[entity] (admin) at (-6, -2) {System Administrator};
  \node[entity] (gh) at (6, 2) {GitHub REST API};
  \node[entity] (llm) at (6, -2) {LLM Providers};

  % Flows from Dev
  \draw[flow] (dev.10) -- node[above, font=\tiny] {Repo URL / ZIP, queries, PR diffs} (p0.150);
  \draw[flow] (p0.170) -- node[below, font=\tiny] {Grounded answers, graphs, reviews} (dev.350);

  % Flows from Admin
  \draw[flow] (admin.10) -- node[above, font=\tiny] {User roles, quotas, configurations} (p0.210);
  \draw[flow] (p0.230) -- node[below, font=\tiny] {System telemetry, audit logs} (admin.350);

  % Flows to GitHub
  \draw[flow] (p0.30) -- node[above, font=\tiny] {Fetch tarball, post PR review} (gh.190);
  \draw[flow] (gh.170) -- node[below, font=\tiny] {Raw code archives, diff hunks} (p0.10);

  % Flows to LLM
  \draw[flow] (p0.330) -- node[above, font=\tiny] {Prompt with verified context} (llm.170);
  \draw[flow] (llm.190) -- node[below, font=\tiny] {Synthesized response tokens} (p0.350);
\end{tikzpicture}
\caption{Context diagram (level-0 DFD) of the RepoGPT platform}
\label{fig:dfd_level0}
\end{figure}

\newpage
\subsubsection*{Figure B.2: Level-1 Data Flow Diagram}
\begin{figure}[H]
\centering
\begin{tikzpicture}[scale=0.82, every node/.style={transform shape}]
  \tikzstyle{proc} = [circle, draw=upesnavy, fill=blue!5, text width=1.8cm, text centered, minimum height=1.8cm, font=\tiny\bfseries, line width=0.8pt]
  \tikzstyle{store} = [rectangle, draw=gray!80, fill=white, text width=2.4cm, text centered, minimum height=0.7cm, font=\tiny\bfseries, line width=0.6pt]
  \tikzstyle{entity} = [rectangle, draw=upesnavy, fill=blue!4, text width=2.0cm, text centered, minimum height=0.8cm, font=\tiny\bfseries, line width=0.8pt]
  \tikzstyle{flow} = [draw=upesnavy, -{Latex[length=1.8mm]}, line width=0.6pt]

  % External
  \node[entity] (user) at (-1, 5) {Developer};
  \node[entity] (gh) at (-1, 10) {GitHub API};

  % Processes
  \node[proc] (p1) at (3, 10) {1.0\\Fetch \&\\Filter};
  \node[proc] (p2) at (7, 10) {2.0\\Parse \&\\Redact AST};
  \node[proc] (p3) at (11, 10) {3.0\\Index \&\\Embed};

  \node[proc] (p4) at (3, 5) {4.0\\Route \&\\Retrieve};
  \node[proc] (p5) at (7, 5) {5.0\\Synthesize\\\& Ground};
  \node[proc] (p6) at (11, 5) {6.0\\Blast-Radius\\PR Review};

  % Stores
  \node[store] (d1) at (7, 7.5) {D1: MongoDB 8\\(Metadata / Symbols)};
  \node[store] (d2) at (11, 7.5) {D2: ChromaDB\\(384-d Vectors)};
  \node[store] (d3) at (3, 7.5) {D3: BM25s Index\\(Lexical Postings)};

  % Flows
  \draw[flow] (gh) -- node[above, font=\tiny] {Tarball} (p1);
  \draw[flow] (p1) -- node[above, font=\tiny] {Clean files} (p2);
  \draw[flow] (p2) -- node[above, font=\tiny] {AST symbols} (p3);
  \draw[flow] (p3) -- (d1);
  \draw[flow] (p3) -- (d2);
  \draw[flow] (p3) -- (d3);

  \draw[flow] (user) -- node[above, font=\tiny] {Query} (p4);
  \draw[flow] (d2) -- (p4);
  \draw[flow] (d3) -- (p4);
  \draw[flow] (p4) -- node[above, font=\tiny] {Top 8 chunks} (p5);
  \draw[flow] (p5) -- node[above, font=\tiny] {Stream + $[S\#]$} (user);

  \draw[flow] (user) |- node[near start, above, font=\tiny] {Diff} (p6);
  \draw[flow] (d1) -- (p6);
  \draw[flow] (p6) -- node[right, font=\tiny] {Findings} (user);
\end{tikzpicture}
\caption{Level-1 data flow diagram of the RepoGPT core processing engines}
\label{fig:dfd_level1}
\end{figure}

\newpage
\subsubsection*{Figure B.3: Simplified Entity-Relationship Diagram}
\begin{figure}[H]
\centering
\begin{tikzpicture}[scale=0.82, every node/.style={transform shape}]
  \tikzstyle{entity} = [rectangle, draw=upesnavy, fill=blue!4, text width=3.4cm, inner sep=4pt, font=\tiny, line width=0.7pt]

  \node[entity] (user) at (0, 8) {
    \textbf{users}\\
    \texttt{\_id: ObjectId (PK)}\\
    \texttt{email: str (unique)}\\
    \texttt{password\_hash: str}\\
    \texttt{role: "admin" | "user"}\\
    \texttt{github\_pat\_enc: str}
  };

  \node[entity] (repo) at (5.5, 8) {
    \textbf{repositories}\\
    \texttt{\_id: ObjectId (PK)}\\
    \texttt{name: str, owner: str}\\
    \texttt{source: "github" | "zip"}\\
    \texttt{status: "ready" | "indexing"}\\
    \texttt{stats: \{loc, files, symbols\}}
  };

  \node[entity] (snap) at (11, 8) {
    \textbf{files}\\
    \texttt{\_id: ObjectId (PK)}\\
    \texttt{repo\_id: ObjectId (FK)}\\
    \texttt{path: str, language: str}\\
    \texttt{loc: int, card: str}\\
    \texttt{metrics: \{pagerank, fan\_in\}}
  };

  \node[entity] (sym) at (0, 3.5) {
    \textbf{symbols}\\
    \texttt{\_id: ObjectId (PK)}\\
    \texttt{repo\_id: ObjectId (FK)}\\
    \texttt{name: str, kind: str}\\
    \texttt{path: str, line\_range: [s, e]}\\
    \texttt{signature: str}
  };

  \node[entity] (chk) at (5.5, 3.5) {
    \textbf{chunks}\\
    \texttt{\_id: ObjectId (PK)}\\
    \texttt{repo\_id: ObjectId (FK)}\\
    \texttt{path: str, symbol\_name: str}\\
    \texttt{text (redacted), token\_count}\\
    \texttt{embed\_text: str}
  };

  \node[entity] (graph) at (11, 3.5) {
    \textbf{graph\_edges}\\
    \texttt{\_id: ObjectId (PK)}\\
    \texttt{repo\_id: ObjectId (FK)}\\
    \texttt{source: str, target: str}\\
    \texttt{kind: "imports" | "calls"}\\
    \texttt{(metrics on files)}
  };

  \node[entity] (conv) at (0, -0.8) {
    \textbf{conversations}\\
    \texttt{\_id: ObjectId (PK)}\\
    \texttt{repo\_id: ObjectId (FK)}\\
    \texttt{user\_id: ObjectId (FK)}\\
    \texttt{(messages: own collection)}
  };

  \node[entity] (rev) at (5.5, -0.8) {
    \textbf{reviews}\\
    \texttt{\_id: ObjectId (PK)}\\
    \texttt{repo\_id: ObjectId (FK)}\\
    \texttt{pr\_number: int, sha: str}\\
    \texttt{findings: list[ReviewFinding]}\\
    \texttt{status: "completed"}
  };

  \node[entity] (audit) at (11, -0.8) {
    \textbf{audit\_logs}\\
    \texttt{\_id: ObjectId (PK)}\\
    \texttt{actor\_id: ObjectId (FK)}\\
    \texttt{action: str, target\_type: str}\\
    \texttt{ip: str, timestamp: datetime}
  };

  % Relationships
  \draw[line width=0.6pt] (user) -- node[above, font=\tiny] {1 \quad N} (conv);
  \draw[line width=0.6pt] (repo) -- node[above, font=\tiny] {1 \quad N} (snap);
  \draw[line width=0.6pt] (repo) -- node[left, font=\tiny] {1 \quad N} (chk);
  \draw[line width=0.6pt] (repo) -- node[above, font=\tiny] {1 \quad N} (sym);
  \draw[line width=0.6pt] (repo) -- node[above, font=\tiny] {1 \quad N} (graph);
  \draw[line width=0.6pt] (repo) -- node[left, font=\tiny] {1 \quad N} (rev);
\end{tikzpicture}
\caption{Simplified entity-relationship diagram (core MongoDB collections)}
\label{fig:er_diagram}
\end{figure}

\newpage
\subsubsection*{Figure B.4: Sequence Diagram: Answering a Question in Ask RepoGPT}
\begin{figure}[H]
\centering
\begin{tikzpicture}[scale=0.82, every node/.style={transform shape}]
  \tikzstyle{actor} = [rectangle, draw=upesnavy, fill=blue!4, text width=2.0cm, text centered, minimum height=0.7cm, font=\tiny\bfseries]
  \tikzstyle{msg} = [draw=upesnavy, -{Latex[length=1.8mm]}, line width=0.6pt]
  \tikzstyle{ret} = [draw=upesnavy, dashed, -{Latex[length=1.8mm]}, line width=0.6pt]

  % Lifelines
  \node[actor] (u) at (0, 10) {Developer};
  \node[actor] (ui) at (2.5, 10) {React SPA};
  \node[actor] (api) at (5.0, 10) {FastAPI Core};
  \node[actor] (rtr) at (7.5, 10) {Intent Router};
  \node[actor] (ret) at (10.0, 10) {Hybrid RRF};
  \node[actor] (llm) at (12.5, 10) {LangGraph / LLM};

  \foreach \x in {u, ui, api, rtr, ret, llm} {
    \draw[gray!40, dashed, line width=0.5pt] (\x.south) -- ++(0, -9.5);
  }

  % Messages
  \draw[msg] (0, 9.2) -- node[above, font=\tiny] {Ask question $q$} (2.5, 9.2);
  \draw[msg] (2.5, 8.6) -- node[above, font=\tiny] {POST /conversations/\{id\}/messages} (5.0, 8.6);
  \draw[msg] (5.0, 8.0) -- node[above, font=\tiny] {Classify intent} (7.5, 8.0);
  \draw[ret] (7.5, 7.4) -- node[below, font=\tiny] {Route: Hybrid} (5.0, 7.4);
  \draw[msg] (5.0, 6.8) -- node[above, font=\tiny] {Parallel Fetch (BM25 + Vector)} (10.0, 6.8);
  \draw[ret] (10.0, 6.0) -- node[below, font=\tiny] {Top 8 context chunks} (5.0, 6.0);
  \draw[msg] (5.0, 5.4) -- node[above, font=\tiny] {Evaluate sufficiency ($\ge 0.30$)} (12.5, 5.4);
  \draw[msg] (12.5, 4.6) -- node[above, font=\tiny] {Generate answer} (5.0, 4.6);
  \draw[msg] (12.5, 3.8) -- node[above, font=\tiny] {Verify $[S\#]$ \& calculate confidence} (5.0, 3.8);
  \draw[msg] (5.0, 3.0) -- node[above, font=\tiny] {SSE: answer, citations \& confidence} (2.5, 3.0);
  \draw[msg] (2.5, 2.2) -- node[above, font=\tiny] {Render answer with line chips} (0, 2.2);
\end{tikzpicture}
\caption{Sequence diagram: answering a query in Ask RepoGPT with SSE token streaming}
\label{fig:sequence_diagram}
\end{figure}

\newpage
\subsubsection*{Figure B.5: State Diagram of a Pull-Request Review Finding}
\begin{figure}[H]
\centering
\begin{tikzpicture}[scale=0.85, every node/.style={transform shape}]
  \tikzstyle{state} = [rectangle, draw=upesnavy, fill=blue!4, rounded corners=3pt, text width=2.8cm, text centered, minimum height=0.9cm, font=\scriptsize\bfseries, line width=0.8pt]
  \tikzstyle{trans} = [draw=upesnavy, -{Latex[length=2mm]}, line width=0.8pt]

  \node[circle, fill=black, minimum size=0.4cm] (start) at (0, 6) {};
  \node[state, right=1.2cm of start] (det) {Detected\\(AST Diff + Linters)};
  \node[state, right=1.5cm of det] (pen) {Pending Triage\\(Severity Assigned)};

  \node[state, below=1.8cm of pen] (acc) {Accepted\\(Marked for PR)};
  \node[state, left=1.5cm of acc] (mod) {Edited\\(Finding Modified)};
  \node[state, right=1.5cm of acc] (rej) {Rejected\\(False Positive)};

  \node[state, below=1.8cm of acc] (pub) {Published\\(GitHub PR Comment)};
  \node[circle, draw=black, double, minimum size=0.5cm, right=1.5cm of pub] (end) {};

  \path[trans] (start) -- (det);
  \path[trans] (det) -- node[above, font=\tiny] {Line anchored} (pen);

  \path[trans] (pen) -- node[left, font=\tiny] {Accept} (acc);
  \path[trans] (pen) -- node[above, font=\tiny] {Edit} (mod);
  \path[trans] (pen) -- node[above, font=\tiny] {Reject} (rej);

  \path[trans] (mod) -- (acc);
  \path[trans] (acc) -- node[left, font=\tiny] {Publish to GH} (pub);
  \path[trans] (rej) |- (end);
  \path[trans] (pub) -- (end);
\end{tikzpicture}
\caption{State diagram of a pull-request review finding through human triage}
\label{fig:state_diagram}
\end{figure}

% ---------------------------------------------------------
% APPENDIX C: ISSUES LIST
% ---------------------------------------------------------
\newpage
\chapter*{Appendix C: Issues List}
\addcontentsline{toc}{chapter}{Appendix C: Issues List}
\setcounter{table}{0}\setcounter{figure}{0}
\renewcommand{\thetable}{C.\arabic{table}}\renewcommand{\thefigure}{C.\arabic{figure}}

\noindent This table maintains the active engineering issues, limitations, and deferred backlog items tracked through development.

\begin{table}[H]
\centering
\caption{Open issues and planned actions}
\begin{tabularx}{\textwidth}{|C{1.0cm}|X|C{1.8cm}|X|}
\hline
\rowcolor{lightgray}
\textbf{ID} & \textbf{Issue Description} & \textbf{Status} & \textbf{Planned Engineering Action} \\ \hline
I-01 & Rust and C++ source files use fallback line chunking instead of full AST trees. & Open & Implement dedicated Tree-sitter extractors for Rust and C++ in M13 release. \\ \hline
I-02 & Cross-repository microservice architectures cannot currently link shared imports. & Deferred & Introduce cross-workspace repository linking in multi-tenant data layer. \\ \hline
I-03 & Large repositories ($>50,000$ LOC) experience linear CPU embedding delays on single-core setups. & Open & Implement chunk embedding batch parallelization across Celery worker pools. \\ \hline
I-04 & GitHub webhook receiver relies on direct public network visibility or ngrok tunnel. & Closed & Documented production Caddy reverse proxy port forwarding and webhook TLS verification. \\ \hline
I-05 & Local Ollama container model downloads take significant disk bandwidth during initial run. & Resolved & Added \texttt{download\_models.py} caching script and lite \texttt{bge-small} profile. \\ \hline
I-06 & Automated PR comments post at review level; line-anchored comments require valid git commit tree. & Closed & Added fallback review-level summary comment when file diff line drift occurs. \\ \hline
I-07 & ELK graph layout (main thread) slows on repositories exceeding 1,000 graph nodes. & Open & Integrate WebGL hardware-accelerated rendering and depth-cutoff filters in Graph UI. \\ \hline
I-08 & Enterprise SAML / Okta SSO authentication not natively exposed in community profile. & Deferred & Scheduled for enterprise identity provider release milestone. \\ \hline
I-09 & Ingestion timeout occurs on giant binary blobs accidentally committed to user git repos. & Closed & Enforced a 1 MB per-file ceiling and binary NUL-byte detection filter. \\ \hline
I-10 & FastEmbed ONNX tokenizer does not separate minified JavaScript variables effectively. & Closed & Implemented heuristic minification detector that skips minified vendor bundles. \\ \hline
\end{tabularx}
\end{table}

\end{document}
"""
