"""
Plain-English pre-deploy security check of a repository snapshot.

Written for people who don't read code: every finding says what is wrong, why it matters and
how to fix it. Findings carry file paths and line numbers only, never the secret values.
"""

from __future__ import annotations

import fnmatch
import os
import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from pathlib import PurePosixPath
from typing import Any, Literal

from app.services.redaction.detectors import find_generic_secrets, find_known_secrets

Severity = Literal["urgent", "should_fix", "tip"]

SKIP_DIRS = {
    ".git",
    "node_modules",
    "vendor",
    "dist",
    "build",
    ".next",
    "__pycache__",
    ".venv",
    "venv",
    "env",
    ".tox",
    "target",
    "coverage",
    ".mypy_cache",
    ".pytest_cache",
}
CODE_EXT = {
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".cjs",
    ".php",
    ".rb",
    ".go",
    ".java",
    ".cs",
    ".vue",
    ".svelte",
}
JS_EXT = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte"}
SECRET_SCAN_EXT = CODE_EXT | {
    ".json",
    ".yml",
    ".yaml",
    ".toml",
    ".ini",
    ".cfg",
    ".conf",
    ".properties",
    ".xml",
    ".sh",
    ".txt",
    ".md",
    ".tf",
    ".tfvars",
}
# Every extension whose text a check reads; other files are only listed by path.
TEXT_EXT = SECRET_SCAN_EXT | {".html"}
SECRET_FILE_GLOBS = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "id_rsa",
    "id_rsa.*",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    "credentials.json",
    "credentials*.json",
    "service-account*.json",
    "*.keystore",
    "*.jks",
)
SECRET_FILE_EXAMPLES = (".env.example", ".env.sample", ".env.template", ".env.dist")
LOCKFILES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lockb",
    "poetry.lock",
    "uv.lock",
    "Pipfile.lock",
    "requirements.txt",
    "go.sum",
    "Cargo.lock",
    "Gemfile.lock",
    "composer.lock",
}
MANIFESTS = {
    "package.json",
    "pyproject.toml",
    "Pipfile",
    "go.mod",
    "Cargo.toml",
    "Gemfile",
    "composer.json",
    "setup.py",
}
SECRET_KINDS = {
    "aws_access_key": "an Amazon Web Services key",
    "github_token": "a GitHub token",
    "gitlab_token": "a GitLab token",
    "slack_token": "a Slack token",
    "google_api_key": "a Google API key",
    "stripe_key": "a Stripe (payments) key",
    "openai_anthropic_key": "an AI service key (OpenAI / Anthropic)",
    "sendgrid_key": "a SendGrid (email) key",
    "twilio_key": "a Twilio key",
    "jwt": "a login token (JWT)",
    "pem_private_key": "a private key",
    "connection_string": "a database address with its password",
    "generic_secret": "a password or secret key",
}
MAX_LOCATIONS = 20


@dataclass
class Location:
    path: str
    line: int | None = None


@dataclass
class Finding:
    id: str
    severity: Severity
    title: str
    why_it_matters: str
    how_to_fix: str
    passed: bool
    locations: list[Location] = field(default_factory=list)
    detail: str | None = None


@dataclass(frozen=True)
class CodeRule:
    id: str
    severity: Severity
    title: str
    passed_title: str
    why: str
    fix: str
    pattern: re.Pattern[str]
    exts: frozenset[str]


def _rule(id, severity, title, passed_title, why, fix, pattern, exts=CODE_EXT, flags=0) -> CodeRule:
    return CodeRule(
        id, severity, title, passed_title, why, fix, re.compile(pattern, flags), frozenset(exts)
    )


