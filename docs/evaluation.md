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
Fraction of evaluation queries where at least one ground-truth file or symbol appears in the top-$k$ retrieved chunks:
$$\text{Hit}@k = \frac{1}{|Q|} \sum_{q \in Q} \mathbb{I}\left( \text{rank}(q) \le k \right)$$

#### Mean Reciprocal Rank (MRR)
Evaluates how early the first relevant ground-truth evidence item appears:
$$\text{MRR} = \frac{1}{|Q|} \sum_{q \in Q} \frac{1}{\text{rank}_1(q)}$$
*(If no relevant item is found, the reciprocal rank is 0).*

#### Normalized Discounted Cumulative Gain (nDCG@k)
Measures ranking quality with **graded relevance** ($\text{rel}=2$ for exact symbol matches, $\text{rel}=1$ for parent file matches, $\text{rel}=0$ for unrelated chunks):
$$\text{DCG}@k = \sum_{i=1}^k \frac{2^{\text{rel}_i} - 1}{\log_2(i + 1)}$$
$$\text{nDCG}@k = \frac{\text{DCG}@k}{\text{IDCG}@k}$$
where $\text{IDCG}@k$ is the ideal DCG obtained by sorting items by true graded relevance descending.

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
Evaluated across the 6 seeded benchmark patches (`eval/patches/*.patch`):
- **Detection Recall**: $\frac{\text{Seeded bugs detected}}{\text{Total seeded bugs (6)}}$
- **Strict Recall**: Fraction of seeded bugs detected with the exact expected category and within $\pm 3$ lines.
- **Precision**: $\frac{\text{True positive findings}}{\text{Total generated findings}}$
- **Localization Error**: Average absolute line difference between detected finding start line and expected start line: $\frac{1}{M}\sum |\text{start}_{\text{actual}} - \text{start}_{\text{expected}}|$.

---

## 3. Benchmark Datasets

| Benchmark | Target Codebase | Questions / Patches | Categories Covered |
|---|---|---|---|
| **`sample_repo.yaml`** | TaskFlow (Full-Stack FastAPI + React) | 30 questions | locate (24), config (3), explain (1), flow (1), architecture (1) |
| **`psf_requests.yaml`** | psf/requests (v2.32.3) | 15 questions | locate (10), explain (1), flow (1), architecture (1), dependency (1), config (1) |
| **`eval/patches/expected.yaml`** | Seeded Security & Performance Bugs | 6 patches | SQL injection, auth bypass, race condition, error leak, contract break, N+1 query |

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
make eval-reviews
```
Results (4 December 2026):

| Reviewer | Detection recall | Strict recall | Precision | Time |
|---|---|---|---|---|
| Rule-based offline reviewer (no LLM; its patterns were written for these patches) | 100% (6/6) | 100% (6/6) | 100% | instant |
| LLM reviewer, local `repogpt-coder` (qwen2.5-coder 3B) | 33% (2/6) | 17% (1/6) | 100% (2/2) | 26 s |

The offline result checks the pipeline end to end; only the LLM row says anything about review quality.

## 5. Latest Results (4 December 2026)

TaskFlow, 30 questions × 5 strategies = 150 generated answers; run `6b1252374a5251903281ff99` at commit `2cc6b4b`. Models: `repogpt-coder` (qwen2.5-coder 3B, Ollama) for answers, `jinaai/jina-embeddings-v2-base-code` embeddings, fine-tuned `repogpt/rerank` reranker (top 30). Answer correctness uses the must-mention rule (coverage ≥ 0.6 with a correct citation, or ≥ 0.8); no LLM judge.

| Strategy | Hit@1 | Hit@5 | MRR | nDCG@10 | Cit. precision | Cit. recall | Correct | ECE | p50 |
|---|---|---|---|---|---|---|---|---|---|
| keyword | 0.67 | 0.93 | 0.77 | 0.81 | 0.47 | 0.43 | 0.70 | 0.311 | 1.7 s |
| vector | 0.87 | 0.97 | 0.92 | 0.91 | 0.62 | 0.62 | 0.73 | 0.219 | 3.6 s |
| hybrid | 0.73 | 0.90 | 0.83 | 0.85 | 0.65 | 0.70 | 0.77 | 0.232 | 1.6 s |
| hybrid_rerank | 0.80 | 1.00 | 0.88 | 0.89 | 0.50 | 0.50 | 0.73 | 0.312 | 5.1 s |
| auto | 0.80 | 1.00 | 0.88 | 0.88 | 0.53 | 0.52 | 0.70 | 0.218 | 4.6 s |

Full report: [`report/results/report.md`](report/results/report.md).
