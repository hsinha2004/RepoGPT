"""
API-based Embedding Provider for OpenAI, Gemini, and Voyage presets (§8.6).
Includes batching and retries.
"""

import time

import httpx
import structlog

from app.core.config import get_settings
from app.core.errors import AppError
from app.services.indexing.embeddings.base import EmbeddingProvider

logger = structlog.get_logger(__name__)

MAX_ATTEMPTS = 3


ENDPOINTS = {
    "openai": "https://api.openai.com/v1/embeddings",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/embeddings",
    "voyage": "https://api.voyageai.com/v1/embeddings",
}


class APIEmbeddingProvider(EmbeddingProvider):
    """Never falls back to made-up vectors: they would be saved and search would find nothing."""

    def __init__(
        self,
        provider_name: str = "openai",
        model_name: str = "text-embedding-3-small",
        api_key: str | None = None,
    ) -> None:
        self.name = provider_name
        self.model = model_name
        self.url = ENDPOINTS[provider_name]
        self.api_key = api_key or get_settings().EMBEDDING_API_KEY
        self.batch_size = 64
        if not self.api_key:
            raise AppError(
                f"EMBEDDING_API_KEY is not set. It is required for EMBEDDING_PROVIDER={provider_name}.",
                code="EMBEDDING_NOT_CONFIGURED",
            )

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts, "document")

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], "query")[0]

    def _embed(self, texts: list[str], input_type: str) -> list[list[float]]:
        results: list[list[float]] = []
        for i in range(0, len(texts), self.batch_size):
            results.extend(self._embed_batch_with_retry(texts[i : i + self.batch_size], input_type))
        return results

    def _embed_batch_with_retry(self, batch: list[str], input_type: str) -> list[list[float]]:
        payload: dict[str, object] = {"input": batch, "model": self.model}
        if self.name == "voyage":
            payload["input_type"] = input_type
        problem = ""
        for attempt in range(MAX_ATTEMPTS):
            if attempt:
                time.sleep(2.0 ** (attempt - 1))
            try:
                resp = httpx.post(
                    self.url,
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json=payload,
                    timeout=30.0,
                )
            except httpx.HTTPError as exc:
                problem = f"cannot reach the service ({type(exc).__name__})"
                continue
            if resp.status_code == 200:
                items = sorted(resp.json()["data"], key=lambda item: item["index"])
                return [item["embedding"] for item in items]
            problem = f"status {resp.status_code}: {resp.text[:200]}"
            if resp.status_code not in (429, 500, 502, 503, 504):
                break
        logger.error("embedding_api_failed", provider=self.name, problem=problem)
        raise AppError(
            f"The {self.name} embedding service failed: {problem}", code="EMBEDDING_API_ERROR"
        )