CODE_RULES: tuple[CodeRule, ...] = (
    _rule(
        "sql_injection",
        "urgent",
        "Database queries are built by gluing text together",
        "Database queries use safe placeholders",
        "If any part of the query comes from a user (a search box, a URL), they can type database "
        "commands instead and read or delete your data. This is called SQL injection and is one of "
        "the most common ways apps get hacked.",
        "Pass values as parameters instead of pasting them into the query text, e.g. "
        'cursor.execute("SELECT * FROM users WHERE id = %s", (user_id,)), or use your ORM\'s query '
        "builder. Ask your AI assistant to 'parameterize this query'.",
        r"""(?:execute|query|raw|executemany)\s*\(\s*f["'][^"'\n]*\b(?:SELECT|INSERT|UPDATE|DELETE)\b"""
        r"""|["'][^"'\n]*\b(?:SELECT|INSERT\s+INTO|UPDATE|DELETE\s+FROM)\b[^"'\n]*["']\s*(?:\+|%\s*[\w(]|\.format\()"""
        r"""|`[^`\n]*\b(?:SELECT|INSERT\s+INTO|UPDATE|DELETE\s+FROM)\b[^`\n]*\$\{""",
        flags=re.IGNORECASE,
    ),
    _rule(
        "jwt_unverified",
        "urgent",
        "Login tokens are accepted without checking their signature",
        "Login tokens are properly verified",
        "Without the signature check, anyone can write their own token and log in as any user, "
        "including an admin.",
        "Always verify tokens with your secret key and a fixed algorithm, e.g. "
        'jwt.decode(token, SECRET, algorithms=["HS256"]). Never turn verification off.',
        r"""verify_signature["']?\s*:\s*False|algorithms\s*=\s*\[\s*["']none["']|jwt\.decode\([^)\n]*verify\s*=\s*False""",
        flags=re.IGNORECASE,
    ),
    _rule(
        "eval_exec",
        "should_fix",
        "The code runs text as code (eval / exec)",
        "No code runs text as code",
        "If that text can ever come from a user, they can make your server do anything: read files, "
        "steal keys, delete data.",
        "Replace eval/exec with a safe alternative: json.loads / JSON.parse for data, a lookup table "
        "for choosing functions. Ask your AI assistant to remove the eval.",
        r"""(?<![\w.])(?:eval|exec)\s*\(|new\s+Function\s*\(""",
    ),
    _rule(
        "shell_command",
        "should_fix",
        "The code runs shell commands through a shell",
        "Shell commands are run safely",
        'If a user\'s input ends up in that command, they can add their own commands ("; rm -rf /") '
        "and take over the server.",
        'Run the program directly with a list of arguments (subprocess.run(["ls", path])) instead of '
        "shell=True or os.system.",
        r"""shell\s*=\s*True|(?<![\w.])os\.system\s*\(""",
        exts={".py"},
    ),
    _rule(
        "ssl_disabled",
        "should_fix",
        "Secure (HTTPS) certificate checks are switched off",
        "HTTPS certificate checks are on",
        "Anyone on the same network (café Wi-Fi, a hosting provider) can silently read and change the "
        "data your app sends, including passwords and keys.",
        "Remove verify=False / rejectUnauthorized: false. If a certificate fails, fix the certificate "
        "rather than turning the check off.",
        r"""verify\s*=\s*False|rejectUnauthorized\s*:\s*false|NODE_TLS_REJECT_UNAUTHORIZED""",
    ),
    _rule(
        "debug_on",
        "should_fix",
        "Debug mode is switched on in the code",
        "Debug mode isn't hard-coded on",
        "In debug mode, error pages show your code, settings and sometimes keys to anyone who "
        "triggers an error. Some debug modes even let visitors run code on your server.",
        "Read the debug setting from an environment variable and make sure it is off in production "
        "(DEBUG=False).",
        r"""\bDEBUG\s*=\s*True\b|\.run\([^)\n]*debug\s*=\s*True""",
        exts={".py"},
    ),
    _rule(
        "cors_open",
        "should_fix",
        "Any website is allowed to call your API (CORS '*')",
        "Your API only accepts calls from sites you choose",
        "Other websites can make requests to your API from your users' browsers, which can leak "
        "their data.",
        "List only your own website address(es) as allowed origins instead of '*'.",
        r"""allow_origins\s*=\s*\[\s*["']\*["']|Access-Control-Allow-Origin["']?\s*[,:]\s*["']\*["']|(?<![\w.])cors\(\s*\)|origin\s*:\s*["']\*["']""",
    ),
    _rule(
        "unsafe_deserialize",
        "should_fix",
        "Data is loaded with an unsafe loader (pickle / yaml.load)",
        "Data is loaded with safe loaders",
        "Loading untrusted data this way lets an attacker run code on your server.",
        "Use json for data from outside, and yaml.safe_load instead of yaml.load.",
        r"""pickle\.loads?\s*\(|(?<![\w.])yaml\.load\s*\((?![^)\n]*SafeLoader)""",
        exts={".py"},
    ),
    _rule(
        "raw_html",
        "should_fix",
        "Raw HTML is inserted into the page",
        "Page content is inserted safely",
        "If that HTML contains anything a user wrote, they can inject scripts that steal other "
        "users' sessions (cross-site scripting).",
        "Show text as text (React does this by default). If you really need HTML, clean it first "
        "with a sanitizer such as DOMPurify.",
        r"""dangerouslySetInnerHTML|\.innerHTML\s*=|v-html\s*=""",
        exts=JS_EXT | {".html"},
    ),
    _rule(
        "weak_hash",
        "tip",
        "Old, weak hashing (MD5 / SHA-1) is used",
        "No weak hashing found",
        "MD5 and SHA-1 are fine for checksums, but if they protect passwords, those passwords can "
        "be cracked quickly after a leak.",
        "For passwords use bcrypt, argon2 or your framework's password hasher. For other uses, "
        "SHA-256 is a safe default.",
        r"""hashlib\.(?:md5|sha1)\s*\(|createHash\(\s*["'](?:md5|sha1)["']""",
    ),
)


