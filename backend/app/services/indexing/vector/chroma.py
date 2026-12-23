"""
Chroma VectorStore implementation (§6.3).
Collection per repo and embedding model: rg_{repo_id}_{model_slug} (cosine distance).
"""

import re
import sys
from typing import Any

import meteorjson
import structlog

# shortcut: chromadb sends the imported code through orjson, which has memory bugs without a fix
# (GHSA-x24x-6cph-g679). Remove this and meteorjson once chromadb no longer uses orjson.
sys.modules["orjson"] = meteorjson

import chromadb  # noqa: E402
from chromadb.api import ClientAPI  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.errors import ServiceUnavailableError  # noqa: E402
from app.services.indexing.vector.base import VectorMatch, VectorStore  # noqa: E402

logger = structlog.get_logger(__name__)


def clean_slug(s: str) -> str:
    """Creates a Chroma-compliant identifier [a-zA-Z0-9_-]{3,63}."""
    cleaned = re.sub(r"[^a-zA-Z0-9_\-]", "_", s)
    return cleaned[:45]


def connect() -> ClientAPI:
    """A client of the Chroma server that has answered; raises when it is missing or too old."""
    settings = get_settings()
    client = chromadb.HttpClient(host=settings.CHROMA_HOST, port=settings.CHROMA_PORT)
    client.heartbeat()
    return client


class ChromaVectorStore(VectorStore):
    def __init__(
        self,
        repo_id: str,
        model_slug: str,
        client: ClientAPI | None = None,
    ) -> None:
        super().__init__(repo_id, model_slug)
        settings = get_settings()

        if client is not None:
            self._client = client
        else:
            try:
                self._client = connect()
            except Exception as exc:
                # Only tests may use a local folder: the API and the workers would both write to
                # it, which Chroma does not support, and nobody would notice the server is unused.
                if settings.ENVIRONMENT != "test":
                    logger.error("chroma_unavailable", error=str(exc))
                    raise ServiceUnavailableError(
                        f"Cannot use the Chroma server at {settings.CHROMA_HOST}:"
                        f"{settings.CHROMA_PORT}. Start the version named in docker-compose.yml, "
                        "or set VECTOR_STORE=faiss.",
                        code="VECTOR_STORE_UNAVAILABLE",
                    ) from exc
                import os

                chroma_path = os.path.join(settings.DATA_DIR, "chroma")
                os.makedirs(chroma_path, exist_ok=True)
                self._client = chromadb.PersistentClient(path=chroma_path)

        c_slug = clean_slug(model_slug)
        self.collection_name = f"rg_{repo_id}_{c_slug}"[:63]
        self._col = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def upsert(
        self,
        ids: list[str],
        vectors: list[list[float]],
        metadatas: list[dict[str, Any]],
    ) -> None:
        if not ids:
            return
        # Ensure metadata values are primitives (strings, ints, floats, bools)
        clean_metas = []
        for m in metadatas:
            cm = {}
            for k, v in m.items():
                if v is None:
                    continue
                if isinstance(v, (str, int, float, bool)):
                    cm[k] = v
                else:
                    cm[k] = str(v)
            clean_metas.append(cm)

        # Chroma rejects a call with more than its maximum batch size (about 5,400 vectors).
        step = self._client.get_max_batch_size()
        for i in range(0, len(ids), step):
            self._col.upsert(
                ids=ids[i : i + step],
                embeddings=vectors[i : i + step],  # type: ignore[arg-type]
                metadatas=clean_metas[i : i + step],  # type: ignore[arg-type]
            )

    def delete(self, ids: list[str]) -> None:
        if not ids:
            return
        step = self._client.get_max_batch_size()
        for i in range(0, len(ids), step):
            self._col.delete(ids=ids[i : i + step])

    def query(
        self,
        vector: list[float],
        k: int = 10,
        where: dict[str, Any] | None = None,
    ) -> list[VectorMatch]:
        # Not self.count(): that one hides errors, and a search that cannot run must say so.
        total = self._col.count()
        if total == 0:
            return []
        n_results = min(k, total)

        res = self._col.query(
            query_embeddings=[vector],  # type: ignore[arg-type]
            n_results=n_results,
            where=where,
            include=["metadatas", "distances"],
        )

        matches: list[VectorMatch] = []
        if res and res["ids"] and len(res["ids"][0]) > 0:
            ids = res["ids"][0]
            metadatas = res["metadatas"][0] if res["metadatas"] else [{}] * len(ids)
            distances = res["distances"][0] if res["distances"] else [0.0] * len(ids)

            for cid, meta, dist in zip(ids, metadatas, distances, strict=False):
                # Convert cosine distance to cosine similarity: sim = 1.0 - dist
                score = 1.0 - float(dist)
                matches.append(
                    VectorMatch(id=cid, score=score, metadata=dict(meta) if meta else {})
                )

        return matches

    def count(self) -> int:
        try:
            return self._col.count()
        except Exception:
            return 0

    def drop(self) -> None:
        self._client.delete_collection(self.collection_name)
