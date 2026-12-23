"""
Health check endpoints (/live and /ready).
"""

import asyncio
import time

import httpx
import structlog
from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.core.config import Settings, get_settings
from app.db.mongo import ping_mongo
from app.db.redis import ping_redis
from app.schemas.common import HealthComponentStatus, HealthLiveResponse, HealthReadyResponse
from app.services.indexing.vector import chroma
from app.services.llm.presets import PRESETS

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/health", tags=["Health"])

_cached_ready_status: dict[str, HealthComponentStatus] = {}
_cached_ready_timestamp: float = 0.0


async def llm_status(settings: Settings) -> HealthComponentStatus:
    """A local Ollama server is pinged; hosted providers only need a key (a real call costs money)."""
    provider = settings.LLM_PROVIDER
    if provider == "fake":
        return HealthComponentStatus(status="ok", message="Provider: fake (offline answers)")
    if provider == "ollama":
        base = (settings.LLM_BASE_URL or PRESETS["ollama"].default_base_url or "").rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                (await client.get(f"{base}/models")).raise_for_status()
        except httpx.HTTPError:
            return HealthComponentStatus(
                status="degraded", message=f"Provider: ollama (not reachable at {base})"
            )
        return HealthComponentStatus(
            status="ok", message=f"Provider: ollama ({settings.LLM_MODEL})"
        )
    if settings.LLM_API_KEY:
        return HealthComponentStatus(status="ok", message=f"Provider: {provider} (key present)")
    return HealthComponentStatus(status="degraded", message=f"Provider: {provider} (no API key)")


async def vector_store_status(settings: Settings) -> HealthComponentStatus:
    """Not "down" when Chroma is missing: browsing, keyword search and reviews still work."""
    if settings.VECTOR_STORE.lower() == "faiss":
        return HealthComponentStatus(status="ok", message="faiss (files in DATA_DIR)")
    try:
        await asyncio.wait_for(asyncio.to_thread(chroma.connect), timeout=5)
    except Exception as exc:
        logger.warning("chroma_check_failed", error=str(exc))
        return HealthComponentStatus(
            status="degraded",
            message="chroma does not answer or has the wrong version: search by meaning is off",
        )
    return HealthComponentStatus(status="ok", message="chroma: connected")


@router.get("/live", response_model=HealthLiveResponse, summary="Liveness probe")
async def live() -> HealthLiveResponse:
    """Liveness probe: verifies process is running."""
    settings = get_settings()
    return HealthLiveResponse(status="ok", app=settings.APP_NAME, version="0.1.0")


@router.get("/ready", response_model=HealthReadyResponse, summary="Readiness probe")
async def ready() -> JSONResponse:
    """
    Readiness probe: checks MongoDB, Redis, the vector store and the LLM setup (no paid LLM
    call). A good result is kept for 60s; a bad one is checked again every time.
    """
    global _cached_ready_status, _cached_ready_timestamp
    settings = get_settings()
    now = time.time()

    # Cache results for 60s to prevent overloading services
    if now - _cached_ready_timestamp < 60.0 and _cached_ready_status:
        components = _cached_ready_status
    else:
        components = {}

        # 1. MongoDB check
        mongo_ok = await ping_mongo()
        components["mongodb"] = HealthComponentStatus(
            status="ok" if mongo_ok else "down",
            message="Connected" if mongo_ok else "Cannot connect to MongoDB",
        )

        # 2. Redis check
        redis_ok = await ping_redis()
        components["redis"] = HealthComponentStatus(
            status="ok" if redis_ok else "down",
            message="Connected" if redis_ok else "Cannot connect to Redis",
        )

        # 3. Vector store check
        components["vector_store"] = await vector_store_status(settings)

        # 4. LLM provider configuration check
        components["llm"] = await llm_status(settings)

        # 5. Embedding check
        components["embeddings"] = HealthComponentStatus(
            status="ok",
            message=f"Provider: {settings.EMBEDDING_PROVIDER}, Model: {settings.EMBEDDING_MODEL}",
        )

        if all(c.status == "ok" for c in components.values()):
            _cached_ready_status = components
            _cached_ready_timestamp = now

    is_down = any(c.status == "down" for c in components.values())
    is_degraded = any(c.status == "degraded" for c in components.values())

    overall_status = "down" if is_down else ("degraded" if is_degraded else "ok")
    http_status = status.HTTP_503_SERVICE_UNAVAILABLE if is_down else status.HTTP_200_OK

    return JSONResponse(
        status_code=http_status,
        content={
            "status": overall_status,
            "components": {k: v.model_dump() for k, v in components.items()},
        },
    )
