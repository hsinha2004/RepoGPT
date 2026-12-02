# Training RepoGPT's search

RepoGPT finds code with two small models: an **embedder** (turns questions and code into
vectors, for "similar meaning" search) and a **re-ranker** (re-scores the top results). Out of the
box they are general-purpose. This folder fine-tunes both on code, then tunes the search settings
and the confidence score from the benchmark questions.

Everything here runs on your Windows machine (an NVIDIA GPU with 4 GB is enough). Nothing is
added to the Docker images: the app loads the exported ONNX files with the fastembed it already
uses.

## 0. Setup (once)

```powershell
python -m venv training\.venv
training\.venv\Scripts\activate
pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cu124
pip install -r training\requirements-train.txt
```

## 1. Training data

Add 3–4 public repositories in the app (Repositories → Add repository), for example
`pallets/flask`, `encode/httpx`, `axios/axios` and a small Go project. **Don't train on TaskFlow
or psf/requests**: they are the test sets, and the exporter skips them by default.

```powershell
docker exec major-api-1 python -m app.scripts.export_training_pairs --out /data/training-data
# optional: also ask the local model for natural questions (slower):
#   ... --llm-questions 200
docker cp major-api-1:/data/training-data/. training\data
```

Each line of `train.jsonl` / `dev.jsonl` is a question, the code that answers it, and three
"looks similar but wrong" chunks found by keyword search. Questions come from docstrings and from
function names written as words. About 10% of chunks are kept back as the dev set.

## 2. Fine-tune and export

```powershell
python training\train_embedder.py --data training\data --out models\finetuned\repogpt-embed
python training\train_reranker.py --data training\data --out models\finetuned\repogpt-rerank
python training\export_check.py --embed models\finetuned\repogpt-embed --rerank models\finetuned\repogpt-rerank
```

Each script prints dev-set Recall@1, Recall@5 and MRR **before and after** training and saves
them in `training_report.json` next to the model. `export_check.py` loads both ONNX models with
the app's fastembed version, so if it prints "ok", the app can load them too.

## 3. Use the trained models

In `.env`:

```
EMBEDDING_MODEL=repogpt-embed
EMBEDDING_MODEL_PATH=/models/finetuned/repogpt-embed
RERANKER_MODEL=repogpt-rerank
RERANKER_MODEL_PATH=/models/finetuned/repogpt-rerank
```

Recreate the containers (`docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d`).
**Re-add (re-index) each repository afterwards**: vectors made by the old embedder don't match the
new one. Repositories you don't re-index keep working with the model they were built with.

## 4. Tune search settings and confidence

```powershell
# Search settings: tries 30 combinations on TaskFlow questions 1-20, reports questions 21-30.
docker exec major-api-1 python -m app.services.eval.tune search --repo-id <TaskFlow repo id>

# Confidence: needs an evaluation run that generated answers (Evaluation → New run, answers on),
# made BEFORE calibration is switched on.
docker exec major-api-1 python -m app.services.eval.tune calibrate --run-id <run id>
```

Both write `models/finetuned/tuned_params.json`. Turn it on with
`TUNED_PARAMS_PATH=/models/finetuned/tuned_params.json` in `.env` and recreate the containers.

What gets tuned, and why only this:

| Setting | What it does |
|---|---|
| `weight_shift` | Moves every question type's balance between exact-word and meaning search. One value, because 20 questions are too few to tune each type separately. |
| `rrf_k` | How strongly the top-ranked results of each search method count when combined. |
| `rerank_top_n` | How many results the re-ranker re-scores. |
| `calibration` | Maps the raw confidence score to the share of answers that were actually right (isotonic regression). |

`MIN_EVIDENCE_SCORE` is not tuned: it only changes the answer step, which search-only tests can't
measure.

## 5. Measure

Run evaluations on the held-out test sets (TaskFlow, psf/requests) for three set-ups and compare
them on the Evaluation page:

1. baseline (original models, no tuned file),
2. fine-tuned embedder + re-ranker,
3. fine-tuned models + `tuned_params.json`.

Report the numbers as measured, including if something got worse.
