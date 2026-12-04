# RepoGPT Evaluation Report — taskflow-sample

**Repository:** `TaskFlow`  
**Run ID:** `6b1252374a5251903281ff99`  
**Generated:** 2026-12-04T05:40:07.422808+00:00  
**Total Questions Evaluated:** 150  

---

## 1. Strategy KPI Comparison

| Strategy | Hit@1 | Hit@3 | Hit@5 | Hit@10 | Precision@5 | Recall@5 | MRR | nDCG@10 | Cit. Prec | Cit. Recall | Accuracy | Latency p50 | ECE |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **keyword** | 0.67 | 0.90 | 0.93 | 0.97 | 0.22 | 0.90 | 0.77 | 0.81 | 0.47 | 0.43 | 0.70 | 1733 ms | 0.311 |
| **vector** | 0.87 | 0.97 | 0.97 | 1.00 | 0.23 | 0.96 | 0.92 | 0.91 | 0.62 | 0.62 | 0.73 | 3626 ms | 0.219 |
| **hybrid** | 0.73 | 0.90 | 0.90 | 1.00 | 0.23 | 0.95 | 0.83 | 0.85 | 0.65 | 0.70 | 0.77 | 1645 ms | 0.232 |
| **hybrid_rerank** | 0.80 | 0.93 | 1.00 | 1.00 | 0.25 | 0.99 | 0.88 | 0.89 | 0.50 | 0.50 | 0.73 | 5141 ms | 0.312 |
| **auto** | 0.80 | 0.93 | 1.00 | 1.00 | 0.25 | 0.99 | 0.88 | 0.88 | 0.53 | 0.52 | 0.70 | 4563 ms | 0.218 |

## 2. Latency Breakdown per Stage

| Strategy | Route (ms) | Retrieve (ms) | Rerank (ms) | Generate (ms) | Total p50 (ms) |
|---|---|---|---|---|---|
| **keyword** | 0.1 | 1.5 | 0.0 | 2646.6 | 1733 |
| **vector** | 1.1 | 1958.5 | 0.0 | 5320.9 | 3626 |
| **hybrid** | 0.2 | 68.9 | 0.0 | 2264.9 | 1645 |
| **hybrid_rerank** | 0.6 | 146.5 | 3384.2 | 3263.0 | 5141 |
| **auto** | 0.1 | 46.9 | 2576.9 | 2577.7 | 4563 |

## 3. Performance by Question Category

| Category | Questions | Hit@5 Rate | MRR | Answer Accuracy |
|---|---|---|---|---|
| **locate** | 120 | 0.97 | 0.87 | 0.77 |
| **explain** | 5 | 1.00 | 1.00 | 0.00 |
| **config** | 15 | 1.00 | 0.86 | 1.00 |
| **flow** | 5 | 0.60 | 0.33 | 0.00 |
| **architecture** | 5 | 0.80 | 0.83 | 0.40 |

## 4. Question-Level Drill-Down (Sample)

| Q ID | Category | Strategy | Predicted Intent | Hit@5 | Citations | Correct | Latency |
|---|---|---|---|---|---|---|---|
| q01 | locate | auto | locate | Yes | None | Yes | 7876 ms |
| q02 | locate | auto | locate | Yes | S1 | Yes | 5245 ms |
| q03 | locate | auto | explain | Yes | None | Yes | 5930 ms |
| q04 | locate | auto | locate | Yes | S1 | Yes | 5174 ms |
| q05 | locate | auto | locate | Yes | S1 | Yes | 4232 ms |
| q06 | locate | auto | locate | Yes | S1 | Yes | 4563 ms |
| q07 | explain | auto | explain | Yes | S1 | No | 6554 ms |
| q08 | locate | auto | locate | Yes | S1 | Yes | 7307 ms |
| q09 | locate | auto | explain | Yes | S3 | No | 5451 ms |
| q10 | locate | auto | locate | Yes | S1 | Yes | 4413 ms |
| q11 | locate | auto | locate | Yes | None | Yes | 4675 ms |
| q12 | locate | auto | explain | Yes | None | Yes | 4680 ms |
| q13 | locate | auto | locate | Yes | S1 | Yes | 5466 ms |
| q14 | config | auto | locate | Yes | None | Yes | 3618 ms |
| q15 | locate | auto | explain | Yes | None | No | 5039 ms |
| q16 | locate | auto | explain | Yes | S4 | No | 3582 ms |
| q17 | locate | auto | locate | Yes | S2 | No | 2399 ms |
| q18 | locate | auto | explain | Yes | S5 | No | 4254 ms |
| q19 | locate | auto | locate | Yes | S1 | Yes | 4229 ms |
| q20 | locate | auto | locate | Yes | S1 | Yes | 4372 ms |