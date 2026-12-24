# RepoGPT — Evaluation Framework & Benchmark Methodology

This document details the evaluation framework, mathematical metric formulations, benchmark datasets, and reproduction instructions for **RepoGPT** per §14 of the system specification.

---

## 1. Evaluation Philosophy

Repository-level RAG presents unique challenges that standard QA benchmarks do not address:
1. **Multi-File Context**: Answers often span callers, interfaces, implementations, and configuration files.
2. **Grounding & Line Anchoring**: Unverified claims can cause critical software errors; every assertion must cite exact, existing file paths and line numbers.
3. **Calibration**: An agentic system must know when it does not have sufficient context (yielding low confidence or requesting re-query) rather than hallucinating with high certainty.

RepoGPT evaluates both **retrieval fidelity**, **answer correctness**, **citation validity**, **confidence calibration**, and **code review precision/recall**.

---

## 2. Mathematical Metric Formulations (§14.2)

### 2.1 Retrieval Metrics

#### Hit@k
Fraction of evaluation queries where at least one ground-truth file is among the first $k$ different files found (several pieces of one file count once):
$$\text{Hit}@k = \frac{1}{|Q|} \sum_{q \in Q} \mathbb{I}\left( \text{rank}(q) \le k \right)$$

#### Mean Reciprocal Rank (MRR)
Evaluates how early the first relevant ground-truth evidence item appears:
$$\text{MRR} = \frac{1}{|Q|} \sum_{q \in Q} \frac{1}{\text{rank}_1(q)}$$
*(If no relevant item is found, the reciprocal rank is 0).*

#### Normalized Discounted Cumulative Gain (nDCG@k)
Measures ranking quality with **graded relevance** ($\text{rel}=2$ for exact symbol matches, $\text{rel}=1$ for parent file matches, $\text{rel}=0$ for unrelated chunks):
$$\text{DCG}@k = \sum_{i=1}^k \frac{2^{\text{rel}_i} - 1}{\log_2(i + 1)}$$
$$\text{nDCG}@k = \frac{\text{DCG}@k}{\text{IDCG}@k}$$
where $\text{IDCG}@k$ is the best possible DCG: the relevant items that were found plus every expected file that was not, best first. A search that finds one of three expected files therefore cannot score 1.0.

#### Precision@k & Recall@k
$$\text{Precision}@k = \frac{|\text{Retrieved}_k \cap \text{Relevant}|}{k}, \quad \text{Recall}@k = \frac{|\text{Retrieved}_k \cap \text{Relevant}|}{|\text{Relevant}|}$$

---

### 2.2 Citation & Answer Quality Metrics

#### Citation Validity
$$\text{Citation Validity} = \frac{\text{Count of citations matching real files and valid line bounds}}{\text{Total emitted citations}}$$

#### Must-Mention Coverage
$$\text{Must-Mention Coverage} = \frac{\sum_{t \in T_{\text{required}}} \mathbb{I}(t \in \text{Answer})}{|T_{\text{required}}|}$$

#### Expected Calibration Error (ECE)
Partitions confidence scores into $B=10$ equal-width bins $[0.0, 0.1), [0.1, 0.2), \dots, [0.9, 1.0]$:
$$\text{ECE} = \sum_{b=1}^B \frac{|B_b|}{N} |\text{acc}(B_b) - \text{conf}(B_b)|$$
where $\text{conf}(B_b)$ is the average model confidence in bin $b$ and $\text{acc}(B_b)$ is the empirical accuracy of answers in bin $b$.

#### Brier Score
Measures mean squared error of probabilistic confidence estimates:
$$\text{Brier Score} = \frac{1}{N} \sum_{i=1}^N (c_i - y_i)^2, \quad y_i \in \{0, 1\}$$

---

### 2.3 PR Review Metrics (§10.6)
Evaluated across 20 changes to TaskFlow (`eval/patches/*.patch`): 16 with one seeded bug each, and 4 without a bug. A finding counts as right when it overlaps the lines of the bug (±3 lines); the JSON lists every finding so that a person can check that it also describes the bug.
- **Detection Recall**: $\frac{\text{Seeded bugs detected}}{\text{Total seeded bugs (16)}}$
- **Strict Recall**: Fraction of seeded bugs detected with an expected category and within $\pm 3$ lines.
- **Precision**: $\frac{\text{True positive findings}}{\text{Total generated findings}}$
- **Clean patches flagged**: how many of the 4 patches without a bug got a finding anyway (false alarms).
- **Localization Error**: Average absolute line difference between detected finding start line and expected start line: $\frac{1}{M}\sum |\text{start}_{\text{actual}} - \text{start}_{\text{expected}}|$.

