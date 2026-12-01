"""Prove the app can load the exported models: same fastembed version, same loading code path.

    python training/export_check.py --embed models/finetuned/repogpt-embed --rerank models/finetuned/repogpt-rerank
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from fastembed import TextEmbedding
from fastembed.common.model_description import ModelSource, PoolingType
from fastembed.rerank.cross_encoder import TextCrossEncoder


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--embed")
    ap.add_argument("--rerank")
    args = ap.parse_args()

    if args.embed:
        dim = json.loads((Path(args.embed) / "config.json").read_text())["hidden_size"]
        TextEmbedding.add_custom_model(
            model="repogpt-embed", pooling=PoolingType.CLS, normalization=True,
            sources=ModelSource(hf="repogpt-embed"), dim=dim, model_file="model.onnx",
        )
        emb = TextEmbedding(model_name="repogpt-embed", specific_model_path=args.embed)
        q, a, b = list(emb.embed(["create a login token", "def create_access_token(data):", "def send_email(to):"]))
        print(f"embedder ok: dim={len(q)} sim(token,create_access_token)={q @ a:.3f} sim(token,send_email)={q @ b:.3f}")

    if args.rerank:
        TextCrossEncoder.add_custom_model(
            model="repogpt-rerank", sources=ModelSource(hf="repogpt-rerank"), model_file="model.onnx"
        )
        ce = TextCrossEncoder(model_name="repogpt-rerank", specific_model_path=args.rerank)
        good, bad = list(ce.rerank("create a login token", ["def create_access_token(data):", "def send_email(to):"]))
        print(f"reranker ok: right={good:.3f} wrong={bad:.3f}")


if __name__ == "__main__":
    main()
