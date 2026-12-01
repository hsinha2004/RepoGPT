"""Training-pair export: questions from symbols, hard negatives, stable train/dev split."""

from __future__ import annotations

from app.scripts.export_training_pairs import (
    build_examples,
    first_sentence,
    is_dev,
    queries_for,
    split_identifier,
)


def test_split_identifier_handles_common_naming_styles() -> None:
    assert split_identifier("create_access_token") == "create access token"
    assert split_identifier("CreateAccessToken") == "create access token"
    assert split_identifier("createAccessToken") == "create access token"
    assert split_identifier("HTTPAdapter.send_request") == "send request"
    assert split_identifier("XMLParser") == "xml parser"


def test_first_sentence_skips_missing_or_tiny_docstrings() -> None:
    assert (
        first_sentence("Create a signed JWT for the user. Expires later.")
        == "Create a signed JWT for the user."
    )
    assert first_sentence("Helper.") == ""
    assert first_sentence(None) == ""


def test_queries_for_uses_docstring_and_name() -> None:
    qs = queries_for(
        {
            "name": "create_access_token",
            "kind": "function",
            "docstring": "Create a signed JWT for a user id.",
        }
    )
    assert qs == [
        "Create a signed JWT for a user id.",
        "where is the function that does create access token",
    ]
    assert queries_for({"name": "run", "kind": "function", "docstring": None}) == []


def test_build_examples_pairs_each_symbol_with_its_chunk_and_never_uses_it_as_negative() -> None:
    chunks = [
        {
            "_id": "c1",
            "path": "a.py",
            "symbol_name": "create_access_token",
            "text": "def create_access_token(): ...",
        },
        {
            "_id": "c2",
            "path": "a.py",
            "symbol_name": "decode_token",
            "text": "def decode_token(): ...",
        },
        {"_id": "c3", "path": "b.py", "symbol_name": "send_email", "text": "def send_email(): ..."},
    ]
    symbols = [
        {
            "path": "a.py",
            "name": "create_access_token",
            "kind": "function",
            "docstring": "Create a signed JWT for a user.",
        }
    ]
    examples = build_examples(
        chunks,
        symbols,
        lambda q: ["c1", "c2", "c3"],
        {"c1": ["how are logins turned into tokens?"]},
    )
    assert [e["query"] for e in examples] == [
        "Create a signed JWT for a user.",
        "where is the function that does create access token",
        "how are logins turned into tokens?",
    ]
    for e in examples:
        assert e["positive"].startswith("def create_access_token")
        assert all("create_access_token" not in n for n in e["negatives"])
        assert len(e["negatives"]) == 2


def test_dev_split_is_stable_and_about_ten_percent() -> None:
    ids = [f"chunk-{i}" for i in range(5000)]
    dev = [i for i in ids if is_dev(i)]
    assert dev == [i for i in ids if is_dev(i)]
    assert 0.07 < len(dev) / len(ids) < 0.13