---

## 3. Benchmark Datasets

| Benchmark | Target Codebase | Questions / Patches | Categories Covered |
|---|---|---|---|
| **`sample_repo.yaml`** | TaskFlow (Full-Stack FastAPI + React) | 44 questions | locate (24), explain (6), flow (6), architecture (5), config (3) |
| **`psf_requests.yaml`** | psf/requests (v2.32.3) | 15 questions | locate (10), explain (1), flow (1), architecture (1), dependency (1), config (1) |
| **`eval/patches/expected.yaml`** | Changes to TaskFlow | 20 patches | 16 with one bug each (security, bugs, error handling, performance, concurrency, contract) in Python, Go, TypeScript and Java; 4 without a bug |
| **`pallets_flask.yaml`**, **`encode_httpx.yaml`**, **`gorilla_mux.yaml`** | Flask, HTTPX, gorilla/mux | 14 questions each | locate, explain, flow, architecture, dependency. Use `hybrid` only: the reranker was trained on these three repositories |
| **`eval/question_types.yaml`** | Ten other projects | 155 questions | Only the question type (section 5.7); no answers or expected files |
| **`eval/flow_questions.yaml`** | Starlette, Click, TanStack query-core, BurntSushi/toml; uvicorn, pluggy, tenacity, unified, fsnotify | 57 questions | flow (49), architecture (8), written before the changes in sections 5.8 (32 questions) and 5.9 (25) |

---

## 4. How to Reproduce Every Number

### Running Retrieval & Answer Evaluation via CLI
Benchmarks run inside the `api` container, which has the indexes, the configured models and `./eval`. Import TaskFlow first (the one-click sample on the dashboard), then take its id from the repository URL:
```bash
make eval REPO_ID=<TaskFlow id>
# same as:
docker compose exec api python -m app.services.eval.cli run \
  --benchmark eval/benchmarks/sample_repo.yaml \
  --strategies all \
  --repo-id <TaskFlow id> --out /tmp/eval-results
```
`--strategies` takes `all` or a comma-separated list (`keyword,vector,hybrid,hybrid_rerank,auto`); add `--no-generate` to measure retrieval only. Every result is stored in MongoDB.

### Generating Evaluation Reports (Markdown & CSV)
```bash
make eval-report   # exports the latest run to docs/report/results/
```
This generates comparison tables for all 5 strategies across Hit@1/3/5/10, MRR, nDCG@5, Citation Precision, Latency p50/p95, and Cost.

### Reproducing the PR Review Benchmark
```bash
pytest backend/tests/unit/test_review_engine.py -v
```
Or run the review benchmark from the command line (prints the metrics as JSON):
```bash
make eval-reviews REPO_ID=<TaskFlow's id>
```
With the ID, the benchmark runs the same steps as a real review (callers, tests, changed symbols, Ruff).

Results with a local model (24 December 2026, all 20 patches, same steps as a real review, answers in the enforced JSON form):

| Reviewer | Detection recall | Strict recall | Precision | Findings | Clean patches flagged | Time |
|---|---|---|---|---|---|---|
| `repogpt-qwen3.5` (Qwen3.5 4B, current) | 88% (14/16) | 63% (10/16) | 81% | 36 | 4 of 4 | 177 s |
| `repogpt-coder` (Qwen2.5-Coder 3B, before) | 81% (13/16) | 63% (10/16) | 81% | 16 | 3 of 4 | 81 s |

The Qwen3.5 run was repeated on the same day, after long files began to be reviewed in parts: the same recall, strict recall and precision, with 32 findings, 3 of 4 clean patches flagged and 141 s. The model's answers differ a little from run to run. No patch of this set is long enough to be split.

A bug counts as found when a finding points at its lines; nobody has checked by hand that the text describes the bug. Both models report something in nearly every patch without a bug. A second step in which the model judges its own findings was tried: it removed the false alarms, but also most of the real bugs (6 of 16 found), so it is not used.

