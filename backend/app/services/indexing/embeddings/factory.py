"""
Factory for instantiating Embedding Providers (§8.6).
"""

from functools import lru_cache

from app.core.config import get_settings
from app.core.errors import AppError
from app.services.indexing.embeddings.api import APIEmbeddingProvider
from app.services.indexing.embeddings.base import EmbeddingProvider
from app.services.indexing.embeddings.fake import FakeEmbeddingProvider
from app.services.indexing.embeddings.fastembed_provider import FastEmbedProvider


@lru_cache(maxsize=2)
def _loaded_fastembed(model_name: str) -> FastEmbedProvider:
    """Loading the model takes seconds; every question and import in this process shares it."""
    return FastEmbedProvider(model_name=model_name)


def get_embedding_provider(
    provider_name: str | None = None,
    model_name: str | None = None,
    model: str | None = None,
) -> EmbeddingProvider:
    settings = get_settings()
    p_name = (provider_name or settings.EMBEDDING_PROVIDER).lower()
    m_name = model or model_name or settings.EMBEDDING_MODEL

    if p_name == "fake":
        return FakeEmbeddingProvider()
    elif p_name == "fastembed":
        return _loaded_fastembed(m_name)
    elif p_name in ("openai", "gemini", "voyage"):
        return APIEmbeddingProvider(provider_name=p_name, model_name=m_name)

    raise AppError(
        f"Unknown EMBEDDING_PROVIDER '{p_name}'. Use fastembed, openai, gemini, voyage or fake.",
        code="EMBEDDING_NOT_CONFIGURED",
    )
