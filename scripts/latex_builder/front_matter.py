# -*- coding: utf-8 -*-
"""Front matter for RepoGPT Major Project Report."""

def get_front_matter():
    return r"""% ---------------------------------------------------------
% COVER PAGE
% ---------------------------------------------------------
\begin{titlepage}
\begin{center}
\vspace*{0.5cm}
{\Huge \textbf{Project Report}}\\[0.6cm]
{\Large \textbf{on}}\\[0.6cm]
{\Huge \textbf{RepoGPT}}\\[0.4cm]
{\Large An Agentic AI System for Codebase Understanding,\\Developer Onboarding, and Context-Aware Code Review}\\[1.2cm]

{\normalsize Submitted in partial fulfilment of the requirements for the award of the degree of}\\[0.3cm]
{\Large \textbf{Bachelor of Technology}}\\[0.2cm]
{\normalsize \textbf{in}}\\[0.2cm]
{\Large \textbf{Computer Science and Engineering}}\\[0.2cm]
{\normalsize \textbf{with specialization in Data Science}}\\[1.0cm]

{\large \textbf{Submitted by}}\\[0.4cm]
\begin{tabular}{|C{3.2cm}|C{2.6cm}|C{3.6cm}|C{1.8cm}|}
\hline
\textbf{Specialization} & \textbf{SAP ID} & \textbf{Name} & \textbf{Batch} \\ \hline
Data Science & 500120229 & Harsh Sinha & 02 \\ \hline
Data Science & 500122770 & Anshuman Patel & 01 \\ \hline
\end{tabular}\\[1.0cm]

{\normalsize Under the guidance of}\\[0.2cm]
{\Large \textbf{Dr. Archana Kumari}}\\[0.1cm]
{\normalsize Project Mentor}\\[1.0cm]

% UPES Seal / Emblem Representation
\begin{tikzpicture}
  \node[draw=upesnavy, fill=upesnavy!5, rounded corners=4pt, line width=1pt, inner sep=6pt] {
    \begin{tabular}{c}
      \Large \textbf{\color{upesnavy} UPES} \\
      \scriptsize \textit{UNIVERSITY OF THE FUTURE}
    \end{tabular}
  };
\end{tikzpicture}\\[0.8cm]

{\large School of Computer Science}\\[0.2cm]
{\Large \textbf{UNIVERSITY OF PETROLEUM \& ENERGY STUDIES,}}\\[0.2cm]
{\large DEHRADUN -- 248007, Uttarakhand}\\[0.8cm]

{\large \textbf{October 2026 \quad \textbar \quad Version 2.0}}
\end{center}
\end{titlepage}

% ---------------------------------------------------------
% CANDIDATES' DECLARATION (Page ii)
% ---------------------------------------------------------
\newpage
\pagenumbering{roman}
\setcounter{page}{2}

\noindent{\Large \textbf{CANDIDATES' DECLARATION}}\\[-2pt]
\noindent\rule{\textwidth}{1pt}\\[12pt]

\noindent We hereby declare that the project work presented in this report, entitled ``\textbf{RepoGPT: An Agentic AI System for Codebase Understanding, Developer Onboarding, and Context-Aware Code Review}'', submitted in partial fulfilment of the requirements for the award of the degree of \textbf{Bachelor of Technology in Computer Science and Engineering with specialization in Data Science}, at the School of Computer Science, University of Petroleum and Energy Studies, Dehradun, is an authentic record of our own work, carried out from August 2026 to October 2026 under the guidance of \textbf{Dr. Archana Kumari}.

\vspace{0.4cm}
\noindent The work in this report has not been submitted by us for the award of any other degree or diploma. Wherever we have used the ideas, words or data of other people, we have named the source in the references.

\vspace{2.5cm}
\noindent\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}cc}
\rule{6cm}{0.4pt} & \rule{6cm}{0.4pt} \\
\textbf{Harsh Sinha} & \textbf{Anshuman Patel} \\
SAP ID: 500120229 & SAP ID: 500122770 \\
\end{tabular*}

\vspace{2.0cm}
\noindent\textbf{Date:} 12 October 2026 (Monday)\\
\textbf{Place:} Dehradun

% ---------------------------------------------------------
% CERTIFICATE (Page iii)
% ---------------------------------------------------------
\newpage
\noindent{\Large \textbf{CERTIFICATE}}\\[-2pt]
\noindent\rule{\textwidth}{1pt}\\[12pt]

\noindent This is to certify that the project report entitled ``\textbf{RepoGPT: An Agentic AI System for Codebase Understanding, Developer Onboarding, and Context-Aware Code Review}'', submitted by \textbf{Harsh Sinha} (SAP ID 500120229) and \textbf{Anshuman Patel} (SAP ID 500122770) in partial fulfilment of the requirements for the award of the degree of \textbf{Bachelor of Technology in Computer Science and Engineering with specialization in Data Science}, is a record of the work carried out by them under my supervision.

\vspace{0.4cm}
\noindent To the best of my knowledge, the work in this report has not been submitted elsewhere for the award of any other degree or diploma.

\vspace{3.5cm}
\noindent\rule{7cm}{0.4pt}\\
\textbf{Dr. Archana Kumari}\\
Project Mentor\\
School of Computer Science, UPES, Dehradun\\[1.0cm]
\textbf{Date:} \rule{4cm}{0.4pt}

% ---------------------------------------------------------
% ACKNOWLEDGEMENT (Page iv)
% ---------------------------------------------------------
\newpage
\noindent{\Large \textbf{ACKNOWLEDGEMENT}}\\[-2pt]
\noindent\rule{\textwidth}{1pt}\\[12pt]

\noindent We are deeply grateful to our project mentor, \textbf{Dr. Archana Kumari}, for guiding us from the first proposal to this final report. Every review pushed us to ask a harder question: not only ``does the model produce an answer?'', but also ``can an engineer verify every line referenced, and would they trust this code review in production?''. That one foundational requirement shaped our entire architecture.

\vspace{0.4cm}
\noindent We thank the School of Computer Science, University of Petroleum and Energy Studies, Dehradun, for giving us the chance to work on an end-to-end, real-world systems and machine learning problem, and for the laboratories, computing environments, and guidance throughout our final year.

\vspace{0.4cm}
\noindent We are grateful to the open-source software community. RepoGPT stands on Python, FastAPI, LangGraph, Tree-sitter, ChromaDB, FastEmbed, bm25s, React 19, TypeScript, Tailwind CSS, Vite, NetworkX, and numerous other open tools. We also thank the authors of the foundational research papers and specifications we have cited; their work on dense embeddings, rank fusion, and code representation saved us from many false starts.

\vspace{0.4cm}
\noindent Finally, we thank our families and friends for their patience, encouragement, and support during the long evenings and weekends devoted to this engineering capstone.

\vspace{1.5cm}
\begin{flushright}
\textbf{Harsh Sinha \quad \textbar \quad Anshuman Patel}
\end{flushright}

% ---------------------------------------------------------
% ABSTRACT (Page v)
% ---------------------------------------------------------
\newpage
\noindent{\Large \textbf{ABSTRACT}}\\[-2pt]
\noindent\rule{\textwidth}{1pt}\\[12pt]

\noindent In contemporary software engineering organizations and open-source communities, developers spend around 58\% of their time on program comprehension rather than writing new business logic. General-purpose Large Language Models (LLMs) suffer from severe hallucinations when queried on private codebases, producing non-existent function signatures without line-level citations. Furthermore, conventional CI/CD linters detect only local syntax issues and cannot reason about cross-file behavioral regressions or semantic security vulnerabilities in pull requests. RepoGPT is an agentic, production-grade AI platform engineered to resolve this friction.

\vspace{0.3cm}
\noindent RepoGPT operates via a deterministic, multi-stage architecture. Ingestion processes GitHub repositories or ZIP archives without executing user code, parsing Concrete Syntax Trees (CST) using Tree-sitter across five languages (Python, TypeScript, JavaScript, Java, and Go). High-entropy secrets and authentication tokens are scrubbed prior to multi-tier indexing (384-d FastEmbed vector embeddings, BM25s sparse lexical indices, and NetworkX call graphs). Question answering is orchestrated by a stateful LangGraph state machine combining Reciprocal Rank Fusion (RRF with $k=60$), cross-encoder reranking, and dynamic context sufficiency scoring with HyDE query expansion. Crucially, all answers strictly enforce verified inline $[S\#]$ citations linked to exact line spans and emit a four-factor calibrated confidence metric. In Phase 2, RepoGPT analyzes git pull requests, extracting touched hunks, traversing the caller blast radius, and delivering context-aware security and architectural defect findings for human-in-the-loop triage before posting comments to GitHub.

\vspace{0.3cm}
\noindent An evaluation harness computes Hit@k, MRR, nDCG@k, citation precision and recall, and Expected Calibration Error across five retrieval strategies on a 30-question TaskFlow benchmark; the measured comparison is pending a full run (Chapter 6). On six seeded pull-request defects, the rule-based offline reviewer finds all six within three lines, which validates the review pipeline but not general review quality. All 230 backend tests and 24 frontend tests pass, with about 72\% backend statement-and-branch coverage. Part II of this document contains the complete IEEE-compliant Software Requirements Specification (SRS).

\vspace{0.5cm}
\noindent\textbf{Keywords:} codebase intelligence, agentic RAG, concrete syntax trees, reciprocal rank fusion, autonomous code review, confidence calibration, developer onboarding.

% ---------------------------------------------------------
% VERSION HISTORY (Page vi)
% ---------------------------------------------------------
\newpage
\noindent{\Large \textbf{VERSION HISTORY}}\\[-2pt]
\noindent\rule{\textwidth}{1pt}\\[12pt]

\noindent This report went through three formal versions. Each version was reviewed and validated against our implementation milestones with our mentor, Dr. Archana Kumari. Version 2.0 represents the final, verified document.

\vspace{0.4cm}
\begin{table}[H]
\centering
\begin{tabularx}{\textwidth}{|C{1.5cm}|C{2.4cm}|X|X|C{2.0cm}|}
\hline
\rowcolor{lightgray}
\textbf{Version} & \textbf{Date} & \textbf{What changed} & \textbf{Reason for change} & \textbf{Mentor sign} \\ \hline
1.0 & Wed, 7 Oct 2026 & First complete draft of Chapters 1 to 3: problem definition, literature review, and requirement analysis with feasibility. & Initial draft shared to agree on academic scope and architectural boundaries. & \\ \hline
1.1 & Fri, 9 Oct 2026 & Added Chapters 4 to 6: system design, implementation with architecture diagrams, and benchmark test results. & Incorporated Phase 1 AST parsing, RRF retrieval evaluation, and Docker topology. & \\ \hline
2.0 & Mon, 12 Oct 2026 & Final version. Added Chapter 7, abstract, references, and complete SRS as Part II. Added Phase 2 PR review evaluation and live system latency metrics. & Final submission for major project capstone evaluation. & \\ \hline
\end{tabularx}
\end{table}

\vspace{0.5cm}
\noindent\textbf{How to read this report}
\begin{itemize}[leftmargin=1.5em]
  \item \textbf{Part I (Chapters 1 to 7)} is the project report. It documents the engineering journey: the industry problem, foundational literature, system architecture, implementation details, testing results, and conclusions.
  \item \textbf{Part II} is the formal Software Requirements Specification (SRS). It details the complete functional requirements (FR-01 to FR-12), non-functional constraints, mathematical formulations, and UML/DFD analysis models.
  \item Code artifacts and line spans are cited in $[S\#]$ format, directly matching the verifiable citation engine implemented in RepoGPT.
  \item Numbers in square brackets, for example [6], refer to the scholarly references listed at the end of Part I. Abbreviations such as AST, RRF, or nDCG are defined in SRS Appendix A.
\end{itemize}

% ---------------------------------------------------------
% TABLE OF CONTENTS (Pages vii - ix)
% ---------------------------------------------------------
\newpage
\tableofcontents

\newpage
\listoffigures

\newpage
\listoftables
"""