Without a model, the rule-based offline reviewer finds the 6 bugs of the first version of the set. Its patterns were written for them, so this only shows that the pipeline works, not how good reviews are.

## 5. Latest Results

Section 5.2 has the current results. Sections 5.3 to 5.5 are the results of 4 December 2026 with the smaller model of that time (`repogpt-coder`, qwen2.5-coder 3B, 8k context) and the search and scoring of that day; they are kept for comparison. Section 5.6 is the search alone, measured on 22 December 2026.

Embeddings (`jinaai/jina-embeddings-v2-base-code`) and the fine-tuned reranker (`repogpt/rerank`, top 30) are the same in every run. No LLM judge.

### 5.1 How answers are scored

Each answer gets two scores:

- **Strict** (the original rule): the answer mentions at least 60% of the question's required terms and cites a right file, or mentions at least 80% of them.
- **Correct** (used since 4 December 2026): strict, **or**, for a "where is X" (locate) question, the answer names the expected file. A locate question is answered by pointing at the right file, and the strict rule failed answers that did exactly that but phrased the function differently.

Both columns are reported, so the change of rule is visible.

### 5.2 Current results, 24 December 2026

Model: `repogpt-qwen3.5` (Qwen3.5 4B without its image part, thinking off, 8k context, all of it on the graphics card). Hardware: a laptop with an NVIDIA RTX 3050 (4 GB) and 16 GB of memory, one question at a time, Ollama's prompt store off. Some answers contain a pause because the measurement waits when the card gets too hot or memory runs low; medians (p50) are reliable, the averages in the full report are not.

**TaskFlow, 44 questions × 5 strategies = 220 answers** (run `6b2c320ec2de99d7f7cd186f`)

| Strategy | Hit@1 | Hit@5 | MRR | nDCG@10 | Cit. precision | Cit. recall | Strict | Correct | ECE | p50 |
|---|---|---|---|---|---|---|---|---|---|---|
| keyword | 0.70 | 0.95 | 0.81 | 0.77 | 0.65 | 0.86 | 0.89 | 0.91 | 0.214 | 3.8 s |
| vector | 0.86 | 1.00 | 0.93 | 0.85 | 0.68 | 0.96 | 0.98 | **1.00** | 0.314 | 4.4 s |
| hybrid | 0.77 | 0.98 | 0.87 | 0.84 | 0.66 | 0.96 | 0.95 | 0.98 | 0.282 | **3.7 s** |
| hybrid_rerank | 0.80 | 1.00 | 0.88 | 0.83 | 0.74 | 0.97 | 0.93 | 0.98 | 0.250 | 4.6 s |
| auto | 0.80 | 1.00 | 0.88 | 0.83 | 0.69 | 0.98 | 0.93 | 0.98 | 0.234 | 4.5 s |

| Category | Answers | Hit@5 | Correct | Correct on 4 December |
|---|---|---|---|---|
| locate | 120 | 0.97 | 1.00 | 0.96 |
| config | 15 | 1.00 | 1.00 | 1.00 |
| explain | 30 | 1.00 | 0.93 | 0.70 |
| architecture | 25 | 1.00 | 0.92 | 0.72 |
| flow | 30 | 1.00 | 0.90 | 0.53 |

The change since 4 December has two causes, the model and the better search of 22 December (5.6). The comparison further down changes the model only.

**psf/requests, 15 questions × 5 strategies = 75 answers** (run `6b2c38e46d6f1e6473bf9ec6`)

| Strategy | Hit@1 | Hit@5 | MRR | nDCG@10 | Cit. precision | Strict | Correct | ECE | p50 |
|---|---|---|---|---|---|---|---|---|---|
| keyword | 0.40 | 0.73 | 0.52 | 0.54 | 0.32 | 0.73 | 0.87 | 0.273 | 6.6 s |
| vector | 0.73 | 0.87 | 0.78 | 0.71 | 0.56 | 0.80 | 0.87 | 0.217 | 6.8 s |
| hybrid | 0.53 | 0.87 | 0.67 | 0.68 | 0.54 | 0.73 | 0.87 | 0.209 | 6.7 s |
| hybrid_rerank | 0.87 | 0.93 | 0.90 | 0.79 | 0.58 | 0.80 | 0.87 | 0.226 | 7.4 s |
| auto | 0.80 | 0.93 | 0.85 | 0.77 | 0.56 | 0.80 | 0.87 | 0.205 | 8.6 s |

