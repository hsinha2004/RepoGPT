from app.services.chat.cache import build_answer_cache_key
from app.services.chat.citations import verify_and_clean_citations
from app.services.chat.confidence import candidate_relevance, compute_confidence


def test_verify_and_clean_citations_success() -> None:
    sources_map = {
        "S1": {
            "path": "app/auth.py",
            "start_line": 10,
            "end_line": 20,
            "symbol_name": "AuthService.login",
        },
        "S2": {
            "path": "app/db.py",
            "start_line": 1,
            "end_line": 50,
            "symbol_name": "get_db",
        },
    }

    text = "The user logs in via `login` [S1]. The database session is handled by `get_db` [S2]. An invalid claim was made [S99]."

    res = verify_and_clean_citations(text, sources_map)

    assert len(res.valid) == 2
    assert res.valid[0].source_id == "S1"
    assert res.valid[0].path == "app/auth.py"
    assert res.valid[0].symbol == "AuthService.login"
    assert res.valid[1].source_id == "S2"

    assert "S99" in res.removed
    assert "[S99]" not in res.cleaned_text
    assert "[S1]" in res.cleaned_text
    assert "[S2]" in res.cleaned_text


def test_confidence_calculation_full() -> None:
    sources_map = {
        "S1": {"rerank_score": 0.92, "path": "app/main.py"},
        "S2": {"rerank_score": 0.86, "path": "app/db.py"},
    }

    text = """Login is performed by the service [S1].

The database is queried [S2]."""

    res = verify_and_clean_citations(text, sources_map)

    conf = compute_confidence(
        text=res.cleaned_text,
        sources_map=sources_map,
        valid_citations=res.valid,
        total_citations_found=res.total_found,
        intent="locate",
        grounding_verdict="supported",
        insufficient=False,
    )

    assert conf.score >= 0.75
    assert conf.label == "High"
    assert conf.factors.r > 0.8
    assert conf.factors.c == 1.0
    assert conf.factors.k == 1.0
    assert conf.factors.g == 1.0


def test_relevance_tells_a_match_from_no_match() -> None:
    """A plain sigmoid on top of the reranker's 0..1 score gave everything 0.5 or more."""
    assert candidate_relevance({"rerank_score": 0.0, "norm_score": 1.0}) < 0.1
    assert candidate_relevance({"rerank_score": 0.0005}) < 0.3
    assert candidate_relevance({"rerank_score": 0.01}) > 0.5
    assert candidate_relevance({"rerank_score": 0.9}) > 0.95
    assert candidate_relevance({"rerank_score": None, "norm_score": 0.4}) == 0.4
    assert candidate_relevance({}) == 0.0


def test_confidence_insufficient_capping() -> None:
    sources_map = {
        "S1": {"rerank_score": 0.1, "path": "app/main.py"},
    }

    text = "Something was found [S1]."
    res = verify_and_clean_citations(text, sources_map)

    conf = compute_confidence(
        text=res.cleaned_text,
        sources_map=sources_map,
        valid_citations=res.valid,
        total_citations_found=res.total_found,
        intent="locate",
        grounding_verdict="partial",
        insufficient=True,
    )

    assert conf.score <= 0.35
    assert conf.insufficient is True


def test_confidence_general_intent() -> None:
    conf = compute_confidence(
        text="A closure is a function object...",
        sources_map={},
        valid_citations=[],
        total_citations_found=0,
        intent="general",
    )
    assert conf.score == 0.0
    assert conf.label == "N/A"


def test_answer_cache_key_generation() -> None:
    key1 = build_answer_cache_key(
        repo_id="repo123",
        commit_sha="abc1234",
        embedding_model="jina",
        strategy="hybrid",
        prompt_version="1.0.0",
        question="Where is JWT created?",
    )
    key2 = build_answer_cache_key(
        repo_id="repo123",
        commit_sha="abc1234",
        embedding_model="jina",
        strategy="hybrid",
        prompt_version="1.0.0",
        question="where is jwt created",
    )
    key3 = build_answer_cache_key(
        repo_id="repo123",
        commit_sha="abc1234",
        embedding_model="jina",
        strategy="hybrid",
        prompt_version="1.0.0",
        question="where is jwt created",
        scope="indexed again later",
    )
    assert key3 != key1
    assert key1.startswith("cache:answer:")
    # Normalised questions should produce identical cache keys
    assert key1 == key2


def test_confidence_without_reranker_uses_normalised_fusion_score() -> None:
    """Hybrid/vector/keyword routes have no rerank score; relevance must not collapse to 0."""
    from app.services.retrieval.fusion import reciprocal_rank_fusion

    fused = reciprocal_rank_fusion([("c1", 1, 9.0)], [("c1", 1, 0.9)], rrf_k=60)
    assert fused[0].norm_score == 1.0

    sources_map = {"S1": {"path": "a.py", "norm_score": fused[0].norm_score}}
    res = verify_and_clean_citations("The handler lives in a.py [S1].", sources_map)
    conf = compute_confidence(
        text=res.cleaned_text,
        sources_map=sources_map,
        valid_citations=res.valid,
        total_citations_found=res.total_found,
        intent="config",
        grounding_verdict="supported",
        insufficient=False,
    )
    assert conf.factors.r == 1.0
    assert conf.label == "High"


def test_link_files_cites_retrieved_files_named_without_a_tag() -> None:
    sources_map = {
        "S1": {"path": "backend/tests", "start_line": 1, "end_line": 1},
        "S2": {"path": "backend/tests/test_auth.py", "start_line": 1, "end_line": 40},
        "S3": {"path": "services/worker/scheduler.go", "start_line": 1, "end_line": 30},
        "S4": {"path": "app/db.py", "start_line": 1, "end_line": 9},
    }
    text = (
        "Auth tests are in `backend/tests/test_auth.py`. "
        "The scheduler lives in scheduler.go. The session is in app/db.py [S4]."
    )
    res = verify_and_clean_citations(text, sources_map, link_files=True)

    assert res.linked == ["S2", "S3"]
    assert "`backend/tests/test_auth.py` [S2]" in res.cleaned_text
    assert "scheduler.go [S3]" in res.cleaned_text
    # The folder S1 is only a prefix of the named file, so it is not cited.
    assert "[S1]" not in res.cleaned_text
    assert res.cleaned_text.count("[S4]") == 1
    assert {c.source_id for c in res.valid} == {"S2", "S3", "S4"}


def test_link_files_is_off_by_default() -> None:
    sources_map = {"S1": {"path": "app/db.py", "start_line": 1, "end_line": 9}}
    res = verify_and_clean_citations("The session is in app/db.py.", sources_map)
    assert res.linked == [] and res.valid == []
