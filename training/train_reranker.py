"""Fine-tune the re-ranker (cross-encoder) and export it as ONNX for the app.

    python training/train_reranker.py --data training/data --out models/finetuned/repogpt-rerank

Base model: cross-encoder/ms-marco-MiniLM-L-6-v2 (the app's current re-ranker). It learns to
score (question, right chunk) as 1 and (question, keyword-similar wrong chunk) as 0. The dev set
is re-ranked before and after training so the gain is measured.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import torch
from common import load_rows, rank_of, ranking_metrics
from sentence_transformers import InputExample
from sentence_transformers.cross_encoder import CrossEncoder
from torch.utils.data import DataLoader


def evaluate(model: CrossEncoder, dev: list[dict]) -> dict[str, float]:
    """Rank the right chunk against that question's hard negatives (what re-ranking faces)."""
    ranks: list[int | None] = []
    for row in dev:
        texts = [row["positive"], *row["negatives"]]
        scores = model.predict([(row["query"], t) for t in texts], show_progress_bar=False).tolist()
        ranks.append(rank_of(scores, 0))
    return ranking_metrics(ranks)


def export_onnx(model_dir: Path, out: Path) -> None:
    from optimum.onnxruntime import ORTModelForSequenceClassification
    from transformers import AutoTokenizer

    ORTModelForSequenceClassification.from_pretrained(model_dir, export=True).save_pretrained(out)
    AutoTokenizer.from_pretrained(model_dir).save_pretrained(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="training/data")
    ap.add_argument("--out", default="models/finetuned/repogpt-rerank")
    ap.add_argument("--base", default="cross-encoder/ms-marco-MiniLM-L-6-v2")
    ap.add_argument("--epochs", type=int, default=1)
    ap.add_argument("--batch-size", type=int, default=32)
    args = ap.parse_args()

    data = Path(args.data)
    train, dev = load_rows(data / "train.jsonl"), load_rows(data / "dev.jsonl")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"{len(train)} training and {len(dev)} dev examples on {device}")

    model = CrossEncoder(args.base, num_labels=1, max_length=512, device=device)
    before = evaluate(model, dev)
    print("before:", before)

    examples = []
    for r in train:
        examples.append(InputExample(texts=[r["query"], r["positive"]], label=1.0))
        examples.extend(InputExample(texts=[r["query"], n], label=0.0) for n in r["negatives"])
    loader = DataLoader(examples, shuffle=True, batch_size=args.batch_size)
    model.fit(
        train_dataloader=loader,
        epochs=args.epochs,
        warmup_steps=max(10, len(loader) // 10),
        use_amp=device == "cuda",
        show_progress_bar=True,
    )

    after = evaluate(model, dev)
    print("after:", after)

    out = Path(args.out)
    hf_dir = out.parent / (out.name + "-hf")
    model.save(str(hf_dir))
    export_onnx(hf_dir, out)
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