All locate, explain and flow answers are correct. The failures are the architecture question (1 of 5 answers correct) and the dependency question (0 of 5); the config question failed once. The best strategy scored 0.93 on 4 December, one question more than now.

**Same questions, same search, two models** (hybrid search)

| Questions | Model before: correct / strict | Current model: correct / strict | p50 before → now |
|---|---|---|---|
| TaskFlow and psf/requests (59) | 51 / 45 | 56 / 53 | not compared |
| Flask (14) | 5 / 4 | 9 / 8 | 4.0 → 7.8 s |
| HTTPX (14) | 7 / 6 | 8 / 7 | 3.1 → 6.9 s |
| gorilla/mux (14) | 5 / 5 | 10 / 10 | 4.6 → 8.5 s |
| The three new sets together (42) | 17 / 15 | 27 / 25 | 3.7 → 7.5 s |

By category on the three new sets, before → now: locate 8 → 8 of 9, explain 5 → 8 of 12, flow 1 → 7 of 15, architecture 0 → 1 of 3, dependency 3 → 3 of 3.

`granite4.2:3b` was tested as well (52 correct and 45 strict of 59) and was hardly better than the model before.

**What the numbers say:**

- **The new model is better at explaining and at following a request**, and about twice as slow or more. The times above are the search and the answer only; the chat also rewrites follow-up questions and checks the finished answer. Six questions in the running app: first words after 4 to 6 seconds, complete after 8 to 15.
- **TaskFlow is too easy now.** Its questions helped to improve RepoGPT, and nearly all answers are correct. The three new sets say more about an unknown repository: 64% correct.
- **The question type was often guessed wrong on the new sets** (18 of 42 right, on TaskFlow 39 of 44). The rules were rewritten after these runs, see 5.7. The `auto` rows above still show the earlier rules.
- **Confidence** is too low on TaskFlow (0.71 on average, 97% correct) and about right on the new sets (0.67 and 64%). A calibration fitted on TaskFlow would make it too high elsewhere, so none is used.
- **Not checked:** no person has read a sample of the answers. The scoring looks for expected words and files, so it can accept an answer with a wrong detail.

Full reports: [`report/results/report.md`](report/results/report.md) and [`report/results-psf/report.md`](report/results-psf/report.md).

### 5.3 What changed between the first run and 4 December

The first run (`6b1252374a5251903281ff99`, 30 questions, commit `2cc6b4b`) scored 0.70–0.77 correct. Before the run of 4 December:

1. **Product fixes:**
   - Citations whose text names a file are linked to that file.
   - The router sends "where …" questions to *locate*.
   - Frontend API calls are linked to the backend routes they hit, so *flow* questions can follow a request across the stack.
2. **The eval now uses the chat's own prompt and context.** Before, it used a shorter prompt with 300-character snippets, so it measured something the product does not do.
3. **Answer-key fixes.** Six questions in `sample_repo.yaml` expected names that do not exist in TaskFlow. For example, `create_task_endpoint` is really `create_task` and `apiClient` is really `apiFetch`. No answer could have matched them.
4. **14 new questions (q31–q44)** give the explain, flow and architecture categories five or six questions each instead of one. They were written **after** the fixes above, and the router fixes were tuned on questions that had failed. Read the new numbers with that in mind.

### 5.4 TaskFlow on 4 December, 44 questions × 5 strategies = 220 answers

Run `6b128b9357e8480fe8ada3be`, on the working tree after commit `54bcc64`.

| Strategy | Hit@1 | Hit@5 | MRR | nDCG@10 | Cit. precision | Cit. recall | Strict | Correct | ECE | p50 |
|---|---|---|---|---|---|---|---|---|---|---|
| keyword | 0.68 | 0.93 | 0.78 | 0.80 | 0.66 | 0.67 | 0.64 | 0.73 | 0.199 | 1.4 s |
| vector | 0.86 | 0.95 | 0.92 | 0.89 | 0.80 | 0.83 | 0.77 | 0.89 | 0.123 | 2.6 s |
| hybrid | 0.77 | 0.95 | 0.85 | 0.86 | 0.79 | 0.83 | 0.77 | **0.91** | **0.088** | 1.3 s |
| hybrid_rerank | 0.80 | 1.00 | 0.88 | 0.88 | 0.76 | 0.81 | 0.73 | 0.84 | 0.152 | 4.9 s |
| auto | 0.80 | 1.00 | 0.88 | 0.88 | 0.76 | 0.80 | 0.70 | 0.84 | 0.159 | 4.5 s |

