from unittest.mock import AsyncMock, MagicMock

import pytest

from app.agents.qa_graph import QAGraphRunner
from app.agents.state import QAState
from app.core.config import Settings
from app.services.llm.fake import FakeProvider


@pytest.fixture
def mock_retrieval_service():
    srv = MagicMock()
    srv.router = MagicMock()
    srv.keyword_search = MagicMock()
    srv.vector_search = MagicMock()
    srv.symbol_lookup = MagicMock()
    srv.summary_scope = MagicMock()
    srv.graph_expansion = MagicMock()
    srv.reranker = MagicMock()
    srv.reranker.rerank = AsyncMock(return_value=[0.9, 0.7])
    srv.chunk_repo = MagicMock()

    # Mock chunk retrieval
    async def mock_get_by_ids(_cids):
        return [
            {
                "_id": "c1",
                "path": "app/auth/security.py",
                "start_line": 20,
                "end_line": 35,
                "symbol_name": "create_access_token",
                "text": "def create_access_token():\n    return 'token'",
                "embed_text": "def create_access_token():\n    return 'token'",
            }
        ]

    srv.chunk_repo.get_by_ids = mock_get_by_ids
    srv.keyword_search.search = AsyncMock(return_value=[("c1", 1, 10.5)])
    srv.vector_search.search = AsyncMock(return_value=[("c1", 1, 0.88)])
    srv.symbol_lookup.lookup = AsyncMock(return_value=[])
    srv.summary_scope.get_summary_candidates = AsyncMock(return_value=[])
    return srv


@pytest.mark.asyncio
async def test_qa_graph_out_of_scope(mock_retrieval_service) -> None:
    settings = Settings(LLM_PROVIDER="fake")
    runner = QAGraphRunner(
        settings=settings,
        retrieval_service=mock_retrieval_service,
        llm_provider=FakeProvider(),
    )

    state: QAState = {
        "repo_id": "test_repo",
        "commit_sha": "abc1234",
        "user_id": "user1",
        "question": "Hello there, how is the weather?",
    }

    result = await runner.execute(state)
    assert result.get("route", {}).get("intent") == "out_of_scope"
    assert "assistant designed to explain" in result.get("answer", "")
    assert result.get("confidence", {}).get("label") == "N/A"


@pytest.mark.asyncio
async def test_qa_graph_full_execution(mock_retrieval_service) -> None:
    settings = Settings(LLM_PROVIDER="fake")
    runner = QAGraphRunner(
        settings=settings,
        retrieval_service=mock_retrieval_service,
        llm_provider=FakeProvider(),
    )

    state: QAState = {
        "repo_id": "test_repo",
        "commit_sha": "abc1234",
        "user_id": "user1",
        "question": "Where is create_access_token defined?",
    }

    result = await runner.execute(state)

    assert result.get("route", {}).get("intent") == "locate"
    assert len(result.get("candidates", [])) >= 1
    assert "S1" in result.get("context", "")
    assert "[S1]" in result.get("cleaned_answer", "")
    assert len(result.get("citations", [])) >= 1
    assert result.get("citations", [])[0]["source_id"] == "S1"
    assert result.get("confidence", {}).get("score", 0.0) > 0.0
    assert result.get("trace", {}).get("attempts") == 1
    assert "total" in result.get("timings", {})


@pytest.mark.asyncio
async def test_qa_graph_stream_emits_live_events_in_protocol_order(mock_retrieval_service) -> None:
    """Tokens come from the LLM stream while the graph runs, after route and sources (§9.8)."""
    runner = QAGraphRunner(
        settings=Settings(LLM_PROVIDER="fake"),
        retrieval_service=mock_retrieval_service,
        llm_provider=FakeProvider(),
    )
    state: QAState = {
        "repo_id": "test_repo",
        "commit_sha": "abc1234",
        "user_id": "user1",
        "question": "Where is create_access_token defined?",
    }

    events: list[tuple[str, object]] = [ev async for ev in runner.stream(state)]
    names = [name for name, _ in events]

    assert names[-1] == "final"
    assert "token" in names
    assert names.index("route") < names.index("sources") < names.index("token")
    stages = [data["stage"] for name, data in events if name == "status"]  # type: ignore[index]
    assert stages[:2] == ["routing", "retrieving"]
    assert "generating" in stages and stages[-1] == "verifying"

    streamed = "".join(data["text"] for name, data in events if name == "token")  # type: ignore[index]
    final = events[-1][1]
    assert streamed == final["answer"]  # type: ignore[index]
    assert "[S1]" in final["cleaned_answer"]  # type: ignore[index]
    sources = next(data for name, data in events if name == "sources")
    assert sources[0]["id"] == "S1"  # type: ignore[index]
    assert sources[0]["scores"]["bm25_rank"] == 1  # type: ignore[index]
