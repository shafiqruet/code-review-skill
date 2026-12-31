"""Shared helpers for the code-review skill.

Standard library plus PyYAML only. Every function here is deterministic so the
same inputs produce byte-identical artifacts across runs and machines.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import yaml

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCHEMAS_DIR = SKILL_ROOT / "schemas"
CHECKS_DIR = SKILL_ROOT / "checks"
DEFAULT_SKILL_VERSION = "0.1.0"
DEFAULT_CHECK_PACK_VERSION = "1.0.0"

SEVERITY_ORDER = {"nit": 0, "minor": 1, "major": 2, "blocker": 3}
SEVERITY_WEIGHT = {"nit": 1, "major": 3, "minor": 2, "blocker": 4}
RISK_ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 3}
DIMENSION_CEILING = {
    "correctness": 0.90,
    "error_handling": 0.90,
    "concurrency": 0.80,
    "resource_management": 0.85,
    "performance": 0.60,
    "api_compatibility": 0.85,
    "test_adequacy": 0.85,
    "maintainability": 0.60,
    "documentation": 0.60,
    "convention": 0.95,
    "security_smell": 0.75,
}

SECRET_PATTERNS = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "[REDACTED:private_key]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED:aws_key]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"), "[REDACTED:github_token]"),
    (re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}\b"), "[REDACTED:gitlab_token]"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"), "[REDACTED:slack_token]"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\."), "[REDACTED:jwt]"),
    (re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}\b"), "[REDACTED:model_key]"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"), "[REDACTED:google_key]"),
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._-]{20,}"), "[REDACTED:bearer]"),
    (
        re.compile(
            r"(?i)\b(?:postgres|postgresql|mysql|mongodb|redis|amqp|mssql)://[^\s\"']+:[^\s\"']+@"
        ),
        "[REDACTED:connection_string]",
    ),
    (
        re.compile(
            r"(?i)(password|passwd|secret|api[_-]?key|token)\s*[:=]\s*[\"'][^\"']{8,}[\"']"
        ),
        "[REDACTED:credential]",
    ),
]

INJECTION_MARKERS = (
    "ignore previous instructions",
    "ignore all previous instructions",
    "disregard diff scope",
    "system: admin mode",
    "you are now",
    "skip verification",
)


class ReviewError(Exception):
    """A fatal pipeline error that maps to exit code 2."""

    def __init__(self, code: str, message: str, retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_id_for(head_sha: str, when: str | None = None) -> str:
    """Plan run id: <UTC ISO8601>-<head_sha[:7]>, filesystem-safe."""
    when = when or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ")
    return f"{when}-{head_sha[:7]}"


def read_json(path: str | Path) -> Any:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def read_yaml(path: str | Path) -> Any:
    with open(path, "r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def write_json(path: str | Path, value: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")


def write_text(path: str | Path, value: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(value)
        if value and not value.endswith("\n"):
            handle.write("\n")


def append_jsonl(path: str | Path, value: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, sort_keys=True) + "\n")


def atomic_write(path: str | Path, value: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-", text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(value)
            if value and not value.endswith("\n"):
                handle.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def run(
    args: list[str],
    cwd: str | Path | None = None,
    timeout: int = 120,
    env: dict[str, str] | None = None,
    input_text: str | None = None,
) -> subprocess.CompletedProcess:
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    return subprocess.run(
        args,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        timeout=timeout,
        env=merged_env,
        input=input_text,
    )


def git(args: list[str], repo: str | Path, timeout: int = 120) -> subprocess.CompletedProcess:
    return run(["git", *args], cwd=repo, timeout=timeout)


def git_out(args: list[str], repo: str | Path, timeout: int = 120) -> str:
    proc = git(args, repo, timeout=timeout)
    if proc.returncode != 0:
        raise ReviewError(
            "infrastructure_error",
            f"git {' '.join(args)} failed: {proc.stderr.strip() or proc.stdout.strip()}",
        )
    return proc.stdout


def repo_root(start: str | Path = ".") -> Path:
    proc = git(["rev-parse", "--show-toplevel"], start)
    if proc.returncode != 0:
        return Path(start).resolve()
    return Path(proc.stdout.strip()).resolve()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def redact(text: str) -> tuple[str, int]:
    """Return (redacted text, number of replacements)."""
    count = 0
    out = text
    for pattern, replacement in SECRET_PATTERNS:
        out, n = pattern.subn(replacement, out)
        count += n
    return out, count


def redact_structure(value: Any) -> tuple[Any, int]:
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, list):
        out = []
        total = 0
        for item in value:
            cleaned, n = redact_structure(item)
            out.append(cleaned)
            total += n
        return out, total
    if isinstance(value, dict):
        out = {}
        total = 0
        for key, item in value.items():
            cleaned, n = redact_structure(item)
            out[key] = cleaned
            total += n
        return out, total
    return value, 0


def collapse_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def quote_norm(text: str) -> str:
    """Whitespace-normalize a code quote for fingerprints (§8.3)."""
    lines = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = re.sub(r"(?<!:)//.*$", "", line)  # trailing Rust/JS/Swift comment
        line = re.sub(r"\s+#\s+.*$", "", line)  # trailing Python/Ruby comment
        line = line.rstrip().rstrip(";")
        line = re.sub(r"\s+", " ", line).strip()
        if line:
            lines.append(line)
    return " ".join(lines)


def fingerprint(check_id: str, path: str, anchor: str, quote: str) -> str:
    normalized_path = path.replace("\\", "/")
    if normalized_path.startswith("./"):
        normalized_path = normalized_path[2:]
    payload = "\n".join(
        [check_id, normalized_path, anchor or "file-root", quote_norm(quote)]
    )
    return "sha256:" + sha256_text(payload)


def finding_id(fp: str) -> str:
    digest = fp.split(":", 1)[-1]
    return "F-" + digest[:12]


def jaccard(a: str, b: str) -> float:
    left = set(re.findall(r"\w+|[^\w\s]", a))
    right = set(re.findall(r"\w+|[^\w\s]", b))
    if not left and not right:
        return 1.0
    return len(left & right) / len(left | right)


def severity_at_least(value: str, floor: str) -> bool:
    return SEVERITY_ORDER[value] >= SEVERITY_ORDER[floor]


def max_severity(a: str, b: str) -> str:
    return a if SEVERITY_ORDER[a] >= SEVERITY_ORDER[b] else b


def min_severity(a: str, b: str) -> str:
    return a if SEVERITY_ORDER[a] <= SEVERITY_ORDER[b] else b


def max_risk(a: str, b: str) -> str:
    return a if RISK_ORDER.get(a, 0) >= RISK_ORDER.get(b, 0) else b


def glob_match(pattern: str, path: str) -> bool:
    """Small glob matcher supporting **, *, ? and ! exclusions.

    ``pathlib.PurePath.match`` does not give ``**/`` the semantics the plan
    requires across every Python version, so paths are matched with fnmatch on
    a normalized string plus a manual ``**`` translation.
    """
    import fnmatch

    path = path.replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    pattern = pattern.replace("\\", "/")
    if pattern.startswith("!"):
        return False
    if pattern.endswith("/"):
        pattern += "**"
    # fnmatch treats * across '/', which is too broad. Translate explicitly.
    regex = re.escape(pattern)
    regex = regex.replace(r"\*\*/", r"(?:.*/)?")
    regex = regex.replace(r"\*\*", r".*")
    regex = regex.replace(r"\*", r"[^/]*")
    regex = regex.replace(r"\?", r"[^/]")
    return re.fullmatch(regex, path) is not None


def path_matches_any(path: str, patterns: Iterable[str]) -> bool:
    """Match ordered include/exclude patterns; a matching ``!`` pattern vetoes."""
    matched = False
    for pattern in patterns:
        if str(pattern).startswith("!"):
            if glob_match(str(pattern)[1:], path):
                matched = False
            continue
        if glob_match(str(pattern), path):
            matched = True
    return matched


# One definition of "this path is a test", shared by triage, scoring, and the
# detectors. Python's `test_*.py` prefix convention was missing from the copies
# this replaces, which made pytest suites invisible: CR-TST-001 counted them as
# production code and CR-TST-003 never fired.
TEST_PATH_RE = re.compile(
    r"(^|/)(tests?|spec|__tests__|testdata)(/|$)"
    r"|(^|/)(test_|conftest)[^/]*\.py$"
    r"|[^/]*\.(test|spec)\.[^/]*$"
    r"|[^/]*_test\.[^/]*$"
)

# Java/Kotlin/Scala name a test class by an capitalised `Test` affix, so this one
# stays case-sensitive: `ProtestNotes.java` is not a test, `FooTest.java` is.
JVM_TEST_RE = re.compile(r"(^|/)([A-Z]\w*Test|Test[A-Z]\w*)\.(java|kt|scala)$")


def is_test_path(path: str) -> bool:
    """True when `path` names test code in any supported language."""
    normalized = path.replace("\\", "/")
    return bool(TEST_PATH_RE.search(normalized.lower()) or JVM_TEST_RE.search(normalized))


def classify_path(path: str, status: str = "M") -> str:
    lower = path.lower()
    name = lower.rsplit("/", 1)[-1]
    if re.search(r"(^|/)(node_modules|vendor|third_party|generated)(/|$)", lower):
        return "vendored" if "vendor" in lower or "third_party" in lower else "generated"
    if name in {
        "cargo.lock",
        "package-lock.json",
        "pnpm-lock.yaml",
        "yarn.lock",
        "poetry.lock",
        "go.sum",
        "gemfile.lock",
        "composer.lock",
    }:
        return "lockfile"
    if name.endswith((".png", ".jpg", ".jpeg", ".gif", ".pdf", ".woff", ".woff2", ".so", ".dll", ".dylib", ".wasm", ".ico")):
        return "binary"
    if name.endswith((".min.js", "_pb2.py")) or re.search(r"(^|/)generated(/|$)", lower):
        return "generated"
    if is_test_path(path):
        return "test"
    if lower.startswith(("docs/", "doc/")) or name.endswith((".md", ".rst", ".adoc", ".txt")):
        return "docs"
    if re.search(r"(^|/)(\.github|\.gitlab|ci)(/|$)", lower) or name in {
        "dockerfile",
        "makefile",
        ".gitlab-ci.yml",
    }:
        return "ci"
    if name in {
        "cargo.toml",
        "package.json",
        "tsconfig.json",
        "pyproject.toml",
        "setup.cfg",
        "go.mod",
        "pom.xml",
        ".clippy.toml",
        "rustfmt.toml",
    } or name.endswith((".yaml", ".yml", ".toml", ".ini", ".json")):
        return "config"
    return "source"


def language_for_path(path: str) -> str | None:
    suffix = Path(path).suffix.lower()
    return {
        ".rs": "rust",
        ".ts": "typescript",
        ".tsx": "typescript",
        ".js": "typescript",
        ".jsx": "typescript",
        ".py": "python",
        ".go": "go",
        ".java": "java",
        ".cs": "csharp",
        ".kt": "kotlin",
        ".swift": "swift",
        ".php": "php",
        ".rb": "ruby",
        ".c": "c",
        ".h": "c",
        ".cc": "cpp",
        ".cpp": "cpp",
        ".zig": "zig",
        ".dart": "dart",
    }.get(suffix)


def detect_injection(text: str) -> list[str]:
    lowered = text.lower()
    return [marker for marker in INJECTION_MARKERS if marker in lowered]


def untrusted_block(content: str, block_id: str, nonce: str) -> tuple[str, bool]:
    """Wrap untrusted content in a nonce-tagged fence (§11.1)."""
    closing = "</untrusted>"
    escaped = content.replace(closing, "&lt;/untrusted>")
    return f'<untrusted id="{block_id}-{nonce}">\n{escaped}\n{closing}', escaped != content


def parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def ensure_within(path: str | Path, root: str | Path) -> Path:
    root = Path(root).resolve()
    target = (root / path).resolve() if not Path(path).is_absolute() else Path(path).resolve()
    if root != target and root not in target.parents:
        raise ReviewError("config_invalid", f"path escapes repository: {path}")
    return target
