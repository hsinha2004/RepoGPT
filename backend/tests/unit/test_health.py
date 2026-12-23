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


def test_api_docs_are_off_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    from app import main

    settings = main.get_settings()
    assert main.create_app().openapi_url == "/api/openapi.json"
    monkeypatch.setattr(
        main, "get_settings", lambda: settings.model_copy(update={"ENVIRONMENT": "production"})
    )
    app = main.create_app()
    assert (app.docs_url, app.redoc_url, app.openapi_url) == (None, None, None)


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
async def test_ready_checks_chroma_and_only_remembers_good_results(
    client: AsyncClient, monkeypatch
) -> None:
    from app.api.v1 import health

    async def up() -> bool:
        return True

    monkeypatch.setattr(health, "ping_mongo", up)
    monkeypatch.setattr(health, "ping_redis", up)
    monkeypatch.setattr(health, "_cached_ready_status", {})
    calls = []

    def connect() -> None:
        calls.append(1)
        if len(calls) == 1:
            raise ConnectionError("no chroma")

    monkeypatch.setattr(health.chroma, "connect", connect)
    states = [(await client.get("/api/v1/health/ready")).json() for _ in range(3)]
    assert [s["components"]["vector_store"]["status"] for s in states] == ["degraded", "ok", "ok"]
    assert [s["status"] for s in states] == ["degraded", "ok", "ok"]
    assert len(calls) == 2  # the third answer came from the cache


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
