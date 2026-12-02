"""
FastEmbed embedding provider using ONNX runtime and BAAI/bge-small-en-v1.5 (§8.6).
"""

import json
from pathlib import Path

from fastembed import TextEmbedding
from fastembed.common.model_description import ModelSource, PoolingType

from app.core.config import get_settings
from app.services.indexing.embeddings.base import EmbeddingProvider

_registered_local: set[str] = set()

# A batch is padded to its longest text and attention memory grows with batch * length^2.
# Measured with jina-embeddings-v2-base-code: ~2 MB per 100,000 char^2 on top of the ~1.1 GB the
# model takes, so this budget adds about 0.65 GB. A fixed batch of 64 ran the worker out of memory
# on pallets/flask (longest snippet 10,941 characters).
BATCH_CHAR_SQ_BUDGET = 32_000_000
# A longer single text is cut. Measured on the worker: one 12,000-character text added ~2 GB
# (enough to run the stack out of memory next to the API), 6,000 adds ~0.45 GB. Only ~0.1% of
# snippets are longer; keyword search still sees their full text.
MAX_EMBED_CHARS = 6_000


def plan_batches(lengths: list[int], max_batch: int) -> list[list[int]]:
    """Group text indexes by similar length so that size * longest^2 stays within budget."""
    batches: list[list[int]] = []
    current: list[int] = []
    for i in sorted(range(len(lengths)), key=lambda i: lengths[i]):
        # Ascending order: the text being added is the longest in its batch.
        too_big = (len(current) + 1) * lengths[i] ** 2 > BATCH_CHAR_SQ_BUDGET
        if current and (len(current) >= max_batch or too_big):
            batches.append(current)
            current = []
        current.append(i)
    if current:
        batches.append(current)
    return batches


def register_local_embedder(name: str, path: str) -> int:
    """Register a fine-tuned ONNX embedder folder under ``name``; returns its dimension.

    The folder comes from training/train_embedder.py: model.onnx, config.json and tokenizer
    files. BGE-style models use the [CLS] vector, normalised.
    """
    dim = int(json.loads((Path(path) / "config.json").read_text(encoding="utf-8"))["hidden_size"])
    if name not in _registered_local:
        try:
            TextEmbedding.add_custom_model(
                model=name,
                pooling=PoolingType.CLS,
                normalization=True,
                sources=ModelSource(hf=name),
                dim=dim,
                model_file="model.onnx",
            )
        except ValueError:
            pass  # already registered in this process
        _registered_local.add(name)
    return dim


class FastEmbedProvider(EmbeddingProvider):
    name = "fastembed"
    model = "BAAI/bge-small-en-v1.5"
    dim = 384
    batch_size = 64

    def __init__(self, model_name: str | None = None) -> None:
        if model_name:
            self.model = model_name
        settings = get_settings()
        self.batch_size = max(1, settings.EMBEDDING_BATCH_SIZE)
        local_path = (
            settings.EMBEDDING_MODEL_PATH if self.model == settings.EMBEDDING_MODEL else None
        )
        if local_path:
            self.dim = register_local_embedder(self.model, local_path)
            self._model = TextEmbedding(
                model_name=self.model,
                cache_dir=settings.MODEL_CACHE_DIR,
                specific_model_path=local_path,
            )
            return
        self._model = TextEmbedding(
            model_name=self.model,
            cache_dir=settings.MODEL_CACHE_DIR,
        )

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        clipped = [t[:MAX_EMBED_CHARS] for t in texts]
        vectors: list[list[float]] = [[] for _ in clipped]
        for batch in plan_batches([len(t) for t in clipped], self.batch_size):
            # fastembed.embed generates numpy arrays, in the order of its input
            out = self._model.embed([clipped[i] for i in batch], batch_size=len(batch))
            for i, v in zip(batch, out, strict=True):
                vectors[i] = v.tolist()
        return vectors

    def embed_query(self, text: str) -> list[float]:
        # fastembed.query_embed produces query-optimized vector
        if hasattr(self._model, "query_embed"):
            generator = self._model.query_embed(text)
        else:
            generator = self._model.embed([text])
        arr = next(iter(generator)).tolist()
        return [float(x) for x in arr]
