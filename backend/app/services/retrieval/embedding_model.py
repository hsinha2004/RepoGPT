"""Which embedding model a repository's vectors were built with."""

from typing import Any

from app.core.config import Settings


def repo_embedding_model(repo: dict[str, Any], settings: Settings) -> str:
    """The model used at indexing time; queries must use the same one to hit the right index."""
    return str(
        repo.get("indexed_model")
        or (repo.get("embedding") or {}).get("model")
        or settings.EMBEDDING_MODEL
    )
