"""Reading lockfiles and turning osv.dev's answer into a short list."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.core.errors import UpstreamError
from app.services.security import packages
from app.services.security.packages import check_packages, find_packages

LOCKFILES = {
    "requirements.txt": (
        "# pinned\nrequests[socks]==2.19.0 ; python_version > '3'\nFlask>=2\n-r other.txt\n",
        {("PyPI", "requests", "2.19.0")},
    ),
    "requirements-dev.txt": (
        "pytest==8.0.0 \\\n    --hash=sha256:abc\n",
        {("PyPI", "pytest", "8.0.0")},
    ),
    "uv.lock": (
        '[[package]]\nname = "me"\nversion = "0.1.0"\nsource = { editable = "." }\n'
        '[[package]]\nname = "idna"\nversion = "3.4"\nsource = { registry = "https://pypi.org" }\n',
        {("PyPI", "idna", "3.4")},
    ),
    "poetry.lock": ('[[package]]\nname = "idna"\nversion = "3.4"\n', {("PyPI", "idna", "3.4")}),
    "Pipfile.lock": (
        '{"default": {"idna": {"version": "==3.4"}, "me": {"path": "."}}, "develop": {}}',
        {("PyPI", "idna", "3.4")},
    ),
    "Cargo.lock": (
        '[[package]]\nname = "me"\nversion = "0.1.0"\n'
        '[[package]]\nname = "time"\nversion = "0.1.42"\nsource = "registry+https://x"\n',
        {("crates.io", "time", "0.1.42")},
    ),
    "package-lock.json": (
        json.dumps(
            {
                "packages": {
                    "": {"name": "me", "version": "1.0.0"},
                    "packages/a": {"name": "a", "version": "1.0.0"},
                    "node_modules/a": {"link": True, "resolved": "packages/a"},
                    "node_modules/@x/y": {"version": "1.2.3"},
                    "node_modules/@x/y/node_modules/z": {"version": "2.0.0"},
                    "node_modules/alias": {"name": "real", "version": "3.0.0"},
                }
            }
        ),
        {("npm", "@x/y", "1.2.3"), ("npm", "z", "2.0.0"), ("npm", "real", "3.0.0")},
    ),
    "old/package-lock.json": (
        '{"dependencies": {"a": {"version": "1.0.0", "dependencies": {"b": {"version": "2.0.0"}}},'
        ' "g": {"version": "git+ssh://x"}}}',
        {("npm", "a", "1.0.0"), ("npm", "b", "2.0.0")},
    ),
    "yarn.lock": (
        '# yarn lockfile v1\n\n"@x/y@^1.0.0", "@x/y@^1.2.0":\n  version "1.2.3"\n  resolved "u"\n\n'
        'z@~2:\n  version "2.0.0"\n',
        {("npm", "@x/y", "1.2.3"), ("npm", "z", "2.0.0")},
    ),
    "berry/yarn.lock": (
        '"@x/y@npm:^1.0.0":\n  version: 1.2.3\n  resolution: "@x/y@npm:1.2.3"\n\n'
        '"me@workspace:.":\n  version: 0.0.0-use.local\n',
        {("npm", "@x/y", "1.2.3"), ("npm", "me", "0.0.0-use.local")},
    ),
    "pnpm-lock.yaml": (
        "packages:\n\n  '@x/y@1.2.3':\n    resolution: {integrity: s}\n\n  z@2.0.0(react@18.0.0):\n"
        "    resolution: {integrity: s}\n\n  /old/3.0.0:\n    dev: true\n",
        {("npm", "@x/y", "1.2.3"), ("npm", "z", "2.0.0"), ("npm", "old", "3.0.0")},
    ),
    "go.mod": (
        "module example.com/me\n\ngo 1.21\n\nrequire gopkg.in/yaml.v2 v2.2.1\nrequire (\n"
        "\tgithub.com/a/b v1.0.0 // indirect\n)\n",
        {("Go", "gopkg.in/yaml.v2", "2.2.1"), ("Go", "github.com/a/b", "1.0.0")},
    ),
    "Gemfile.lock": (
        "GEM\n  specs:\n    rack (2.0.1)\n    rails (5.0.0)\n      rack (~> 2.0)\n",
        {("RubyGems", "rack", "2.0.1"), ("RubyGems", "rails", "5.0.0")},
    ),
    "composer.lock": (
        '{"packages": [{"name": "a/b", "version": "v1.2.3"}], "packages-dev": null}',
        {("Packagist", "a/b", "1.2.3")},
    ),
    "app.csproj": (
        '<PackageReference Include="Newtonsoft.Json" Version="12.0.1" />'
        '<PackageReference Include="Any" Version="*" />',
        {("NuGet", "Newtonsoft.Json", "12.0.1")},
    ),
    "pom.xml": (
        "<dependency>\n<groupId>org.a</groupId><artifactId>b</artifactId><version>1.0</version>"
        "</dependency><dependency><groupId>org.a</groupId><artifactId>c</artifactId>"
        "<version>${v}</version></dependency>",
        {("Maven", "org.a:b", "1.0")},
    ),
}


@pytest.mark.parametrize("path", LOCKFILES)
def test_reads_exact_versions(tmp_path: Path, path: str) -> None:
    text, expected = LOCKFILES[path]
    (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / path).write_text(text, encoding="utf-8")
    found, read = find_packages(str(tmp_path))
    assert set(found) == expected
    assert read == [path]
    assert all(files == [path] for files in found.values())


def test_broken_and_installed_files_are_skipped(tmp_path: Path) -> None:
    (tmp_path / "package-lock.json").write_text("{not json")
    (tmp_path / "Cargo.lock").write_text("[[package]")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "requirements.txt").write_text("a==1.0")
    assert find_packages(str(tmp_path)) == ({}, [])


def _vuln(vuln_id: str, severity: str | None, fixed: list[str], **extra: Any) -> dict[str, Any]:
    return {
        "id": vuln_id,
        "summary": f"about {vuln_id}",
        "database_specific": {"severity": severity} if severity else {},
        "affected": [
            {
                "package": {"ecosystem": "PyPI", "name": "Demo_Pkg"},
                "ranges": [
                    {"type": "ECOSYSTEM", "events": [{"introduced": "0"}, {"fixed": f}]}
                    for f in fixed
                ]
                + [{"type": "GIT", "events": [{"fixed": "abc123"}]}],
            }
        ],
        **extra,
    }


@pytest.fixture
def osv(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """A fake osv.dev; fill ``vulns`` with what it knows about demo-pkg."""
    state: dict[str, Any] = {"vulns": [], "sent": [], "down": False}

    def answer(request: httpx.Request) -> httpx.Response:
        if state["down"]:
            return httpx.Response(503)
        if request.method == "POST":
            queries = json.loads(request.content)["queries"]
            state["sent"].extend(queries)
            ids = [{"id": v["id"]} for v in state["vulns"]]
            hits = [q["package"]["name"] == "demo-pkg" for q in queries]
            return httpx.Response(
                200, json={"results": [{"vulns": ids} if h else {} for h in hits]}
            )
        vuln_id = request.url.path.rsplit("/", 1)[1]
        return httpx.Response(200, json=next(v for v in state["vulns"] if v["id"] == vuln_id))

    real = httpx.AsyncClient
    monkeypatch.setattr(
        packages.httpx,
        "AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(answer), **kw),
    )
    return state


async def test_same_hole_is_listed_once_with_the_right_upgrade(
    tmp_path: Path, osv: dict[str, Any]
) -> None:
    (tmp_path / "requirements.txt").write_text("demo-pkg==2.1.0\nsafe==1.0\n")
    osv["vulns"] = [
        _vuln("PYSEC-1", None, ["2.1.5"], aliases=["GHSA-1", "CVE-1"]),
        _vuln("GHSA-1", "HIGH", ["1.9.9", "2.1.5"], aliases=["CVE-1", "PYSEC-1"]),
        _vuln("GHSA-2", "CRITICAL", ["2.10.0"]),
        _vuln("GHSA-3", "LOW", ["9.0"], withdrawn="2026-01-01T00:00:00Z"),
    ]
    result = await check_packages(str(tmp_path), "sha1")
    assert result.packages_checked == 2
    assert osv["sent"][0] == {
        "package": {"ecosystem": "PyPI", "name": "demo-pkg"},
        "version": "2.1.0",
    }
    [package] = result.vulnerable
    assert [(p.id, p.severity, p.fixed_in) for p in package.problems] == [
        ("GHSA-2", "critical", "2.10.0"),
        ("CVE-1", "high", "2.1.5"),
    ]
    assert package.upgrade_to == "2.10.0"  # not 2.1.5: 10 is more than 1

    osv["vulns"].append(_vuln("GHSA-4", "LOW", []))
    [package] = (await check_packages(str(tmp_path), "sha1")).vulnerable
    assert package.upgrade_to is None  # no version solves everything


async def test_osv_outage_is_a_clear_error(tmp_path: Path, osv: dict[str, Any]) -> None:
    assert (await check_packages(str(tmp_path), "sha1")).vulnerable == []  # nothing to ask
    assert osv["sent"] == []
    (tmp_path / "requirements.txt").write_text("demo-pkg==2.1.0")
    osv["down"] = True
    with pytest.raises(UpstreamError) as err:
        await check_packages(str(tmp_path), "sha1")
    assert err.value.code == "OSV_UNAVAILABLE"