On the **original 30 questions only**, the old and new runs compare as follows:

| Strategy | First run (strict) | This run, strict | This run, correct |
|---|---|---|---|
| keyword | 0.70 | 0.83 | 0.97 |
| vector | 0.73 | 0.80 | 0.97 |
| hybrid | 0.77 | 0.77 | 0.97 |
| hybrid_rerank | 0.73 | 0.80 | 0.97 |
| auto | 0.70 | 0.73 | 0.93 |

By category (all strategies together):

| Category | Answers | Hit@5 | Correct |
|---|---|---|---|
| locate | 120 | 0.97 | 0.96 |
| config | 15 | 1.00 | 1.00 |
| architecture | 25 | 0.96 | 0.72 |
| explain | 30 | 1.00 | 0.70 |
| flow | 30 | 0.90 | 0.53 |

**What the numbers say:**

- **Retrieval is still not the bottleneck.** Right file in top 5 is 0.93–1.00.
- **The 3B model is.** Explain and flow answers (0.70 and 0.53 correct) are where it falls short: it finds the right code but does not trace a request across three files.
- **Hybrid without the reranker is the best default.** It is the most often correct, best calibrated and fastest (1.3 s).
- **Calibration is better but still not a probability.** Raw ECE is 0.09–0.20, down from 0.22–0.31. Fitting `app.services.eval.tune calibrate` on 20 questions made the 24 held-out ones worse (ECE 0.116 → 0.131), so calibration stays off (`TUNED_PARAMS_PATH` empty).

Full report: `git show e6be1f9:docs/report/results/report.md`.

### 5.5 psf/requests on 4 December, 15 questions × 5 strategies = 75 answers

A real open-source repository that RepoGPT was not built around (run `6b128edce56aa9f0e28cd156`). Its questions were written before any of the fixes above and were not changed.

| Strategy | Hit@1 | Hit@5 | MRR | nDCG@10 | Cit. precision | Strict | Correct | ECE | p50 |
|---|---|---|---|---|---|---|---|---|---|
| keyword | 0.33 | 0.60 | 0.44 | 0.49 | 0.46 | 0.67 | 0.80 | 0.190 | 2.7 s |
| vector | 0.67 | 0.73 | 0.72 | 0.73 | 0.53 | 0.73 | 0.80 | 0.211 | 4.3 s |
| hybrid | 0.53 | 0.87 | 0.67 | 0.69 | 0.49 | 0.73 | 0.87 | 0.303 | 2.4 s |
| hybrid_rerank | **0.80** | **0.93** | **0.86** | **0.80** | **0.64** | **0.87** | **0.93** | 0.313 | 7.2 s |
| auto | 0.73 | 0.80 | 0.78 | 0.72 | 0.57 | 0.80 | 0.87 | 0.418 | 4.5 s |

On a larger, unfamiliar codebase the reranker matters: it raises Hit@5 from 0.60 (keyword) to 0.93. The weak spots are the single architecture, dependency and config questions, which ask about the package as a whole or about `pyproject.toml`, `setup.py` and `README.md` rather than about code (Hit@5 0.40, 0.20 and 0.00). With one question per category these are anecdotes, not rates. 15 questions are too few for a held-out calibration fit.

### 5.6 Search measured again on 22 December 2026

Chat, the search page and the benchmark now find their candidates with the same code (`app/services/retrieval/candidates.py`). The scoring was corrected at the same time:

- Hit@k, MRR, Precision@k and Recall@k count different files, not pieces of files.
- nDCG counts expected files that were not found.
- `psf_requests.yaml` listed 18 paths that do not exist in v2.32.3 (`requests/api.py`; the real path is `src/requests/api.py`). They were removed.

The numbers below are therefore **not comparable with 5.4 and 5.5**. "Before" is the old search, measured with the corrected scoring. Models: `jina-embeddings-v2-base-code` and the fine-tuned reranker. No answers were written, so answer quality and calibration were not measured again.