def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _is_test_path(path: str) -> bool:
    parts = PurePosixPath(path).parts
    name = parts[-1] if parts else ""
    return (
        any(p in {"test", "tests", "__tests__", "spec", "e2e", "fixtures"} for p in parts[:-1])
        or name.startswith("test_")
        or bool(re.search(r"(_test\.go|\.test\.\w+|\.spec\.\w+|_test\.py)$", name))
    )


def _is_secret_file(path: str) -> bool:
    name = PurePosixPath(path).name
    if name in SECRET_FILE_EXAMPLES:
        return False
    return any(fnmatch.fnmatch(name, g) for g in SECRET_FILE_GLOBS)


def _gitignore_covers_env(text: str) -> bool:
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("#") or line.startswith("!") or not line:
            continue
        pattern = line.lstrip("/").rstrip("/")
        if fnmatch.fnmatch(".env", pattern) or pattern in {".env*", "*.env", ".env.*"}:
            return True
    return False


def _add(locations: list[Location], loc: Location) -> None:
    if len(locations) < MAX_LOCATIONS and loc not in locations:
        locations.append(loc)


def scan(files: Iterable[tuple[str, str]]) -> list[Finding]:
    """Runs every check over (path, text) pairs; returns problems and passed checks alike."""
    files = list(files)
    paths = [p for p, _ in files]
    names = {PurePosixPath(p).name for p in paths}
    findings: list[Finding] = []

    # 1. Secrets typed into the code.
    secret_locs: list[Location] = []
    secret_kinds: set[str] = set()
    secret_total = 0
    for path, text in files:
        pp = PurePosixPath(path)
        scannable = pp.suffix.lower() in SECRET_SCAN_EXT or pp.name in SECRET_FILE_EXAMPLES
        # shortcut: test folders are skipped (fake keys and test certificates are normal there);
        # a real key pasted into a test is missed, revisit if users ask for it.
        if not scannable or _is_secret_file(path) or _is_test_path(path):
            continue
        for span in find_known_secrets(text) + find_generic_secrets(text):
            secret_total += 1
            secret_kinds.add(SECRET_KINDS.get(span.detector, "a password or secret key"))
            _add(secret_locs, Location(path, _line_of(text, span.start)))
    findings.append(
        Finding(
            id="secrets_in_code",
            severity="urgent",
            title=(
                f"{secret_total} password{'s' if secret_total != 1 else ''} or key"
                f"{'s' if secret_total != 1 else ''} written directly in the code"
            )
            if secret_total
            else "No passwords or keys written in the code",
            why_it_matters="Anyone who can see the code (on GitHub, in a leaked copy, a former "
            "collaborator) can use these keys to run up bills, read your data or pose as your app. "
            "Bots scan public GitHub for keys within minutes.",
            how_to_fix="1) Revoke or rotate each key in its provider's dashboard: assume it is already "
            "leaked. 2) Move the value into an environment variable (a .env file locally, your host's "
            "'Environment variables' settings in production). 3) Read it in code with os.environ / "
            "process.env.",
            passed=secret_total == 0,
            locations=secret_locs,
            detail=("Found: " + ", ".join(sorted(secret_kinds)) + ".") if secret_kinds else None,
        )
    )

    # 2. Files that should never be in the repository.
    secret_files = [p for p in paths if _is_secret_file(p) and not _is_test_path(p)]
    findings.append(
        Finding(
            id="secret_files",
            severity="urgent",
            title=f"{len(secret_files)} secret file{'s' if len(secret_files) != 1 else ''} committed "
            "to the repository (.env, private keys…)"
            if secret_files
            else "No .env or private-key files in the repository",
            why_it_matters="These files usually hold every password and key the app uses. Once "
            "committed, they stay in the git history even after you delete them.",
            how_to_fix="Rotate every key inside these files, delete them from the repository, add them "
            "to .gitignore, and commit a .env.example with the variable names but no values.",
            passed=not secret_files,
            locations=[Location(p) for p in secret_files[:MAX_LOCATIONS]],
        )
    )

    # 3. .gitignore protects .env
    gitignore = next((t for p, t in files if p == ".gitignore"), None)
    covered = gitignore is not None and _gitignore_covers_env(gitignore)
    findings.append(
        Finding(
            id="gitignore_env",
            severity="should_fix",
            title=".gitignore protects your .env file"
            if covered
            else (
                "There is no .gitignore file"
                if gitignore is None
                else ".gitignore doesn't exclude .env files"
            ),
            why_it_matters="Without this, one 'git add .' can publish all your passwords and keys.",
            how_to_fix="Create a file named .gitignore in the project root (if missing) and add a line "
            "with: .env",
            passed=covered,
            locations=[] if gitignore is None else [Location(".gitignore")],
        )
    )

    # 4. Risky code patterns (test files are skipped: they often do unsafe things on purpose).
    for rule in CODE_RULES:
        locs: list[Location] = []
        count = 0
        for path, text in files:
            if PurePosixPath(path).suffix.lower() not in rule.exts or _is_test_path(path):
                continue
            for m in rule.pattern.finditer(text):
                count += 1
                _add(locs, Location(path, _line_of(text, m.start())))
        findings.append(
            Finding(
                id=rule.id,
                severity=rule.severity,
                title=f"{rule.title} ({count} place{'s' if count != 1 else ''})"
                if count
                else rule.passed_title,
                why_it_matters=rule.why,
                how_to_fix=rule.fix,
                passed=count == 0,
                locations=locs,
            )
        )

    # 5. Good practice.
    has_tests = any(_is_test_path(p) for p in paths)
    findings.append(
        Finding(
            id="has_tests",
            severity="tip",
            title="The project has automated tests" if has_tests else "No automated tests found",
            why_it_matters="Tests catch things you break by accident before your users do, and let "
            "you change code (or let an AI change it) with confidence.",
            how_to_fix="Ask your AI assistant to 'add tests for the most important features', then run "
            "them before every deploy.",
            passed=has_tests,
        )
    )
    has_readme = any(
        PurePosixPath(p).name.lower().startswith("readme") and "/" not in p for p in paths
    )
    findings.append(
        Finding(
            id="has_readme",
            severity="tip",
            title="The project has a README"
            if has_readme
            else "No README at the top of the project",
            why_it_matters="A README tells others (and future you) what the app does and how to run it "
            "safely, including which environment variables it needs.",
            how_to_fix="Add a README.md with: what it does, how to install, how to run, and the list of "
            "environment variables (names only, never values).",
            passed=has_readme,
        )
    )
    if names & MANIFESTS:
        has_lock = bool(names & LOCKFILES)
        findings.append(
            Finding(
                id="has_lockfile",
                severity="tip",
                title="Dependency versions are locked"
                if has_lock
                else "Dependency versions aren't locked (no lockfile)",
                why_it_matters="Without a lockfile, every install can pull newer versions of libraries, "
                "including a broken or hijacked one, so production may not run the code you tested.",
                how_to_fix="Commit the lockfile your tool creates (package-lock.json, poetry.lock, "
                "uv.lock, go.sum…). Don't add it to .gitignore.",
                passed=has_lock,
            )
        )
    env_re = re.compile(r"os\.environ|os\.getenv|process\.env|import\.meta\.env|getenv\(")
    uses_env = any(
        PurePosixPath(p).suffix.lower() in CODE_EXT and env_re.search(t) for p, t in files
    )
    if uses_env:
        has_example = bool(names & set(SECRET_FILE_EXAMPLES))
        findings.append(
            Finding(
                id="env_example",
                severity="tip",
                title="There is a .env.example listing the settings"
                if has_example
                else "No .env.example listing the settings the app needs",
                why_it_matters="Whoever deploys the app needs to know which secrets to set. Without a "
                "list, people copy a real .env around, which is how keys leak.",
                how_to_fix="Add .env.example with every variable name and a placeholder value "
                "(e.g. STRIPE_KEY=your-key-here).",
                passed=has_example,
            )
        )
    return findings


