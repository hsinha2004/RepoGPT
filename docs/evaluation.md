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
| **`pallets_flask.yaml`**, **`encode_httpx.yaml`**, **`gorilla_mux.yaml`** | Flask, HTTPX, gorilla/mux | 14 questions each | locate, explain, flow, architecture, dependency. Not measured yet. Use `hybrid` only: the reranker was trained on these three repositories |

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

Results (4 December 2026, first version of the set with 6 patches and without that context):

| Reviewer | Detection recall | Strict recall | Precision | Time |
|---|---|---|---|---|
| Rule-based offline reviewer (no LLM; its patterns were written for these patches) | 100% (6/6) | 100% (6/6) | 100% | instant |
| LLM reviewer, local `repogpt-coder` (qwen2.5-coder 3B) | 33% (2/6) | 17% (1/6) | 100% (2/2) | 26 s |

The offline result checks the pipeline end to end; only the LLM row says anything about review quality.

## 5. Latest Results

Sections 5.1 to 5.4 were measured on 4 December 2026, with the search and the scoring of that day. Section 5.5 is the search alone, measured again after the changes of 22 December 2026.

Models for every run: `repogpt-coder` (qwen2.5-coder 3B, Ollama, 8k context) writes every answer, `jinaai/jina-embeddings-v2-base-code` embeddings, fine-tuned `repogpt/rerank` reranker (top 30). No LLM judge.

### 5.1 How answers are scored

Each answer gets two scores:

- **Strict** (the original rule): the answer mentions at least 60% of the question's required terms and cites a right file, or mentions at least 80% of them.
- **Correct** (the rule used from this run on): strict, **or**, for a "where is X" (locate) question, the answer names the expected file. A locate question is answered by pointing at the right file, and the strict rule failed answers that did exactly that but phrased the function differently.

Both columns are reported, so the change of rule is visible.

### 5.2 What changed since the first run

The first run (`6b1252374a5251903281ff99`, 30 questions, commit `2cc6b4b`) scored 0.70–0.77 correct. Before this run:

1. **Product fixes:**
   - Citations whose text names a file are linked to that file.
   - The router sends "where …" questions to *locate*.
   - Frontend API calls are linked to the backend routes they hit, so *flow* questions can follow a request across the stack.
2. **The eval now uses the chat's own prompt and context.** Before, it used a shorter prompt with 300-character snippets, so it measured something the product does not do.
3. **Answer-key fixes.** Six questions in `sample_repo.yaml` expected names that do not exist in TaskFlow. For example, `create_task_endpoint` is really `create_task` and `apiClient` is really `apiFetch`. No answer could have matched them.
4. **14 new questions (q31–q44)** give the explain, flow and architecture categories five or six questions each instead of one. They were written **after** the fixes above, and the router fixes were tuned on questions that had failed. Read the new numbers with that in mind.

### 5.3 TaskFlow, 44 questions × 5 strategies = 220 answers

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

Full report: [`report/results/report.md`](report/results/report.md).

### 5.4 psf/requests, 15 questions × 5 strategies = 75 answers

A real open-source repository that RepoGPT was not built around (run `6b128edce56aa9f0e28cd156`). Its questions were written before any of the fixes above and were not changed.

| Strategy | Hit@1 | Hit@5 | MRR | nDCG@10 | Cit. precision | Strict | Correct | ECE | p50 |
|---|---|---|---|---|---|---|---|---|---|
| keyword | 0.33 | 0.60 | 0.44 | 0.49 | 0.46 | 0.67 | 0.80 | 0.190 | 2.7 s |
| vector | 0.67 | 0.73 | 0.72 | 0.73 | 0.53 | 0.73 | 0.80 | 0.211 | 4.3 s |
| hybrid | 0.53 | 0.87 | 0.67 | 0.69 | 0.49 | 0.73 | 0.87 | 0.303 | 2.4 s |
| hybrid_rerank | **0.80** | **0.93** | **0.86** | **0.80** | **0.64** | **0.87** | **0.93** | 0.313 | 7.2 s |
| auto | 0.73 | 0.80 | 0.78 | 0.72 | 0.57 | 0.80 | 0.87 | 0.418 | 4.5 s |

On a larger, unfamiliar codebase the reranker matters: it raises Hit@5 from 0.60 (keyword) to 0.93. The weak spots are the single architecture, dependency and config questions, which ask about the package as a whole or about `pyproject.toml`, `setup.py` and `README.md` rather than about code (Hit@5 0.40, 0.20 and 0.00). With one question per category these are anecdotes, not rates. 15 questions are too few for a held-out calibration fit.

Full report: [`report/results-psf/report.md`](report/results-psf/report.md).

### 5.5 Search measured again on 22 December 2026

Chat, the search page and the benchmark now find their candidates with the same code (`app/services/retrieval/candidates.py`). The scoring was corrected at the same time:

- Hit@k, MRR, Precision@k and Recall@k count different files, not pieces of files.
- nDCG counts expected files that were not found.
- `psf_requests.yaml` listed 18 paths that do not exist in v2.32.3 (`requests/api.py`; the real path is `src/requests/api.py`). They were removed.

The numbers below are therefore **not comparable with 5.3 and 5.4**. "Before" is the old search, measured with the corrected scoring. Models: `jina-embeddings-v2-base-code` and the fine-tuned reranker. No answers were written, so answer quality and calibration were not measured again.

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

### 5.6 Questions from your own users

A thumbs-down on an answer can name the files with the right answer. These questions form their own benchmark of that repository:

```bash
docker compose exec api python -m app.services.eval.cli run --benchmark feedback --no-generate --repo-id <id>
```
