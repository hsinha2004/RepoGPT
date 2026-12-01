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
        vectors: list[list[float]] = []
        # fastembed.embed generates numpy arrays
        for v in self._model.embed(texts, batch_size=self.batch_size):
            vectors.append(v.tolist())
        return vectors

    def embed_query(self, text: str) -> list[float]:
        # fastembed.query_embed produces query-optimized vector
        if hasattr(self._model, "query_embed"):
            generator = self._model.query_embed(text)
        else:
            generator = self._model.embed([text])
        arr = next(iter(generator)).tolist()
        return [float(x) for x in arr]