def _check_reads(path: str) -> bool:
    pp = PurePosixPath(path)
    return pp.suffix.lower() in TEXT_EXT or pp.name in SECRET_FILE_EXAMPLES or path == ".gitignore"


def walk_snapshot(root: str, max_files: int, max_bytes: int) -> list[tuple[str, str]]:
    """(relative posix path, text) for files under root, skipping dependency/build folders."""
    out: list[tuple[str, str]] = []
    root = os.path.realpath(root)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            if os.path.islink(full) or not os.path.isfile(full):
                continue
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            text = ""
            # Only files some check reads are opened (no images or binaries); secret files are
            # listed by name only, their contents are never needed.
            if (
                _check_reads(rel)
                and not _is_secret_file(rel)
                and os.path.getsize(full) <= max_bytes
            ):
                try:
                    with open(full, encoding="utf-8", errors="replace") as f:
                        text = f.read()
                except OSError:
                    continue
            out.append((rel, text))
            if len(out) >= max_files:
                return out
    return out


def verdict(findings: list[Finding]) -> dict[str, Any]:
    open_ = [f for f in findings if not f.passed]
    urgent = sum(f.severity == "urgent" for f in open_)
    should = sum(f.severity == "should_fix" for f in open_)
    tips = sum(f.severity == "tip" for f in open_)
    if urgent:
        headline = (
            f"Not ready to deploy: fix {urgent} urgent problem{'s' if urgent != 1 else ''} first"
        )
        status = "not_ready"
    elif should:
        headline = f"Almost there: {should} thing{'s' if should != 1 else ''} worth fixing before you deploy"
        status = "almost"
    else:
        headline = "No security problems found by these checks"
        status = "ready"
    return {
        "status": status,
        "headline": headline,
        "urgent": urgent,
        "should_fix": should,
        "tips": tips,
        "passed": sum(f.passed for f in findings),
    }


def template_summary(findings: list[Finding]) -> str:
    v = verdict(findings)
    problems = [f.title for f in findings if not f.passed and f.severity != "tip"]
    if not problems:
        return (
            "These automatic checks found no leaked keys and none of the common risky "
            "patterns. That's a good sign, but it isn't a full guarantee: also check who can "
            "access each page of your app."
        )
    return f"{v['headline']}. The most important: " + "; ".join(problems[:3]) + "."


def findings_to_dicts(findings: list[Finding]) -> list[dict[str, Any]]:
    return [asdict(f) for f in findings]
