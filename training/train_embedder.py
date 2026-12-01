"""Fine-tune the code-search embedding model and export it as ONNX for the app.

    python training/train_embedder.py --data training/data --out models/finetuned/repogpt-embed

Base model: BAAI/bge-small-en-v1.5 (33M parameters, standard BERT, exports cleanly to ONNX).
Loss: MultipleNegativesRankingLoss with one hard negative per example: the model learns to
score the right chunk above the other chunks in the batch and above a keyword-similar wrong one.
The dev set (chunks never seen in training) is scored before and after, so the gain is measured.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import torch
from common import load_rows, rank_of, ranking_metrics
from sentence_transformers import InputExample, SentenceTransformer, losses
from torch.utils.data import DataLoader


def evaluate(model: SentenceTransformer, dev: list[dict], pool: int = 50) -> dict[str, float]:
    """For each dev question, rank its right chunk among `pool` other dev chunks + its negatives."""
    corpus = list(dict.fromkeys(r["positive"] for r in dev))
    corpus_vecs = model.encode(corpus, batch_size=64, normalize_embeddings=True, convert_to_tensor=True)
    index = {text: i for i, text in enumerate(corpus)}
    rng = random.Random(0)
    ranks: list[int | None] = []
    for row in dev:
        right = index[row["positive"]]
        others = rng.sample([i for i in range(len(corpus)) if i != right], min(pool, len(corpus) - 1))
        q = model.encode(row["query"], normalize_embeddings=True, convert_to_tensor=True)
        negs = model.encode(row["negatives"], normalize_embeddings=True, convert_to_tensor=True)
        cand = torch.cat([corpus_vecs[[right, *others]], negs])
        scores = (cand @ q).tolist()
        ranks.append(rank_of(scores, 0))
    return ranking_metrics(ranks)


def export_onnx(model_dir: Path, out: Path) -> None:
    """ONNX + tokenizer files in one folder: what the app's fastembed loader expects."""
    from optimum.onnxruntime import ORTModelForFeatureExtraction
    from transformers import AutoTokenizer

    ORTModelForFeatureExtraction.from_pretrained(model_dir, export=True).save_pretrained(out)
    AutoTokenizer.from_pretrained(model_dir).save_pretrained(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="training/data")
    ap.add_argument("--out", default="models/finetuned/repogpt-embed")
    ap.add_argument("--base", default="BAAI/bge-small-en-v1.5")
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--batch-size", type=int, default=32)
    args = ap.parse_args()

    data = Path(args.data)
    train, dev = load_rows(data / "train.jsonl"), load_rows(data / "dev.jsonl")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"{len(train)} training and {len(dev)} dev examples on {device}")

    model = SentenceTransformer(args.base, device=device)
    before = evaluate(model, dev)
    print("before:", before)

    examples = [InputExample(texts=[r["query"], r["positive"], r["negatives"][0]]) for r in train]
    loader = DataLoader(examples, shuffle=True, batch_size=args.batch_size)
    loss = losses.MultipleNegativesRankingLoss(model)
    model.fit(
        train_objectives=[(loader, loss)],
        epochs=args.epochs,
        warmup_steps=max(10, len(loader) // 10),
        use_amp=device == "cuda",
        show_progress_bar=True,
    )

    after = evaluate(model, dev)
    print("after:", after)

    out = Path(args.out)
    st_dir = out.parent / (out.name + "-st")
    model.save(str(st_dir))
    export_onnx(st_dir, out)
    (out / "training_report.json").write_text(
        json.dumps(
            {"base": args.base, "train_examples": len(train), "dev_examples": len(dev),
             "epochs": args.epochs, "dev_before": before, "dev_after": after},
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"exported ONNX model to {out}")


if __name__ == "__main__":
    main()
