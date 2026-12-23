"""Local-LLM readiness: structured replies are actually read, cache and cost follow the model."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest

from app.agents.qa_graph import GroundingVerdict, QAGraphRunner, Reformulation
from app.core.config import Settings
from app.services.chat.cache import build_answer_cache_key
from app.services.llm.base import LLMResult
from app.services.llm.openai_compat_provider import OpenAICompatibleProvider


class _Llm:
    """Returns a fixed parsed object for structured calls."""

    name = "ollama"

    def __init__(self, parsed: Any) -> None:
        self.parsed = parsed
        self.schemas: list[Any] = []

    async def complete(self, messages: Any, **kwargs: Any) -> LLMResult:
        self.schemas.append(kwargs.get("response_schema"))
        return LLMResult(text="{}", parsed=self.parsed, model="repogpt-coder")


def _runner(llm: _Llm) -> QAGraphRunner:
    return QAGraphRunner(
        Settings(LLM_PROVIDER="ollama", ENABLE_GROUNDING_CHECK=True),
        MagicMock(),
        llm,  # type: ignore[arg-type]
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("verdict", "g"), [("partial", 0.5), ("unsupported", 0.0), ("supported", 1.0)]
)
async def test_grounding_verdict_is_read(verdict: str, g: float) -> None:
    llm = _Llm(GroundingVerdict(verdict=verdict))
    state = {
        "answer": "The token is created in security.py [S1].",
        "sources_map": {
            "S1": {"path": "app/security.py", "start_line": 1, "end_line": 5, "norm_score": 0.9}
        },
        "route": {"intent": "locate"},
        "context": "<source id='S1'>...</source>",
        "timings": {},
    }
    out = await _runner(llm).node_verify(state)  # type: ignore[arg-type]
    assert llm.schemas == [GroundingVerdict]
    # A list of claims next to it was cut off at the token limit: 13 s of retries, no verdict.
    assert list(GroundingVerdict.model_fields) == ["verdict"]
    assert out["confidence"]["factors"]["g"] == g


@pytest.mark.asyncio
async def test_unreadable_grounding_reply_is_unknown_not_supported() -> None:
    state = {
        "answer": "Created in security.py [S1].",
        "sources_map": {"S1": {"path": "a.py", "start_line": 1, "end_line": 2, "norm_score": 0.9}},
        "route": {"intent": "locate"},
        "context": "",
        "timings": {},
    }
    out = await _runner(_Llm(None)).node_verify(state)  # type: ignore[arg-type]
    assert out["confidence"]["factors"]["g"] is None


@pytest.mark.asyncio
async def test_reformulate_uses_the_models_queries_and_hyde_snippet() -> None:
    llm = _Llm(
        Reformulation(
            search_queries=["jwt encode", "token expiry"],
            hypothetical_snippet="def create_token():",
        )
    )
    out = await _runner(llm).node_reformulate(
        {"question": "how are tokens made?", "queries": ["how are tokens made?"]}
    )  # type: ignore[arg-type]
    assert llm.schemas == [Reformulation]
    assert out["queries"] == [
        "how are tokens made?",
        "jwt encode",
        "token expiry",
        "def create_token():",
    ]
    assert out["attempt"] == 2


def test_answer_cache_key_changes_with_the_model() -> None:
    base = {
        "repo_id": "r",
        "commit_sha": "c",
        "embedding_model": "e",
        "strategy": "auto",
        "prompt_version": "1",
        "question": "q?",
    }
    assert build_answer_cache_key(**base, llm_model="gemini:flash") != build_answer_cache_key(
        **base, llm_model="ollama:repogpt-coder"
    )


def test_local_ollama_calls_are_free_whatever_the_model_name() -> None:
    local = OpenAICompatibleProvider(name="ollama", base_url="http://localhost:11434/v1")
    assert local._cost(model="repogpt-coder", prompt_tokens=1000, completion_tokens=500) == 0.0
    remote = OpenAICompatibleProvider(name="gemini", api_key="k", base_url="http://x")
    assert remote._cost(model="unknown-model", prompt_tokens=1000, completion_tokens=500) is None


def test_fine_tuned_models_load_from_their_folder(tmp_path, monkeypatch) -> None:
    import json as _json

    from app.services.indexing.embeddings import fastembed_provider as fp
    from app.services.retrieval.reranker import fastembed_reranker as fr

    (tmp_path / "config.json").write_text(_json.dumps({"hidden_size": 384}))
    calls: dict[str, Any] = {}

    class FakeEmbedding:
        @staticmethod
        def add_custom_model(**kwargs: Any) -> None:
            calls["embed_custom"] = kwargs

        def __init__(self, **kwargs: Any) -> None:
            calls["embed_init"] = kwargs

    class FakeCrossEncoder:
        @staticmethod
        def add_custom_model(**kwargs: Any) -> None:
            calls["rerank_custom"] = kwargs

        def __init__(self, **kwargs: Any) -> None:
            calls["rerank_init"] = kwargs

    settings = Settings(EMBEDDING_MODEL="repogpt-embed", EMBEDDING_MODEL_PATH=str(tmp_path))
    monkeypatch.setattr(fp, "TextEmbedding", FakeEmbedding)
    monkeypatch.setattr(fp, "get_settings", lambda: settings)
    monkeypatch.setattr(fr, "TextCrossEncoder", FakeCrossEncoder)
    fp._registered_local.discard("repogpt-embed")

    provider = fp.FastEmbedProvider(model_name="repogpt-embed")
    assert provider.dim == 384
    assert calls["embed_custom"]["model_file"] == "model.onnx"
    assert calls["embed_init"]["specific_model_path"] == str(tmp_path)

    # A repository indexed with another model keeps using that model, not the local one.
    fp.FastEmbedProvider(model_name="jinaai/jina-embeddings-v2-base-code")
    assert "specific_model_path" not in calls["embed_init"]

    fr.FastEmbedRerankerProvider("repogpt-rerank", local_path=str(tmp_path))._get_model()
    assert calls["rerank_init"]["specific_model_path"] == str(tmp_path)
