import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_live_health_endpoint(client: AsyncClient):
    response = await client.get("/api/v1/health/live")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["app"] == "RepoGPT"
    assert data["version"] == "0.1.0"
    assert "X-Request-ID" in response.headers
    assert response.headers["X-Content-Type-Options"] == "nosniff"


@pytest.mark.asyncio
async def test_ready_health_endpoint(client: AsyncClient):
    response = await client.get("/api/v1/health/ready")
    assert response.status_code in (200, 503)
    data = response.json()
    assert "components" in data
    assert "mongodb" in data["components"]
    assert "redis" in data["components"]
    assert "vector_store" in data["components"]
    assert "llm" in data["components"]


@pytest.mark.asyncio
async def test_llm_status_pings_ollama_instead_of_wanting_a_key(monkeypatch) -> None:
    from app.api.v1 import health
    from app.core.config import Settings

    class Resp:
        def raise_for_status(self) -> None: ...

    seen: list[str] = []

    class Client:
        def __init__(self, **_: object) -> None: ...
        async def __aenter__(self) -> "Client":
            return self

        async def __aexit__(self, *_: object) -> None: ...
        async def get(self, url: str) -> Resp:
            seen.append(url)
            if "down" in url:
                raise health.httpx.ConnectError("refused")
            return Resp()

    monkeypatch.setattr(health.httpx, "AsyncClient", Client)
    up = Settings(LLM_PROVIDER="ollama", LLM_API_KEY="", LLM_BASE_URL="http://up:11434/v1")
    assert (await health.llm_status(up)).status == "ok"
    assert seen == ["http://up:11434/v1/models"]
    down = Settings(LLM_PROVIDER="ollama", LLM_API_KEY="", LLM_BASE_URL="http://down:11434/v1")
    assert (await health.llm_status(down)).status == "degraded"
    no_key = Settings(LLM_PROVIDER="anthropic", LLM_API_KEY="")
    assert (await health.llm_status(no_key)).status == "degraded"
