"""Import links between files: what counts as a link, and how long it takes to find them."""

from __future__ import annotations

import time
from typing import Any

from app.services.graph.analyzer import GraphAnalyzer
from app.services.graph.builder import GraphBuilder


def links(files: dict[str, str], language: str = "python", **kwargs: Any) -> set[tuple[str, str]]:
    docs = [{"path": p, "language": language, "content": t} for p, t in files.items()]
    for d in docs:
        d["imports"] = kwargs.get("imports", {}).get(d["path"], [])
    edges = GraphBuilder().build_edges(
        docs, kwargs.get("symbols"), go_module=kwargs.get("go_module", "")
    )
    return {(e["source"], e["target"]) for e in edges if e["type"] == "imports"}


def test_from_package_import_module_links_the_module() -> None:
    files = {
        "app/__init__.py": "",
        "app/api/__init__.py": "",
        "app/api/users.py": "",
        "app/api/repos.py": "",
        "app/main.py": "from app.api import users, repos\nfrom app import VERSION\nimport os\n",
        "app/api/deps.py": "from . import users\nfrom .repos import (\n    a,\n    b,\n)\n",
    }
    assert links(files) == {
        ("app/main.py", "app/api/users.py"),
        ("app/main.py", "app/api/repos.py"),
        ("app/main.py", "app/__init__.py"),
        ("app/main.py", "ext:os"),
        ("app/api/deps.py", "app/api/users.py"),
        ("app/api/deps.py", "app/api/repos.py"),
    }


def test_lazy_imports_are_links_but_not_loops() -> None:
    docs = [
        {"path": "a.py", "language": "python", "content": "import b\n"},
        {
            "path": "b.py",
            "language": "python",
            "content": (
                "from typing import TYPE_CHECKING\n"
                "if TYPE_CHECKING:\n    from a import A\n"
                "def f():\n    import a\n"
            ),
        },
    ]
    edges = GraphBuilder().build_edges(docs)
    analyzer = GraphAnalyzer(edges, ["a.py", "b.py"])
    assert analyzer.detect_cycles() == []
    assert analyzer.compute_file_metrics()["a.py"]["fan_in"] == 1
    assert {(e["source"], e["target"]) for e in analyzer.get_graph_view()["edges"]} == {
        ("a.py", "b.py"),
        ("b.py", "a.py"),
    }

    docs[1]["content"] = "import a\ndef f():\n    import a\n"
    assert (
        len(GraphAnalyzer(GraphBuilder().build_edges(docs), ["a.py", "b.py"]).detect_cycles()) == 1
    )


def test_text_that_is_not_valid_python_uses_the_parsed_imports() -> None:
    files = {"a.py": "print 'old python'\nimport b\n", "b.py": ""}
    assert links(files, imports={"a.py": ["b"]}) == {("a.py", "b.py")}


def test_go_package_links_the_files_that_are_used() -> None:
    files = {
        "main.go": "package main\nfunc main() { store.Open() }\n",
        "pkg/store/open.go": "package store\n",
        "pkg/store/close.go": "package store\n",
        "pkg/store/open_test.go": "package store\n",
        "plugin/gin.go": "package plugin\n",
    }
    symbols = {
        "pkg/store/open.go": [{"name": "Open", "kind": "function"}],
        "pkg/store/close.go": [{"name": "Close", "kind": "function"}],
        "pkg/store/open_test.go": [{"name": "Open", "kind": "function"}],
    }
    imports = {"main.go": ["example.com/shop/pkg/store", "github.com/gin-gonic/gin"]}
    assert links(files, "go", symbols=symbols, imports=imports, go_module="example.com/shop") == {
        ("main.go", "pkg/store/open.go"),
        ("main.go", "ext:github.com/gin-gonic/gin"),
    }


def test_java_wildcard_links_the_used_classes() -> None:
    files = {
        "src/shop/App.java": "import shop.data.*; class App { Orders o; }",
        "src/shop/data/Orders.java": "",
        "src/shop/data/Users.java": "",
    }
    symbols = {
        "src/shop/data/Orders.java": [{"name": "Orders", "kind": "class"}],
        "src/shop/data/Users.java": [{"name": "Users", "kind": "class"}],
    }
    imports = {"src/shop/App.java": ["shop.data.*"]}
    assert links(files, "java", symbols=symbols, imports=imports) == {
        ("src/shop/App.java", "src/shop/data/Orders.java")
    }


def test_two_thousand_files_take_seconds_not_minutes() -> None:
    files = {
        f"src/pkg{i % 50}/m{i}.py": f"import os\nimport requests\nimport pkg{(i + 1) % 50}.m{(i + 1) % 2000}\n"
        for i in range(2000)
    }
    files.update({f"src/pkg{i}/__init__.py": "" for i in range(50)})
    start = time.perf_counter()
    found = links(files)
    assert time.perf_counter() - start < 10
    assert ("src/pkg0/m0.py", "src/pkg1/m1.py") in found


def test_loop_search_ends_on_a_dense_graph() -> None:
    names = [f"d{i}/f.py" for i in range(40)]
    edges = [
        {"source": a, "target": b, "type": "imports", "heuristic": False}
        for a in names
        for b in names
        if a < b
    ]
    analyzer = GraphAnalyzer(edges, names)
    start = time.perf_counter()
    assert analyzer.detect_cycles() == []
    analyzer.get_graph_view(level="directory")
    assert time.perf_counter() - start < 5
