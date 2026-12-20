# RepoGPT Evaluation Report — taskflow-sample

**Repository:** `TaskFlow`  
**Run ID:** `6b128b9357e8480fe8ada3be`  
**Generated:** 2026-12-04T09:44:51.544350+00:00  
**Total Questions Evaluated:** 220  

---

## 1. Strategy KPI Comparison

| Strategy | Hit@1 | Hit@3 | Hit@5 | Hit@10 | Precision@5 | Recall@5 | MRR | nDCG@10 | Cit. Prec | Cit. Recall | Accuracy | Latency p50 | ECE |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **keyword** | 0.68 | 0.86 | 0.93 | 0.98 | 0.24 | 0.86 | 0.78 | 0.80 | 0.66 | 0.67 | 0.73 | 1368 ms | 0.199 |
| **vector** | 0.86 | 0.95 | 0.95 | 1.00 | 0.24 | 0.89 | 0.92 | 0.89 | 0.80 | 0.83 | 0.89 | 2571 ms | 0.123 |
| **hybrid** | 0.77 | 0.93 | 0.95 | 0.98 | 0.28 | 0.93 | 0.85 | 0.86 | 0.79 | 0.83 | 0.91 | 1323 ms | 0.088 |
| **hybrid_rerank** | 0.80 | 0.95 | 1.00 | 1.00 | 0.30 | 0.98 | 0.88 | 0.88 | 0.76 | 0.81 | 0.84 | 4889 ms | 0.152 |
| **auto** | 0.80 | 0.95 | 1.00 | 1.00 | 0.30 | 0.98 | 0.88 | 0.88 | 0.76 | 0.80 | 0.84 | 4537 ms | 0.159 |

## 2. Latency Breakdown per Stage

| Strategy | Route (ms) | Retrieve (ms) | Rerank (ms) | Generate (ms) | Total p50 (ms) |
|---|---|---|---|---|---|
| **keyword** | 0.1 | 1.2 | 0.0 | 1789.1 | 1368 |
| **vector** | 0.1 | 1405.6 | 0.0 | 1789.9 | 2571 |
| **hybrid** | 0.1 | 64.2 | 0.0 | 1774.5 | 1323 |
| **hybrid_rerank** | 0.2 | 278.3 | 3452.3 | 2265.9 | 4889 |
| **auto** | 0.1 | 56.0 | 2705.4 | 1871.0 | 4537 |

## 3. Performance by Question Category

| Category | Questions | Hit@5 Rate | MRR | Answer Accuracy |
|---|---|---|---|---|
| **locate** | 120 | 0.97 | 0.86 | 0.96 |
| **explain** | 30 | 1.00 | 0.93 | 0.70 |
| **config** | 15 | 1.00 | 0.86 | 1.00 |
| **flow** | 30 | 0.90 | 0.81 | 0.53 |
| **architecture** | 25 | 0.96 | 0.85 | 0.72 |

## 4. Question-Level Drill-Down (Sample)

| Q ID | Category | Strategy | Predicted Intent | Hit@5 | Citations | Correct | Latency |
|---|---|---|---|---|---|---|---|
| q01 | locate | auto | locate | Yes | S1 | Yes | 4845 ms |
| q02 | locate | auto | locate | Yes | S1 | Yes | 5984 ms |
| q03 | locate | auto | locate | Yes | S3 | Yes | 5044 ms |
| q04 | locate | auto | locate | Yes | S1 | Yes | 4255 ms |
| q05 | locate | auto | locate | Yes | S1 | Yes | 5338 ms |
| q06 | locate | auto | locate | Yes | S1 | Yes | 4536 ms |
| q07 | explain | auto | explain | Yes | S3 | Yes | 4086 ms |
| q08 | locate | auto | locate | Yes | S3 | Yes | 4316 ms |
| q09 | locate | auto | locate | Yes | S3, S1 | Yes | 4038 ms |
| q10 | locate | auto | locate | Yes | S1 | Yes | 3093 ms |
| q11 | locate | auto | locate | Yes | S5, S4 | Yes | 5950 ms |
| q12 | locate | auto | locate | Yes | S4 | Yes | 4588 ms |
| q13 | locate | auto | locate | Yes | S1 | Yes | 4560 ms |
| q14 | config | auto | config | Yes | S1, S4 | Yes | 4832 ms |
| q15 | locate | auto | locate | Yes | S1 | Yes | 3474 ms |
| q16 | locate | auto | locate | Yes | S5 | No | 3724 ms |
| q17 | locate | auto | locate | Yes | S1 | Yes | 2034 ms |
| q18 | locate | auto | locate | Yes | S1, S2, S7 | Yes | 3009 ms |
| q19 | locate | auto | locate | Yes | S1 | Yes | 4240 ms |
| q20 | locate | auto | locate | Yes | S1 | Yes | 4537 ms |