**TaskFlow, 44 questions**

| Search | Hit@1 | Hit@5 | MRR | Recall@8 |
|---|---|---|---|---|
| Chat (auto) | 0.795 → 0.795 | 1.000 → 1.000 | 0.880 → 0.880 | 0.978 → 0.983 |
| keyword | 0.682 → 0.705 | 0.932 → 0.932 | 0.794 → 0.805 | 0.905 → 0.896 |
| vector | 0.841 → 0.864 | 0.932 → 1.000 | 0.897 → 0.932 | 0.969 → 0.977 |
| hybrid | 0.750 → 0.773 | 0.955 → 0.977 | 0.848 → 0.867 | 0.960 → 0.964 |

**psf/requests, 15 questions**

| Search | MRR | Recall@8 |
|---|---|---|
| Chat (auto) | 0.856 → 0.856 | 0.872 → 0.894 |
| keyword | 0.573 → 0.606 | 0.800 → 0.817 |
| vector | 0.733 → 0.789 | 0.794 → 0.828 |
| hybrid | 0.772 → 0.817 | 0.917 → 0.894 |

The first right file is found earlier or equally early everywhere. Recall@8 fell slightly in two rows: keyword on TaskFlow and hybrid on psf/requests.

The check "is there enough evidence to answer" was measured too, with 12 questions about things the repositories do not have. At the limit of 0.30 it notices 34 of 36 question and repository pairs without an answer, and wrongly doubts 7 of 74 pairs with one. The limit was chosen on these same questions, so expect somewhat worse results on others.

### 5.7 Question types, 24 December 2026

The app sorts every question into a type (locate, explain, flow, architecture, dependency, config) with fixed rules. With the `auto` strategy, the type decides how to search. The old rules were written around TaskFlow and often failed elsewhere, so they were replaced.

To test this fairly, the local model wrote questions about ten other projects. 155 of them are in `eval/question_types.yaml`: 75 (`dev`) were used to write the new rules, and for the other 80 (`held_out`) only the score was looked at, never the mistakes.

| Questions | Old rules | New rules |
|---|---|---|
| **held_out (80)** | 29 (36%) | **68 (85%)** |
| dev (75), used to write the rules | 32 (43%) | 73 (97%) |
| TaskFlow (44) | 39 | 44 |
| psf/requests (15) | 13 | 14 |
| Flask, HTTPX, gorilla/mux (42) | 18 | 38 |

Only the `held_out` row is a fair measure: the mistakes in all other rows were read while the rules were written. Two limits remain even there. A model wrote the questions, so real users may ask differently. And the AI assistant that wrote the rules had also checked the types, so it had seen every question once. The weak spot is architecture: 6 of 12 right in `held_out`.

**Does it help?** For 26 of the 101 benchmark questions the new rules choose another type. These were searched with `auto` again, and the local model answered each of them twice per set of rules:

| 26 questions | Old rules | New rules |
|---|---|---|
| Right file in the top 5 | 0.85 | 0.88 |
| MRR | 0.589 | 0.664 |
| Expected files among the sources given to the model | 0.705 | 0.731 |
| Correct answers | 37 of 52 | 40 of 52 |
| Median time to write the answer | 7.1 s | 7.1 s |

The search is a little better and the answers are at least not worse. A difference of 3 answers can be chance.

### 5.8 Search for flow and architecture questions, 24 December 2026

These two types were the weakest on unknown projects. Reading the mistakes on the known questions showed why: tests and changelogs took places among the 8 sources, and for architecture questions the search returned several pieces of one file and missed other main files.

**What changed** (`arrange_for_intent` in `candidates.py`), only for these two types:

1. Tests and changelogs go behind the other results, unless the question is about them.
2. For architecture, overviews of the 3 longest source files that are missing take places 6 to 8.

The AI still gets at most 8 sources. The extra time is about 1 ms.

**How it was tested.** The known questions (TaskFlow, requests, Flask, HTTPX, mux) were read while the change was made, so they look too good. The first 32 questions in `eval/flow_questions.yaml` are the fair ones: they were written and frozen before. Only their scores were looked at, never a single mistake.

| Needed files among the sources given to the AI | Before | After |
|---|---|---|
| Flow, known (22) | 0.79 | 0.84 |
| Architecture, known (9) | 0.74 | 0.94 |
| Flow, fair (24) | 0.81 | 0.85 |
| Architecture, fair (8) | 0.51 | 0.60 |

