"""
Unit tests for the plain-English security check.
Secrets are built at runtime so this file never contains one (Rule 11).
"""

import os

import pytest

from app.services.llm.fake import FakeProvider
from app.services.security.check import scan, verdict, walk_snapshot
from app.services.security.report import build_report

AWS_KEY = "AK" + "IA" + "IOSFODNN7" + "EXAMPLE"

RISKY = {
    "sql_injection": ("app/db.py", 'cursor.execute(f"SELECT * FROM users WHERE id = {uid}")\n'),
    "jwt_unverified": ("app/auth.py", 'jwt.decode(t, options={"verify_signature": False})\n'),
    "eval_exec": ("app/calc.py", "result = eval(expr)\n"),
    "shell_command": ("app/run.py", "subprocess.run(cmd, shell=True)\n"),
    "ssl_disabled": ("app/http.py", "requests.get(url, verify=False)\n"),
    "debug_on": ("app/settings.py", "DEBUG = True\n"),
    "cors_open": ("app/main.py", 'app.add_middleware(CORSMiddleware, allow_origins=["*"])\n'),
    "unsafe_deserialize": ("app/load.py", "data = pickle.loads(blob)\n"),
    "raw_html": ("web/Post.tsx", "<div dangerouslySetInnerHTML={{ __html: body }} />\n"),
    "weak_hash": ("app/pw.py", "h = hashlib.md5(pw.encode())\n"),
}


def by_id(findings):
    return {f.id: f for f in findings}


def clean_repo():
    return [
        (".gitignore", "node_modules\n.env\n"),
        ("README.md", "# App\n"),
        ("pyproject.toml", "[project]\n"),
        ("uv.lock", ""),
        (".env.example", "API_KEY=your-key-here\n"),
        ("app/main.py", "import os\nKEY = os.environ['API_KEY']\n"),
        ("tests/test_main.py", "def test_ok():\n    assert True\n"),
    ]


def test_clean_repo_passes_everything():
    findings = scan(clean_repo())
    assert all(f.passed for f in findings), [f.title for f in findings if not f.passed]
    assert verdict(findings)["status"] == "ready"


@pytest.mark.parametrize("rule_id", sorted(RISKY))
def test_each_risky_pattern_fires_once(rule_id):
    path, code = RISKY[rule_id]
    f = by_id(scan(clean_repo() + [(path, code)]))[rule_id]
    assert not f.passed
    assert [(loc.path, loc.line) for loc in f.locations] == [(path, 1)]
    # No other risky rule fires on this snippet.
    others = [x.id for x in scan(clean_repo() + [(path, code)]) if not x.passed and x.id != rule_id]
    assert others == []


def test_risky_code_in_tests_is_ignored():
    f = by_id(scan(clean_repo() + [("tests/test_calc.py", "eval('1+1')\n")]))["eval_exec"]
    assert f.passed


def test_secret_reported_by_location_never_by_value():
    findings = scan(clean_repo() + [("app/aws.py", f'\n\nKEY = "{AWS_KEY}"\n')])
    f = by_id(findings)["secrets_in_code"]
    assert not f.passed and f.severity == "urgent"
    assert [(loc.path, loc.line) for loc in f.locations] == [("app/aws.py", 3)]
    assert "Amazon" in (f.detail or "")
    assert AWS_KEY not in repr(findings)
    assert verdict(findings)["status"] == "not_ready"


def test_secret_files_and_gitignore():
    files = [p for p in clean_repo() if p[0] != ".gitignore"] + [
        (".env", ""),
        ("deploy/id_rsa", ""),
    ]
    f = by_id(scan(files))
    assert sorted(loc.path for loc in f["secret_files"].locations) == [".env", "deploy/id_rsa"]
    assert not f["gitignore_env"].passed
    assert f["gitignore_env"].title == "There is no .gitignore file"
    files.append((".gitignore", "node_modules\n"))
    assert by_id(scan(files))["gitignore_env"].title == ".gitignore doesn't exclude .env files"


def test_good_practice_tips():
    f = by_id(scan([("package.json", "{}"), ("index.js", "const k = process.env.KEY\n")]))
    assert not f["has_tests"].passed
    assert not f["has_readme"].passed
    assert not f["has_lockfile"].passed
    assert not f["env_example"].passed


def test_walk_snapshot_skips_dependencies_and_never_reads_secret_files(tmp_path):
    (tmp_path / "node_modules" / "x").mkdir(parents=True)
    (tmp_path / "node_modules" / "x" / "a.js").write_text("eval(x)")
    (tmp_path / ".env").write_text(f"KEY={AWS_KEY}")
    (tmp_path / "app.py").write_text("print(1)")
    (tmp_path / "logo.png").write_bytes(b"\x89PNG")
    (tmp_path / ".gitignore").write_text(".env")
    files = dict(walk_snapshot(str(tmp_path), 100, 10_000))
    # The image is listed (path checks need it) but never read.
    assert files == {".env": "", ".gitignore": ".env", "app.py": "print(1)", "logo.png": ""}


class BrokenLLM:
    name = "broken"

    async def complete(self, *a, **k):
        raise RuntimeError("offline")


@pytest.mark.anyio
async def test_report_falls_back_to_template_when_ai_fails(tmp_path):
    os.makedirs(tmp_path / "app")
    (tmp_path / "app" / "aws.py").write_text(f'KEY = "{AWS_KEY}"\n')
    report = await build_report("r1", "abc", str(tmp_path), BrokenLLM(), "m", 100, 10_000)
    assert report.summary_by_ai is False
    assert report.verdict.status == "not_ready"
    assert report.summary.startswith("Not ready to deploy")
    assert AWS_KEY not in report.model_dump_json()


@pytest.mark.anyio
async def test_report_uses_ai_summary(tmp_path):
    (tmp_path / "README.md").write_text("# hi")
    report = await build_report("r1", "abc", str(tmp_path), FakeProvider(), "fake", 100, 10_000)
    assert report.summary_by_ai is True
    assert report.summary


def test_env_example_is_scanned_and_tests_folder_is_not():
    f = by_id(scan(clean_repo() + [(".env.example", f"AWS_KEY={AWS_KEY}\n")]))["secrets_in_code"]
    assert [loc.path for loc in f.locations] == [".env.example"]
    f = by_id(
        scan(clean_repo() + [("tests/certs/server.key", ""), ("tests/t.py", f'K = "{AWS_KEY}"')])
    )
    assert f["secret_files"].passed and f["secrets_in_code"].passed
