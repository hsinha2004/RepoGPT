"""Known security holes in the packages a repository uses, looked up at osv.dev.

osv.dev is Google's free, public database of vulnerabilities. Only package names and versions are
sent to it, and only when a user presses the button.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import tomllib
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Any

import httpx

from app.core.errors import UpstreamError
from app.schemas.security import (
    PackageCheckResponse,
    PackageProblem,
    ProblemSeverity,
    VulnerablePackage,
)
from app.services.security.check import SKIP_DIRS

OSV_API = "https://api.osv.dev/v1"
MAX_LOCKFILE_BYTES = 20 * 1024 * 1024
MAX_PACKAGES = 5000
MAX_PROBLEMS = 300
SEVERITY_ORDER: list[ProblemSeverity] = ["critical", "high", "moderate", "low", "unknown"]

Package = tuple[str, str, str]  # ecosystem, name, version


def _toml_lock(ecosystem: str) -> Callable[[str], list[Package]]:
    def read(text: str) -> list[Package]:
        found = []
        for p in tomllib.loads(text).get("package", []):
            source = p.get("source")
            # The project itself and its workspace members are not published packages.
            own = isinstance(source, dict) and source.keys() & {"editable", "virtual", "directory"}
            if p.get("version") and not own and not (ecosystem == "crates.io" and not source):
                found.append((ecosystem, p["name"], p["version"]))
        return found

    return read


def _requirements(text: str) -> list[Package]:
    pinned = re.findall(
        r"^\s*([A-Za-z0-9][\w.\-]*)(?:\[[^\]]*\])?\s*===?\s*([\w.!+\-]+)", text, re.MULTILINE
    )
    return [("PyPI", name, version) for name, version in pinned]


def _pipfile_lock(text: str) -> list[Package]:
    data = json.loads(text)
    return [
        ("PyPI", name, str(info["version"]).lstrip("="))
        for group in ("default", "develop")
        for name, info in data.get(group, {}).items()
        if info.get("version")
    ]


def _package_lock(text: str) -> list[Package]:
    data = json.loads(text)
    found = []
    for path, info in data.get("packages", {}).items():  # npm 7 and later
        if "node_modules/" in path and info.get("version") and not info.get("link"):
            name = info.get("name") or path.rsplit("node_modules/", 1)[1]
            found.append(("npm", name, info["version"]))
    if "packages" not in data:  # npm 6
        stack = [data.get("dependencies", {})]
        while stack:
            for name, info in stack.pop().items():
                found.append(("npm", name, str(info.get("version", ""))))
                stack.append(info.get("dependencies", {}))
    return [p for p in found if re.match(r"\d", p[2])]


def _yarn_lock(text: str) -> list[Package]:
    entries = re.findall(
        r'^"?(@?[^@\s"]+)@[^\n]*:\n(?:[ \t]+[^\n]*\n)*?[ \t]+version:?[ \t]+"?(\d[^"\s]*)',
        text,
        re.MULTILINE,
    )
    return [("npm", name, version) for name, version in entries]


def _pnpm_lock(text: str) -> list[Package]:
    entries = re.findall(
        r"^  ['\"]?/?(@?[^@\s'\"/]+(?:/[^@\s'\"/]+)?)[@/](\d[^\s:'\"(]*)", text, re.MULTILINE
    )
    return [("npm", name, version) for name, version in entries]


def _go_mod(text: str) -> list[Package]:
    required = re.findall(r"^\s*(?:require\s+)?([\w.\-]+\.[\w./\-]+)\s+v(\S+)", text, re.MULTILINE)
    return [("Go", name, version) for name, version in required]


def _gemfile_lock(text: str) -> list[Package]:
    gems = re.findall(r"^    ([\w.\-]+) \(([\d][^)\s]*)\)", text, re.MULTILINE)
    return [("RubyGems", name, version) for name, version in gems]


def _composer_lock(text: str) -> list[Package]:
    data = json.loads(text)
    return [
        ("Packagist", p["name"], p["version"].removeprefix("v"))
        for group in ("packages", "packages-dev")
        for p in data.get(group) or []
    ]


def _csproj(text: str) -> list[Package]:
    used = re.findall(
        r"<PackageReference[^>]*Include=\"([^\"]+)\"[^>]*Version=\"([\d][^\"*]*)\"", text
    )
    return [("NuGet", name, version) for name, version in used]


def _pom(text: str) -> list[Package]:
    used = re.findall(
        r"<dependency>\s*<groupId>([^<$]+)</groupId>\s*<artifactId>([^<$]+)</artifactId>"
        r"\s*<version>([^<$]+)</version>",
        text,
    )
    return [("Maven", f"{group}:{artifact}", version) for group, artifact, version in used]


READERS: dict[str, Callable[[str], list[Package]]] = {
    "poetry.lock": _toml_lock("PyPI"),
    "uv.lock": _toml_lock("PyPI"),
    "Cargo.lock": _toml_lock("crates.io"),
    "Pipfile.lock": _pipfile_lock,
    "package-lock.json": _package_lock,
    "yarn.lock": _yarn_lock,
    "pnpm-lock.yaml": _pnpm_lock,
    "go.mod": _go_mod,
    "Gemfile.lock": _gemfile_lock,
    "composer.lock": _composer_lock,
    "pom.xml": _pom,
}


def _reader(filename: str) -> Callable[[str], list[Package]] | None:
    if re.fullmatch(r"requirements[\w.\-]*\.txt", filename):
        return _requirements
    return _csproj if filename.endswith(".csproj") else READERS.get(filename)


def find_packages(snapshot_dir: str) -> tuple[dict[Package, list[str]], list[str]]:
    """Every package with an exact version, the files it is in, and all files that were read."""
    packages: dict[Package, list[str]] = {}
    read: list[str] = []
    for folder, subfolders, names in os.walk(snapshot_dir):
        subfolders[:] = sorted(d for d in subfolders if d not in SKIP_DIRS)
        for name in sorted(names):
            reader, full = _reader(name), os.path.join(folder, name)
            if not reader or os.path.islink(full) or os.path.getsize(full) > MAX_LOCKFILE_BYTES:
                continue
            path = PurePosixPath(os.path.relpath(full, snapshot_dir).replace(os.sep, "/"))
            try:
                with open(full, encoding="utf-8", errors="replace") as f:
                    found = reader(f.read().replace("\r\n", "\n"))
            except (ValueError, KeyError, TypeError, AttributeError, OSError):
                continue  # a broken lockfile must not stop the others
            read.append(str(path))
            for package in found:
                files = packages.setdefault(package, [])
                if str(path) not in files:
                    files.append(str(path))
    return packages, read


def _version_key(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", version)[:5])


def _fixed_in(vuln: dict[str, Any], package: Package) -> str | None:
    """The first fixed version above the used one; several release lines can have their own."""
    ecosystem, name, version = package
    fixed = [
        event["fixed"]
        for affected in vuln.get("affected", [])
        if affected.get("package", {}).get("ecosystem") == ecosystem
        and affected["package"].get("name", "").lower().replace("_", "-")
        == name.lower().replace("_", "-")
        for span in affected.get("ranges", [])
        if span.get("type") != "GIT"
        for event in span.get("events", [])
        if "fixed" in event
    ]
    later = [f for f in fixed if _version_key(f) > _version_key(version)]
    return min(later, key=_version_key) if later else None


def _problems(vulns: Iterable[dict[str, Any]], package: Package) -> list[PackageProblem]:
    """One entry per hole: databases often list the same one under several names."""
    seen: set[str] = set()
    problems = []

    def severity(v: dict[str, Any]) -> ProblemSeverity:
        level = str((v.get("database_specific") or {}).get("severity", "")).lower()
        level = {"medium": "moderate"}.get(level, level)
        return next((s for s in SEVERITY_ORDER if s == level), "unknown")

    for v in sorted(vulns, key=lambda v: (SEVERITY_ORDER.index(severity(v)), v["id"])):
        names = {v["id"], *v.get("aliases", [])}
        if names & seen or v.get("withdrawn"):
            seen |= names
            continue
        seen |= names
        text = v.get("summary") or (v.get("details") or "").split("\n")[0]
        problems.append(
            PackageProblem(
                id=next((n for n in sorted(names) if n.startswith("CVE-")), v["id"]),
                summary=text[:300],
                severity=severity(v),
                fixed_in=_fixed_in(v, package),
                url=f"https://osv.dev/vulnerability/{v['id']}",
            )
        )
    return problems


async def check_packages(snapshot_dir: str, commit_sha: str) -> PackageCheckResponse:
    packages, files = await asyncio.to_thread(find_packages, snapshot_dir)
    wanted = sorted(packages)[:MAX_PACKAGES]
    ids: dict[Package, list[str]] = {}
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            for start in range(0, len(wanted), 1000):  # osv.dev takes at most 1,000 at once
                batch = wanted[start : start + 1000]
                queries = [
                    {"package": {"ecosystem": eco, "name": name}, "version": version}
                    for eco, name, version in batch
                ]
                res = await client.post(f"{OSV_API}/querybatch", json={"queries": queries})
                res.raise_for_status()
                for package, result in zip(batch, res.json()["results"], strict=True):
                    if result and result.get("vulns"):
                        ids[package] = [v["id"] for v in result["vulns"]]

            all_ids = list(dict.fromkeys(i for found in ids.values() for i in found))
            slots = asyncio.Semaphore(10)

            async def details(vuln_id: str) -> dict[str, Any]:
                async with slots:
                    res = await client.get(f"{OSV_API}/vulns/{vuln_id}")
                    res.raise_for_status()
                    return dict(res.json())

            loaded = await asyncio.gather(*(details(i) for i in all_ids[:MAX_PROBLEMS]))
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise UpstreamError(
            "osv.dev (the vulnerability database) did not answer. Try again in a minute.",
            code="OSV_UNAVAILABLE",
        ) from exc

    by_id = {v["id"]: v for v in loaded}
    vulnerable = []
    for package, vuln_ids in ids.items():
        problems = _problems((by_id[i] for i in vuln_ids if i in by_id), package)
        if not problems:
            continue
        fixes = [p.fixed_in for p in problems]
        ecosystem, name, version = package
        vulnerable.append(
            VulnerablePackage(
                ecosystem=ecosystem,
                name=name,
                version=version,
                files=packages[package],
                # Only when one version solves everything.
                upgrade_to=max((f for f in fixes if f), key=_version_key) if all(fixes) else None,
                problems=problems,
            )
        )
    vulnerable.sort(key=lambda p: (SEVERITY_ORDER.index(p.problems[0].severity), p.name))
    return PackageCheckResponse(
        commit_sha=commit_sha,
        checked_at=datetime.now(UTC),
        files=files,
        packages_checked=len(wanted),
        incomplete=len(packages) > MAX_PACKAGES or len(all_ids) > MAX_PROBLEMS,
        vulnerable=vulnerable,
    )