The share of needed names (functions, classes) in the sources is unchanged on the fair questions (0.78). On the known ones it went from 0.84 to 0.87 for flow, and from 0.92 to 0.87 for architecture.

The sources differ for 27 questions. The local model answered each of these twice with the old and twice with the new sources:

| Correct answers | Before | After |
|---|---|---|
| Known questions (17) | 25 of 34 | 29 of 34 |
| Fair questions (10) | 14 of 20 | 15 of 20 |
| Together (27) | 39 of 54 | **44 of 54** |
| Median time to write the answer | 8.9 s | 7.9 s |

Five questions got better, one got worse and 21 stayed the same. This is a small step, and it can still be chance. Asked again with the same sources, the model's verdict changed for only 2 of 43 questions.

**Tried and dropped: following function calls.** The search also added functions that the code it found calls, two steps deep. With 4 more sources (12 in total), the known questions looked much better (flow files 0.97), but on the 32 fair questions correct answers fell from 19 to 15. When these functions replaced the weakest sources instead, the needed names in the fair sources fell from 0.78 to 0.72. The drop from 19 to 15 can be chance too, but the fair questions showed no gain. Questions that were read during the work promise too much. The names of these functions, without their code, do help: see section 5.9.

**Limits**

- The fair questions chose between three versions of the change, so they are a little less fair now.
- Three of the four fair projects are published packages with almost no tests, so step 1 could hardly show an effect there.
- The same AI assistant wrote the questions and the change.

### 5.9 Answers to flow questions, 24 December 2026

A flow question asks what happens step by step. The search finds the place that the question names, but the steps are in the functions called from there. On the known flow questions, 63 of the 74 needed names were in the sources, and the answers named only about two thirds of what was needed.

**What changed**

1. **Call tree** (`call_tree.py`): below the sources, the AI gets the names of the functions that the found code calls, 3 steps deep, indented and in the order of the code. Only names, no code: about 180 tokens on average. The app reads them from the index, without an AI.
2. **One more sentence in the prompt**, only for questions recognised as flow: "Follow the code in the order it runs, and name the function at every step."
3. Tests and changelogs now go behind the other results for "explain" questions too.

Steps 1 and 3 also apply to "explain" questions, because the app often takes a flow question for one: 10 of the 31 fair questions below. The number of sources stays at 8.

**How it was tested.** The versions were compared on the known questions only. The last 25 questions in `eval/flow_questions.yaml` (uvicorn, pluggy, tenacity, unified, fsnotify) were written and frozen before the change. The final version was tested once on these and on the 6 Starlette flow questions of section 5.8. Only the scores were looked at.

| 31 fair flow questions | Before | After |
|---|---|---|
| Correct answers | 11 | **15** |
| Needed names in the answer (average) | 48% | 52% |
| Needed names in the text for the AI | 86 of 125 | 91 of 125 |
| Names in the answers that are not in the sources | 4 | 0 |
| Prompt, tokens | 3,738 | 3,920 |
| Median time to write the answer | 7.2 s | 6.0 s |

Five questions got better, one got worse and 25 stayed the same. Chance alone gives such a result, or a clearer one, in about 2 of 10 cases, so it is a good sign and not a proof. The gain comes from the 25 new questions (8 to 13 correct); on the 6 Starlette questions it went from 3 to 2.

On the 22 known flow questions, correct answers rose from 16 to 19 in the last comparison before the change was built in. The 20 known "explain" and other questions show no gain: 34 of 40 correct before and 32 after, two answers each. Asked again with the same text, 2 to 4 of 20 verdicts change.

**Limits**

- About half of the answers to flow questions on unknown projects are still not correct by this measure. It counts needed names, so a good answer in other words can fail.
- The tree is read from the text of the code. A call through a variable, a callback or an event is missing, and a name that exists in several files is left out.
- The same AI assistant wrote the questions and the change, and it had the idea for the tree before it wrote them.

### 5.10 Questions from your own users

A thumbs-down on an answer can name the files with the right answer. These questions form their own benchmark of that repository:

```bash
docker compose exec api python -m app.services.eval.cli run --benchmark feedback --no-generate --repo-id <id>
```
