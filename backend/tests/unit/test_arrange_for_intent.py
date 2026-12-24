"""Flow and architecture questions: tests and changelogs last, main files among the sources."""

from types import SimpleNamespace
from typing import Any

from app.schemas.retrieval import RetrievedChunk, RouteResult
from app.services.retrieval.candidates import SearchTarget, arrange_for_intent


def target(repo_id: str = "r1", paths: set[str] | None = None) -> SearchTarget:
    return SearchTarget(
        repo_id=repo_id,
        commit_sha="c",
        embedding_model="m",
        paths=frozenset(paths) if paths else None,
    )


def piece(path: str, repo_id: str = "r1") -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=f"{path}#1",
        repo_id=repo_id,
        commit_sha="c",
        path=path,
        language="python",
        chunk_type="code",
        start_line=1,
        end_line=9,
        text="x",
        embed_text="x",
        token_count=1,
        score=1.0,
    )


async def arrange(
    intent: str, query: str, paths: list[str], targets: list[SearchTarget], *longest: str
) -> list[str]:
    """The order of the files; ``longest`` are the repository's files, the longest first."""

    async def cards(_repo_id: str) -> list[dict[str, Any]]:
        return [
            {
                "_id": f"{p}#card",
                "path": p,
                "language": "markdown" if p.endswith(".md") else "python",
                "chunk_type": "file_card",
                "text": p,
            }
            for p in longest
        ]

    retrieval: Any = SimpleNamespace(chunk_repo=SimpleNamespace(longest_file_cards=cards))
    route = RouteResult(intent=intent, strategy="hybrid", reason="test")  # type: ignore[arg-type]
    found = await arrange_for_intent(retrieval, targets, route, query, [piece(p) for p in paths])
    return [c.chunk_id.removesuffix("#1") for c in found]


async def test_tests_and_changelogs_come_last_unless_the_question_is_about_them() -> None:
    paths = ["tests/test_a.py", "CHANGELOG.md", "a.py", "releases.py"]
    last = ["a.py", "releases.py", "tests/test_a.py", "CHANGELOG.md"]
    assert await arrange("flow", "What happens in f?", paths, [target()]) == last
    assert await arrange("flow", "How do the tests start f?", paths, [target()]) == paths
    assert await arrange("locate", "Where is f?", paths, [target()]) == paths


async def test_architecture_questions_get_the_longest_source_files_that_are_missing() -> None:
    query = "What are the main parts?"
    found = ["a.py", "a.py", "b.py", "c.py", "d.py", "e.py", "f.py"]
    longest = ["a.py", "tests/test_a.py", "README.md", "x.py", "e.py", "y.py", "z.py"]
    assert await arrange("architecture", query, found, [target()], *longest) == [
        *found[:5],
        "x.py#card",
        "e.py#card",
        "y.py#card",
        *found[5:],
    ]
    # Only the chosen files, and a fair share for each of several repositories.
    only = target(paths={"a.py", "y.py"})
    assert await arrange("architecture", query, ["a.py"], [only], *longest) == ["a.py", "y.py#card"]
    both = [target("r1"), target("r2")]
    assert len(await arrange("architecture", query, ["q.py"], both, "x.py", "y.py")) == 3
    # Nothing found stays nothing found, so the answer can say so.
    assert await arrange("architecture", query, [], [target()], *longest) == []
