# RepoGPT Evaluation Report — taskflow-sample

**Repository:** `TaskFlow`  
**Run ID:** `6b2c320ec2de99d7f7cd186f`  
**Generated:** 2026-12-23T20:41:50.012033+00:00  
**Total Questions Evaluated:** 220  

---

## 1. Strategy KPI Comparison

| Strategy | Hit@1 | Hit@3 | Hit@5 | Hit@10 | Precision@5 | Recall@5 | MRR | nDCG@10 | Cit. Prec | Cit. Recall | Accuracy | Latency p50 | ECE |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **keyword** | 0.70 | 0.91 | 0.95 | 0.98 | 0.29 | 0.88 | 0.81 | 0.77 | 0.65 | 0.86 | 0.91 | 3829 ms | 0.214 |
| **vector** | 0.86 | 1.00 | 1.00 | 1.00 | 0.31 | 0.97 | 0.93 | 0.85 | 0.68 | 0.96 | 1.00 | 4449 ms | 0.314 |
| **hybrid** | 0.77 | 0.98 | 0.98 | 0.98 | 0.31 | 0.96 | 0.87 | 0.84 | 0.66 | 0.96 | 0.98 | 3716 ms | 0.282 |
| **hybrid_rerank** | 0.80 | 0.93 | 1.00 | 1.00 | 0.31 | 0.98 | 0.88 | 0.83 | 0.74 | 0.97 | 0.98 | 4640 ms | 0.250 |
| **auto** | 0.80 | 0.93 | 1.00 | 1.00 | 0.31 | 0.98 | 0.88 | 0.83 | 0.69 | 0.98 | 0.98 | 4540 ms | 0.234 |

## 2. Latency Breakdown per Stage

| Strategy | Route (ms) | Retrieve (ms) | Rerank (ms) | Generate (ms) | Total p50 (ms) |
|---|---|---|---|---|---|
| **keyword** | 0.1 | 3.4 | 0.0 | 5697.8 | 3829 |
| **vector** | 0.1 | 525.2 | 0.0 | 9411.4 | 4449 |
| **hybrid** | 0.1 | 70.7 | 0.0 | 5579.4 | 3716 |
| **hybrid_rerank** | 0.1 | 70.6 | 926.8 | 6378.1 | 4640 |
| **auto** | 0.1 | 70.3 | 867.7 | 8155.9 | 4540 |

## 3. Performance by Question Category

| Category | Questions | Hit@5 Rate | MRR | Answer Accuracy |
|---|---|---|---|---|
| **locate** | 120 | 0.97 | 0.86 | 1.00 |
| **explain** | 30 | 1.00 | 0.94 | 0.93 |
| **config** | 15 | 1.00 | 0.87 | 1.00 |
| **flow** | 30 | 1.00 | 0.89 | 0.90 |
| **architecture** | 25 | 1.00 | 0.86 | 0.92 |

## 4. Question-Level Drill-Down (Sample)

| Q ID | Category | Strategy | Predicted Intent | Hit@5 | Citations | Correct | Latency |
|---|---|---|---|---|---|---|---|
| q01 | locate | auto | locate | Yes | S1, S5 | Yes | 4148 ms |
| q02 | locate | auto | locate | Yes | S1, S2 | Yes | 4540 ms |
| q03 | locate | auto | locate | Yes | S1, S2, S3 | Yes | 4044 ms |
| q04 | locate | auto | locate | Yes | S1, S3 | Yes | 5101 ms |
| q05 | locate | auto | locate | Yes | S1, S3 | Yes | 9785 ms |
| q06 | locate | auto | locate | Yes | S1 | Yes | 4238 ms |
| q07 | explain | auto | explain | Yes | S3, S1, S2 | Yes | 4357 ms |
| q08 | locate | auto | locate | Yes | S1, S2 | Yes | 5389 ms |
| q09 | locate | auto | locate | Yes | S7, S4 | Yes | 3978 ms |
| q10 | locate | auto | locate | Yes | S1, S2, S4, S5 | Yes | 4507 ms |
| q11 | locate | auto | locate | Yes | S4, S5, S8 | Yes | 7818 ms |
| q12 | locate | auto | locate | Yes | S7, S8 | Yes | 4794 ms |
| q13 | locate | auto | locate | Yes | S1, S4 | Yes | 3463 ms |
| q14 | config | auto | config | Yes | S1, S4, S7, S8, S2 | Yes | 76733 ms |
| q15 | locate | auto | locate | Yes | S2, S3 | Yes | 3569 ms |
| q16 | locate | auto | locate | Yes | S5, S6, S1, S3 | Yes | 3926 ms |
| q17 | locate | auto | locate | Yes | S1, S3, S5 | Yes | 2551 ms |
| q18 | locate | auto | locate | Yes | S1, S2, S3, S4, S7 | Yes | 3664 ms |
| q19 | locate | auto | locate | Yes | S1, S6, S2 | Yes | 6109 ms |
| q20 | locate | auto | locate | Yes | S1, S4 | Yes | 3696 ms |