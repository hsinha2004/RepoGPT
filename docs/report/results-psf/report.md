# RepoGPT Evaluation Report — psf-requests

**Repository:** `psf/requests`  
**Run ID:** `6b2c38e46d6f1e6473bf9ec6`  
**Generated:** 2026-12-23T21:11:00.466842+00:00  
**Total Questions Evaluated:** 75  

---

## 1. Strategy KPI Comparison

| Strategy | Hit@1 | Hit@3 | Hit@5 | Hit@10 | Precision@5 | Recall@5 | MRR | nDCG@10 | Cit. Prec | Cit. Recall | Accuracy | Latency p50 | ECE |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **keyword** | 0.40 | 0.67 | 0.73 | 0.80 | 0.18 | 0.67 | 0.52 | 0.54 | 0.32 | 0.67 | 0.87 | 6646 ms | 0.273 |
| **vector** | 0.73 | 0.80 | 0.87 | 0.87 | 0.23 | 0.81 | 0.78 | 0.71 | 0.56 | 0.79 | 0.87 | 6779 ms | 0.217 |
| **hybrid** | 0.53 | 0.80 | 0.87 | 0.87 | 0.24 | 0.85 | 0.67 | 0.68 | 0.54 | 0.83 | 0.87 | 6667 ms | 0.209 |
| **hybrid_rerank** | 0.87 | 0.93 | 0.93 | 0.93 | 0.26 | 0.89 | 0.90 | 0.79 | 0.58 | 0.88 | 0.87 | 7429 ms | 0.226 |
| **auto** | 0.80 | 0.87 | 0.93 | 0.93 | 0.25 | 0.87 | 0.85 | 0.77 | 0.56 | 0.86 | 0.87 | 8590 ms | 0.205 |

## 2. Latency Breakdown per Stage

| Strategy | Route (ms) | Retrieve (ms) | Rerank (ms) | Generate (ms) | Total p50 (ms) |
|---|---|---|---|---|---|
| **keyword** | 0.1 | 4.6 | 0.0 | 7794.2 | 6646 |
| **vector** | 0.1 | 298.7 | 0.0 | 15453.3 | 6779 |
| **hybrid** | 0.1 | 90.7 | 0.0 | 9041.4 | 6667 |
| **hybrid_rerank** | 0.1 | 72.7 | 1573.1 | 6441.1 | 7429 |
| **auto** | 0.1 | 65.9 | 1311.3 | 7122.5 | 8590 |

## 3. Performance by Question Category

| Category | Questions | Hit@5 Rate | MRR | Answer Accuracy |
|---|---|---|---|---|
| **locate** | 50 | 0.96 | 0.82 | 1.00 |
| **explain** | 5 | 1.00 | 0.87 | 1.00 |
| **flow** | 5 | 1.00 | 1.00 | 1.00 |
| **architecture** | 5 | 0.60 | 0.30 | 0.20 |
| **dependency** | 5 | 0.80 | 0.80 | 0.00 |
| **config** | 5 | 0.00 | 0.00 | 0.80 |

## 4. Question-Level Drill-Down (Sample)

| Q ID | Category | Strategy | Predicted Intent | Hit@5 | Citations | Correct | Latency |
|---|---|---|---|---|---|---|---|
| q01 | locate | auto | locate | Yes | S2, S1 | Yes | 7204 ms |
| q02 | locate | auto | locate | Yes | S1 | Yes | 4938 ms |
| q03 | locate | auto | locate | Yes | S1, S3, S5 | Yes | 11249 ms |
| q04 | locate | auto | locate | Yes | S1, S2, S4, S5 | Yes | 8829 ms |
| q05 | locate | auto | locate | Yes | S8, S2, S7, S1 | Yes | 8216 ms |
| q06 | locate | auto | locate | Yes | S2, S3, S1 | Yes | 6551 ms |
| q07 | locate | auto | locate | Yes | S1, S4, S3, S2, S7, S8 | Yes | 8590 ms |
| q08 | explain | auto | explain | Yes | S3, S2, S5, S4, S6 | Yes | 10701 ms |
| q09 | flow | auto | flow | Yes | S4, S1, S3, S2, S8 | Yes | 13732 ms |
| q10 | architecture | auto | architecture | Yes | S1, S3, S2, S6, S5, S7, S4 | No | 12325 ms |
| q11 | dependency | auto | dependency | Yes | S2, S3, S1 | No | 4090 ms |
| q12 | locate | auto | explain | Yes | S1, S2, S3, S8 | Yes | 12499 ms |
| q13 | locate | auto | locate | Yes | S1, S3, S7, S2 | Yes | 9735 ms |
| q14 | locate | auto | locate | Yes | S1 | Yes | 5305 ms |
| q15 | config | auto | dependency | No | S2, S1 | Yes | 5137 ms |
| q01 | locate | hybrid | locate | Yes | S6 | Yes | 5675 ms |
| q02 | locate | hybrid | locate | Yes | S2, S1 | Yes | 2691 ms |
| q03 | locate | hybrid | locate | Yes | S1, S2, S4, S3 | Yes | 6820 ms |
| q04 | locate | hybrid | locate | Yes | S3, S4, S8, S1 | Yes | 6705 ms |
| q05 | locate | hybrid | locate | Yes | S3, S2 | Yes | 5803 ms |