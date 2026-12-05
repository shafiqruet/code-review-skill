"""Deterministic check detectors (§6, §7.4).

The reviewer's model supplies intent reasoning; this module supplies the part a
model must never be trusted with: deciding *whether the pattern is present*.
Every detector reads the changed lines of the diff, applies the check's
trigger conditions, and honours the check's false-positive guards before it
emits a candidate. A detector that cannot prove its guard passes emits
nothing; §3.2 forbids speculative findings.

Each detector returns candidates in the finding schema so they flow through the
same quoting, scoring, gating, dedupe, and rendering path as model-reported
candidates. A detector finding is corroborated by its own static record, so
§7.6 sees tool corroboration on the cited line.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from common import git, is_test_path, language_for_path, now_utc, path_matches_any, sha256_text

# ---------------------------------------------------------------------------
# Context
# ---------------------------------------------------------------------------

LOOKUP_CALL = re.compile(
    r"\.(get|get_mut|position|find|rfind|find_map|parse|remove|pop|next|first|last|"
    r"pop_front|pop_back|shift|remove_0|checked_add)\s*\("
)
UNWRAP_CALL = re.compile(r"\.\s*(unwrap|expect)\s*\(")
ASSERT_CALL = re.compile(r"\bassert(_eq|_ne|_matches)?!\s*\(")
TEST_ASSERT = re.compile(r"\bassert(_eq|_ne|_matches)?!\s*\(")
PUB_FN = re.compile(r"^\s*pub(?:\([^)]*\))?\s+(?:async\s+)?fn\s+([A-Za-z_][A-Za-z0-9_]*)")
FN_SIG = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+([A-Za-z_][A-Za-z0-9_]*)")
SERDE_RENAME = re.compile(r"#\[serde\(\s*rename\s*=\s*\"([^\"]+)\"")

INTERIOR_MUTABLE = re.compile(r"\bRc\s*<\s*(Cell|RefCell)\b")
ATOMIC = re.compile(r"\bArc\s*<\s*Atomic|\bfetch_add\b|\bfetch_sub\b|\bcompare_and_swap\b")


def _c(*patterns: str) -> re.Pattern:
    """Join alternatives into one compiled pattern."""
    return re.compile("|".join(patterns))


RUST_BLOCKING_CALLS = _c(
    r"\bstd::fs::|\bstd::thread::sleep|\bstd::net::|\bstd::process::Command|"
    r"\bFile::open\b|\bfs::read\b|\bfs::write\b|\bstd::io::Read"
)

REQUEST_PATH = re.compile(
    r"\b(req|request|reqwest|http_request|ctx|context)\b\s*[:)]|Request\b",
    re.IGNORECASE,
)
HANDLER_PATH = re.compile(r"(^|/)(routes?|handlers?|controllers?|endpoints?|api)(/|\.)", re.IGNORECASE)

PY_RELATION_CALL = re.compile(r"\.(count|filter|exclude|exists|first|last|aggregate)\s*\(")
# `.get(` is deliberately absent above: `dict.get()`, `os.environ.get()`, and
# config lookups are everywhere inside loops and issue no query. Treating every
# `.get(` as N+1 was the loudest source of false positives. A Django manager
# call is a real query and is matched here instead.
PY_MANAGER_GET = re.compile(r"\.objects\.\s*get\s*\(")
PY_LOOP = re.compile(r"^\s*(for|while)\b")
PY_PREFETCH = re.compile(r"\b(prefetch_related|select_related|joinedload|selectinload)\b")

# ---------------------------------------------------------------------------
# Per-language syntax (§6.1)
#
# A check that declares N languages in `catalog.yaml` must have an entry for
# each of them here, or the detector silently never fires in that language:
# `--check` validates fixture metadata only, and `detect_all` gates on the
# catalog list, so a Rust-shaped regex paired with a python/typescript/go
# declaration is a false negative that looks like a clean review. Every entry
# is exercised by `tests/test_language_coverage.py`.
# ---------------------------------------------------------------------------


# Public function signature: the declaration whose arity is a contract.
PUBLIC_FN = {
    "rust": re.compile(r"^\s*pub(?:\([^)]*\))?\s+(?:async\s+)?(?:unsafe\s+)?fn\s+([A-Za-z_]\w*)"),
    "go": re.compile(r"^func\s+(?:\([^)]*\)\s*)?([A-Z]\w*)\s*\("),
    "python": re.compile(r"^def\s+([A-Za-z_]\w*)\s*\("),
    "typescript": re.compile(
        r"^\s*export\s+(?:async\s+)?function\s+([A-Za-z_]\w*)|"
        r"^\s*export\s+const\s+([A-Za-z_]\w*)\s*(?::[^=]+)?=\s*(?:async\s*)?(?:function|\()"
    ),
}

# Any function definition, public or not (test-coverage and duplication signals).
ANY_FN = {
    "rust": re.compile(r"^\s*(?:(?:pub|crate)(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?fn\s+([A-Za-z_]\w*)"),
    "go": re.compile(r"^func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)\s*\("),
    "python": re.compile(r"^\s*def\s+([A-Za-z_]\w*)\s*\("),
    "typescript": re.compile(
        r"^\s*(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_]\w*)|"
        r"^\s*(?:export\s+)?const\s+([A-Za-z_]\w*)\s*(?::[^=]+)?=\s*(?:async\s*)?(?:function|\()"
    ),
}

# The condition of a branch statement, captured as `cond`. Unreachable-branch
# detection needs the condition text, not just the fact that a branch opened.
BRANCH_COND = {
    "rust": re.compile(r"^\s*(?:else\s+)?(?:if|while)\s*(?P<cond>.+?)\s*\{\s*$"),
    "go": re.compile(r"^\s*(?:else\s+)?(?:if|for)\s*(?P<cond>.+?)\s*\{\s*$"),
    "typescript": re.compile(r"^\s*(?:else\s+)?(?:if|while)\s*\((?P<cond>.+?)\)\s*\{\s*$"),
    "python": re.compile(r"^\s*(?:el)?if\s+(?P<cond>.+?)\s*:\s*$"),
}

# The statement that ends a block, per language. Python is indentation-based and
# is handled by `_block_extent`, which needs the line map, not a regex.
BLOCK_END = {
    "rust": re.compile(r"^\s*\}\s*;?\s*$"),
    "go": re.compile(r"^\s*\}\s*$"),
    "typescript": re.compile(r"^\s*\}\s*;?\s*$"),
    "python": None,
}

# Blocking calls: a synchronous API that stalls an async executor/thread.
BLOCKING_CALLS = {
    "rust": RUST_BLOCKING_CALLS,
    "python": _c(
        r"\btime\.sleep\s*\(",
        r"\brequests\.(?:get|post|put|patch|delete|head)\s*\(",
        r"\burllib\.request\b",
        r"\bsubprocess\.(?:run|call|check_output|check_call|Popen)\s*\(",
        r"\bos\.(?:remove|rename|mkdir|system|walk)\s*\(",
        r"\bshutil\.rmtree\s*\(",
        r"\bopen\s*\(",
    ),
    "typescript": _c(
        r"\bfs\.(?:readFileSync|writeFileSync|appendFileSync|rmSync|unlinkSync|mkdirSync|readdirSync|statSync|existsSync)\s*\(",
        r"\b(?:readFileSync|writeFileSync|appendFileSync|rmSync|unlinkSync|mkdirSync|readdirSync|statSync)\s*\(",
        r"\bchild_process\.(?:execSync|spawnSync|forkSync)\s*\(",
        r"\b(?:execSync|spawnSync|sleepSync)\s*\(",
    ),
    "go": _c(
        r"\btime\.Sleep\s*\(",
        r"\bos\.(?:ReadFile|WriteFile|Remove|Open)\s*\(",
        r"\bioutil\.ReadAll\s*\(",
    ),
}

# How a function in this language is known to be asynchronous.
ASYNC_MARKER = {
    "rust": re.compile(r"\basync\s+fn\b"),
    "python": re.compile(r"\basync\s+def\b"),
    "typescript": re.compile(r"\basync\s+(?:function\b|[A-Za-z_$][\w$]*\s*\()|\basync\s+\([^)]*\)\s*=>"),
    "go": re.compile(r"\bgo\s+[A-Za-z_]\w*\s*\(|\bfunc\s*\(\)\s*\{"),
}

# Out-of-bound index or slice end computed one past the limit (§6.1 CR-BND-001).
# Language semantics decide which form is the defect: Rust ranges and Go
# slices panic past the end, so `[a:b+1]` is the bug; Python and TypeScript
# clamp a slice, so the bug is the *index* form and the loop bound.
OFF_BY_ONE = {
    "rust": (_c(r"\[[^\[\]]*\.\.[^\[\]]*[+\-]\s*1\b", r"\.\.=?\s*[^\)]*[+\-]\s*1\b", r"\bin\s+0\.\.=[^\)]*\.len\s*\(\)"),),
    "go": (_c(r"\[[^\[\]]*:[^\[\]]*[+\-]\s*1\b", r"\[[^\[\]]+\s*[+\-]\s*1\]", r"<=\s*len\s*\("),),
    "python": (_c(r"\[[^\[\]:]+\s*[+\-]\s*1\]", r"range\s*\(\s*len\s*\([^)]*\)\s*[+\-]\s*1"),),
    "typescript": (_c(r"\[[^\[\]]+\s*[+\-]\s*1\]", r"<=\s*[A-Za-z_$][\w$.]*\.length\b"),),
}

# Operators that already bound the value, so the hit is not a defect.
BOUND_GUARDS = {
    "rust": _c(r"\.min\s*\(", r"\.clamp\s*\(", r"saturating_", r"checked_", r"\.get\s*\("),
    "go": _c(r"\bmin\s*\(", r"\bmax\s*\(", r"if\s+\w+\s*>=\s*len\s*\("),
    "python": _c(r"\bmin\s*\(", r"\bmax\s*\(", r"\btry\b", r"\bif\s+\w+\s*<\s*len\s*\("),
    "typescript": _c(r"\bMath\.min\s*\(", r"\bMath\.max\s*\(", r"\?\."),
}

# An async-aware equivalent means the code already offloaded the work.
ASYNC_EQUIVALENT = {
    "rust": _c(r"\btokio::", r"\basync_std::", r"\bblocking::", r"spawn_blocking"),
    "python": _c(r"run_in_executor", r"to_thread", r"asyncio\.create_subprocess", r"aiohttp", r"httpx\.AsyncClient"),
    "typescript": _c(r"\bfs\/promises\b", r"fs\.promises", r"\bawait\b"),
    "go": _c(r"\bgo func"),
}

# A loop header, per language. Python is handled by `_enclosing_loop` using
# indentation; the brace languages use `_block_extent` to find the body.
LOOP_HEADER = {
    "rust": re.compile(r"^\s*(?:for|while|loop)\b"),
    "go": re.compile(r"^\s*for\b"),
    "typescript": re.compile(r"^\s*(?:for|while)\b"),
}

# A call that issues a database query, RPC, filesystem access, or network
# request -- the operations CR-PRF-001 counts. Each entry is deliberately
# narrow: a bare `.find(` is absent from TypeScript because `Array.find` is a
# pure in-memory lookup, and `.get(` is absent everywhere for the same reason.
QUERY_CALL = {
    "go": _c(
        r"\.Query\s*\(",
        r"\.QueryRow\s*\(",
        r"\.QueryContext\s*\(",
        r"\.Exec\s*\(",
        r"\bhttp\.(?:Get|Post|Put|Patch|Delete|Do)\s*\(",
        r"\bos\.(?:ReadFile|WriteFile|Open)\s*\(",
        r"\bioutil\.ReadFile\s*\(",
    ),
    "typescript": _c(
        r"\.findOne\s*\(",
        r"\.findMany\s*\(",
        r"\.findUnique\s*\(",
        r"\.findFirst\s*\(",
        r"\.findById\s*\(",
        r"\.query\s*\(",
        r"\.execute\s*\(",
        r"\bfetch\s*\(",
        r"\baxios\.(?:get|post|put|patch|delete)\s*\(",
        r"\bfs\.(?:readFile|writeFile|readFileSync|writeFileSync)\s*\(",
    ),
    "rust": _c(
        r"\.fetch_one\s*\(",
        r"\.fetch_all\s*\(",
        r"\.fetch_optional\s*\(",
        r"\.query\s*\(",
        r"\.execute\s*\(",
        r"\breqwest::",
        r"\bstd::fs::",
    ),
}


DEFAULT_LANGUAGE = "rust"


def _language(record: dict[str, Any]) -> str:
    """The language a record is written in, defaulting to the check's primary."""
    return language_for_path(record.get("path", "")) or DEFAULT_LANGUAGE


def _table(table: dict[str, Any], language: str) -> Any:
    """Look a language's syntax up, falling back to Rust.

    The fallback is deliberately Rust rather than "match every language": an
    unported language must produce no hits, not Rust-shaped hits. Falling back
    keeps existing Rust fixtures working while `tests/test_language_coverage.py`
    pins down exactly which pairs are ported.
    """
    return table.get(language, table[DEFAULT_LANGUAGE])


def _public_fn(language: str) -> re.Pattern | None:
    return PUBLIC_FN.get(language)


def _any_fn(language: str) -> re.Pattern | None:
    return ANY_FN.get(language)


def _match_name(pattern: re.Pattern | None, text: str) -> str | None:
    """The declared name from a signature line (first non-None group)."""
    if pattern is None:
        return None
    match = pattern.match(text)
    if not match:
        return None
    return next((group for group in match.groups() if group), None)


def _is_public(language: str, name: str) -> bool:
    """Whether a declared name is part of this language's public surface."""
    if language == "go":
        return name[:1].isupper()
    if language == "python":
        return not name.startswith("_")
    return True


def _block_extent(lines: dict[int, str], start_line: int, language: str) -> int:
    """The last line of the block opened on `start_line`.

    Brace languages count delimiters; Python's block ends where the
    indentation returns to the statement's own level.
    """
    start_text = lines.get(start_line, "")
    base_indent = len(start_text) - len(start_text.lstrip())
    if language == "python":
        end = start_line
        for number in sorted(lines):
            if number <= start_line:
                continue
            text = lines[number]
            if not text.strip() or text.lstrip().startswith("#"):
                continue
            indent = len(text) - len(text.lstrip())
            if indent <= base_indent:
                break
            end = number
        return end
    depth = 0
    opened = False
    for number in sorted(lines):
        if number < start_line:
            continue
        if number > start_line + 200:
            break
        text = lines[number]
        depth += text.count("{") - text.count("}")
        if "{" in text:
            opened = True
        if opened and depth <= 0:
            return number
    return start_line


def _returns_type(language: str, text: str) -> bool:
    if language == "python":
        return bool(re.search(r"->\s*[^:]+:", text))
    if language == "typescript":
        return bool(re.search(r"\)\s*:\s*[A-Za-z_<[(]", text))
    if language == "go":
        return bool(re.search(r"\)\s*\(?\s*[A-Za-z_*[\]]", text))
    return "->" in text

# Guards that make an unwrap safe: an explicit match on the same binding.
GUARD_PATTERNS = (
    re.compile(r"\blet\s+Some\s*\("),
    re.compile(r"\bif\s+let\s+Some\s*\("),
    re.compile(r"\bif\s+let\s+Ok\s*\("),
    re.compile(r"\bmatch\s+\w"),
    re.compile(r"\.ok_or\b"),
    re.compile(r"\.ok\(\)"),
    re.compile(r"\.unwrap_or\b"),
    re.compile(r"\blet\s+Ok\s*\("),
)


@dataclass
class DetectContext:
    """Everything a detector may read. Read-only by construction."""

    repo: Path | None
    base_sha: str | None
    head_sha: str | None
    files: list[dict[str, Any]] = field(default_factory=list)
    conventions: dict[str, Any] = field(default_factory=dict)
    history: dict[str, Any] = field(default_factory=dict)
    staged: bool = False
    _text_cache: dict[tuple[str, str], str | None] = field(default_factory=dict)

    def file_text(self, path: str, side: str) -> str | None:
        """Full file content at the given side, or None when unavailable."""
        key = (path, side)
        if key in self._text_cache:
            return self._text_cache[key]
        content: str | None = None
        if self.repo is not None:
            if side == "RIGHT":
                if self.staged:
                    proc = git(["show", f":{path}"], self.repo, timeout=60)
                    if proc.returncode == 0:
                        content = proc.stdout
                if content is None and self.head_sha and set(self.head_sha) != {"0"}:
                    proc = git(["show", f"{self.head_sha}:{path}"], self.repo, timeout=60)
                    if proc.returncode == 0:
                        content = proc.stdout
                if content is None:
                    disk = self.repo / path
                    if disk.exists():
                        try:
                            content = disk.read_text(encoding="utf-8")
                        except OSError:
                            content = None
            elif self.base_sha and set(self.base_sha) != {"0"}:
                proc = git(["show", f"{self.base_sha}:{path}"], self.repo, timeout=60)
                if proc.returncode == 0:
                    content = proc.stdout
        self._text_cache[key] = content
        return content

    def lines(self, record: dict[str, Any], side: str) -> dict[int, str]:
        """Line number -> text for the given side of one file record."""
        path = record.get("path", "")
        text = self.file_text(path, side)
        if text is not None:
            body = text.replace("\r\n", "\n").split("\n")
            return {index + 1: line for index, line in enumerate(body)}
        sparse: dict[int, str] = {}
        for hunk in record.get("hunks", []):
            for line in hunk.get("lines", []):
                key = "new_line" if side == "RIGHT" else "old_line"
                number = line.get(key)
                if number:
                    sparse[int(number)] = line.get("text", "")
        return sparse

    def section(self, record: dict[str, Any], hunk: dict[str, Any]) -> str:
        return hunk.get("section", "") or ""


# ---------------------------------------------------------------------------
# Detector helpers
# ---------------------------------------------------------------------------


@dataclass
class Hit:
    """One detected construct."""

    line: int
    line_end: int
    quote: str
    side: str = "RIGHT"
    extra: dict[str, Any] = field(default_factory=dict)


def _hunks(record: dict[str, Any]) -> list[dict[str, Any]]:
    return record.get("hunks", [])


def _added(record: dict[str, Any]) -> list[tuple[int, str, dict[str, Any]]]:
    out: list[tuple[int, str, dict[str, Any]]] = []
    for hunk in _hunks(record):
        for line in hunk.get("lines", []):
            if line.get("type") == "added" and line.get("new_line"):
                out.append((int(line["new_line"]), line.get("text", ""), hunk))
    return out


def _removed(record: dict[str, Any]) -> list[tuple[int, str, dict[str, Any]]]:
    out: list[tuple[int, str, dict[str, Any]]] = []
    for hunk in _hunks(record):
        for line in hunk.get("lines", []):
            if line.get("type") == "removed" and line.get("old_line"):
                out.append((int(line["old_line"]), line.get("text", ""), hunk))
    return out


def _quote_for(record: dict[str, Any], side: str, start: int, end: int) -> str:
    """The cited lines as they appear on the given side."""
    key = "new_line" if side == "RIGHT" else "old_line"
    picked: list[str] = []
    for hunk in _hunks(record):
        for line in hunk.get("lines", []):
            number = line.get(key)
            if number and start <= int(number) <= end:
                picked.append(line.get("text", ""))
    return "\n".join(picked)


def _preceding(ctx: DetectContext, record: dict[str, Any], side: str, line: int, window: int = 40) -> list[str]:
    """Up to `window` lines of context immediately before `line`."""
    lines = ctx.lines(record, side)
    return [lines[number] for number in range(max(1, line - window), line) if number in lines]


def _following(ctx: DetectContext, record: dict[str, Any], side: str, line: int, window: int = 40) -> list[str]:
    lines = ctx.lines(record, side)
    return [
        lines[number]
        for number in range(line + 1, line + 1 + window)
        if number in lines
    ]


def _guarded(before: list[str]) -> bool:
    """True when the surrounding code already handles the absent case."""
    return any(pattern.search(line) for pattern in GUARD_PATTERNS for line in before)


def _lookup_source(
    ctx: DetectContext, record: dict[str, Any], side: str, receiver: str, line: int
) -> str:
    """Find where `receiver` was bound, and report its right-hand side."""
    before = _preceding(ctx, record, side, line)
    for text in reversed(before):
        match = re.search(rf"\blet\s+(?:mut\s+)?{re.escape(receiver)}\b\s*=\s*(.+?);?\s*$", text)
        if match:
            return match.group(1)
    return ""


def _is_lookup(expression: str) -> bool:
    return bool(LOOKUP_CALL.search(expression))


def _unwrap_target(text: str) -> str | None:
    """The expression an `.unwrap()`/`.expect()` is applied to."""
    match = UNWRAP_CALL.search(text)
    if not match:
        return None
    start = match.start()
    prefix = text[:start].rstrip()
    if not prefix:
        return None
    # Walk backwards over a balanced expression.
    depth = 0
    index = len(prefix) - 1
    while index >= 0:
        char = prefix[index]
        if char in ")]}":
            depth += 1
        elif char in "([{":
            if depth == 0:
                break
            depth -= 1
        elif depth == 0 and (char.isalnum() or char in "._"):
            pass
        elif depth == 0:
            break
        index -= 1
    return prefix[index + 1 :].strip()


def _request_like(ctx: DetectContext, record: dict[str, Any], hunk: dict[str, Any]) -> bool:
    section = ctx.section(record, hunk)
    if REQUEST_PATH.search(section):
        return True
    path = record.get("path", "")
    if HANDLER_PATH.search(path):
        return True
    for text in _preceding(ctx, record, "RIGHT", hunk.get("new_start", 1), window=80):
        if REQUEST_PATH.search(text):
            return True
    return False


def _looks_numeric(expression: str) -> bool:
    return bool(re.search(r"\b(u8|u16|u32|u64|u128|usize|i8|i16|i32|i64|i128|isize|f32|f64)\b", expression))


# ---------------------------------------------------------------------------
# Detectors
# ---------------------------------------------------------------------------

Detector = Callable[[DetectContext, dict[str, Any]], list[Hit]]


def _grep_hits(repo: Path, rev: str, needle: str) -> list[tuple[str, int]]:
    """(path, line) for every occurrence of `needle` in `rev`.

    `git grep <rev>` prints "<sha>:<path>:<line>:<text>".
    """
    proc = git(["grep", "-n", "--fixed-strings", needle, rev, "--"], repo, timeout=120)
    if proc.returncode != 0:
        return []
    out: list[tuple[str, int]] = []
    for entry in proc.stdout.split("\n"):
        if not entry.strip():
            continue
        parts = entry.split(":", 3)
        if len(parts) < 3:
            continue
        try:
            number = int(parts[2])
        except ValueError:
            continue
        out.append((parts[1], number))
    return out


def _det_cor_001(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """Unchecked Option/Result dereference on a newly added path."""
    hits: list[Hit] = []
    if record.get("path", "").endswith((".rs", ".go")):
        if record.get("classification") == "test":
            return hits
    for line, text, hunk in _added(record):
        if not UNWRAP_CALL.search(text):
            continue
        target = _unwrap_target(text)
        if not target:
            continue
        if _request_like(ctx, record, hunk):
            # CR-ERR-002 owns panics on request paths.
            continue
        source = target if _is_lookup(target) else ""
        if not source:
            source = _lookup_source(ctx, record, "RIGHT", target.split(".")[-1], line)
        if not _is_lookup(source):
            continue
        before = _preceding(ctx, record, "RIGHT", line)
        if _guarded(before):
            continue
        hits.append(
            Hit(
                line=line,
                line_end=line,
                quote=_quote_for(record, "RIGHT", line, line),
                extra={"source": source.strip(), "target": target},
            )
        )
    return hits


def _det_cor_002(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """A public symbol the diff removes while the repository still calls it."""
    hits: list[Hit] = []
    if ctx.repo is None or not ctx.base_sha:
        return hits
    for line, text, hunk in _removed(record):
        match = PUB_FN.match(text)
        if not match:
            continue
        name = match.group(1)
        for other_path, other_line in _grep_hits(ctx.repo, ctx.base_sha, name):
            if other_path == record.get("path") and other_line == line:
                continue
            hits.append(
                Hit(
                    line=line,
                    line_end=line,
                    quote=_quote_for(record, "LEFT", line, line),
                    side="LEFT",
                    extra={"caller": f"{other_path}:{other_line}", "symbol": name},
                )
            )
            break
    return hits


def _det_cor_003(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """A validation guard the diff deletes."""
    hits: list[Hit] = []
    removed = _removed(record)
    added_text = "\n".join(text for _line, text, _hunk in _added(record))
    index = 0
    while index < len(removed):
        line, text, hunk = removed[index]
        if re.match(r"^\s*if\s+.+\{\s*$", text):
            body: list[str] = []
            cursor = index + 1
            depth = text.count("{") - text.count("}")
            while cursor < len(removed) and depth > 0:
                body.append(removed[cursor][1])
                depth += removed[cursor][1].count("{") - removed[cursor][1].count("}")
                cursor += 1
            joined = "\n".join(body)
            if re.search(r"\breturn\s+(Err|None|Some|False)\b|bail!|raise\b", joined):
                condition = text.strip()
                if condition not in added_text and not re.search(
                    re.escape(re.sub(r"^if\s+", "", condition).rstrip("{")) + r"\s*\{", added_text
                ):
                    hits.append(
                        Hit(
                            line=line,
                            line_end=line,
                            quote=_quote_for(record, "LEFT", line, line),
                            side="LEFT",
                            extra={"guard": condition},
                        )
                    )
            index = cursor
            continue
        index += 1
    return hits


def _det_bnd_001(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """A slice, index, or loop bound computed one past the limit."""
    hits: list[Hit] = []
    language = _language(record)
    patterns = _table(OFF_BY_ONE, language)
    guards = _table(BOUND_GUARDS, language)
    for line, text, hunk in _added(record):
        matched = False
        for pattern in patterns:
            if pattern is None:
                continue
            if pattern.search(text):
                matched = True
                break
        if not matched:
            continue
        before = _preceding(ctx, record, "RIGHT", line)
        window = "\n".join(before[-12:]) + "\n" + text
        if guards.search(window):
            continue
        hits.append(
            Hit(
                line=line,
                line_end=line,
                quote=_quote_for(record, "RIGHT", line, line),
                extra={"bound": text.strip()},
            )
        )
    return hits


def _det_bnd_002(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """Arithmetic on a possibly-extreme integer without a checked operator."""
    hits: list[Hit] = []
    if not record.get("path", "").endswith((".rs", ".go")):
        return hits
    if record.get("classification") == "test":
        return hits
    safe = re.compile(r"checked_|wrapping_|saturating_|overflowing_|try_into|\.min\(|\.max\(")
    for line, text, hunk in _added(record):
        if safe.search(text):
            continue
        match = re.search(
            r"([A-Za-z_][A-Za-z0-9_.]*)\s*([+\-*])\s*([A-Za-z0-9_]+)\b", text
        )
        if not match:
            continue
        left, operator, right = match.group(1), match.group(2), match.group(3)
        if right in {"1", "2"}:
            # `x + 1` is only noteworthy when x is the value that can overflow.
            pass
        before = _preceding(ctx, record, "RIGHT", line, window=80)
        signature = "\n".join(before)
        source = _lookup_source(ctx, record, "RIGHT", left.split(".")[-1], line)
        if not _looks_numeric(signature + source):
            continue
        if not re.search(rf"\b{re.escape(left.split('.')[-1])}\b", signature + source):
            continue
        hits.append(
            Hit(
                line=line,
                line_end=line,
                quote=_quote_for(record, "RIGHT", line, line),
                extra={"operand": left, "operator": operator},
            )
        )
    return hits


def _det_con_001(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """A read-modify-write split across two separate lock acquisitions."""
    hits: list[Hit] = []
    added = _added(record)
    for index, (line, text, hunk) in enumerate(added):
        read = re.search(r"\blet\s+(?:mut\s+)?([A-Za-z_][A-Za-z0-9_]*)\b\s*=\s*([^;]*\.lock\(\)[^;]*);", text)
        if not read:
            continue
        variable, expression = read.group(1), read.group(2)
        if not re.search(rf"\.lock\(\)[^;]*=\s*{re.escape(variable)}\b", text):
            pass
        for later_line, later_text, _later_hunk in added[index + 1 :]:
            if ".lock()" not in later_text:
                continue
            if re.search(rf"\.lock\(\)[^;]*=\s*{re.escape(variable)}\b", later_text):
                if expression != later_text.split("=")[-1]:
                    hits.append(
                        Hit(
                            line=line,
                            line_end=later_line,
                            quote=_quote_for(record, "RIGHT", line, later_line),
                            extra={"variable": variable},
                        )
                    )
                break
    return hits


def _det_con_002(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """Interior-mutable state shared across callbacks without synchronisation."""
    hits: list[Hit] = []
    if not record.get("path", "").endswith(".rs"):
        return hits
    for line, text, hunk in _added(record):
        if not re.search(r"\.(set|borrow_mut|get_mut)\s*\(", text):
            continue
        if ATOMIC.search(text):
            continue
        section = ctx.section(record, hunk)
        signature = section or "\n".join(_preceding(ctx, record, "RIGHT", line, window=20))
        if not INTERIOR_MUTABLE.search(signature):
            continue
        if INTERIOR_MUTABLE.search(text) or re.search(r"\bRc\b", text) and "move" not in text:
            pass
        hits.append(
            Hit(
                line=line,
                line_end=line,
                quote=_quote_for(record, "RIGHT", line, line),
                extra={"signature": signature.strip()},
            )
        )
    return hits


def _det_con_003(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """A blocking call inside an async task."""
    hits: list[Hit] = []
    language = _language(record)
    blocking = _table(BLOCKING_CALLS, language)
    async_marker = _table(ASYNC_MARKER, language)
    equivalent = _table(ASYNC_EQUIVALENT, language)
    for line, text, hunk in _added(record):
        if not blocking.search(text):
            continue
        section = ctx.section(record, hunk)
        surrounding = "\n".join(_preceding(ctx, record, "RIGHT", line, window=40))
        if not async_marker.search(section) and not async_marker.search(surrounding):
            continue
        # An explicit offload to a worker thread/pool is the fix, not the bug.
        if equivalent.search(text):
            continue
        hits.append(
            Hit(
                line=line,
                line_end=line,
                quote=_quote_for(record, "RIGHT", line, line),
                extra={"call": text.strip()},
            )
        )
    return hits


def _det_con_004(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """A lock guard held across an await point."""
    hits: list[Hit] = []
    added = _added(record)
    for index, (line, text, hunk) in enumerate(added):
        guard = re.search(r"\blet\s+(?:mut\s+)?([A-Za-z_][A-Za-z0-9_]*)\b\s*=\s*[^;]*\.lock\(\)", text)
        if not guard:
            continue
        variable = guard.group(1)
        for later_line, later_text, _hunk in added[index + 1 :]:
            if ".await" not in later_text:
                continue
            hits.append(
                Hit(
                    line=line,
                    line_end=later_line,
                    quote=_quote_for(record, "RIGHT", line, later_line),
                    extra={"guard": variable},
                )
            )
            break
    return hits


def _det_res_001(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """A spawned child process that is never waited on."""
    hits: list[Hit] = []
    if not record.get("path", "").endswith((".rs", ".go", ".py")):
        return hits
    for line, text, hunk in _added(record):
        if ".spawn()" not in text and ".spawn(" not in text:
            continue
        lines = ctx.lines(record, "RIGHT")
        window = "\n".join(lines[number] for number in sorted(lines) if number >= line)
        if ".wait()" in window or ".wait_with_output(" in window or "waitpid" in window:
            continue
        hits.append(
            Hit(
                line=line,
                line_end=line,
                quote=_quote_for(record, "RIGHT", line, line),
                extra={"call": text.strip()},
            )
        )
    return hits


def _det_res_002(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """A collection that grows without a bound on a producer path."""
    hits: list[Hit] = []
    pattern = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\.push\s*\(")
    for line, text, hunk in _added(record):
        match = pattern.search(text)
        if not match:
            continue
        collection = match.group(1)
        before = _preceding(ctx, record, "RIGHT", line)
        window = "\n".join(before[-12:])
        if re.search(rf"{re.escape(collection)}\.(len|capacity)\s*\(", window) or re.search(
            r"\b(try_push|try_reserve|MAX_|LIMIT_|CAP_)\w*\b", window
        ):
            continue
        hits.append(
            Hit(
                line=line,
                line_end=line,
                quote=_quote_for(record, "RIGHT", line, line),
                extra={"collection": collection},
            )
        )
    return hits


def _det_err_001(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """A failure discarded on a newly added path.

    The catalog declares rust/python/typescript/go for CR-ERR-001, so this
    must recognise each language's way of dropping a fallible result, not
    just Rust's `let _ =`.
    """
    hits: list[Hit] = []
    language = language_for_path(record.get("path", "")) or "rust"

    if language == "python":
        added = _added(record)
        # `try: <call>` with a body-less `except ...: pass` swallows the
        # failure outright. A handler that raises or retries is not a hit.
        for index, (line, text, hunk) in enumerate(added):
            if not re.match(r"^\s*except\b", text):
                continue
            body = ""
            for _line, later_text, _hunk in added[index + 1 :]:
                if re.match(r"^\s*(except|else|finally|try|def|class|@)\b", later_text):
                    break
                if later_text.strip() in {"pass", "continue"}:
                    body = later_text.strip()
                elif later_text.strip():
                    body = later_text.strip()
                    break
            if body not in {"pass", "continue"}:
                continue
            hits.append(
                Hit(
                    line=line,
                    line_end=line,
                    quote=_quote_for(record, "RIGHT", line, line),
                    extra={"expression": text.strip()},
                )
            )
        # `_ = expr(...)` discards a result the way `let _ =` does in Rust.
        for line, text, hunk in added:
            match = re.match(r"^\s*_\s*=\s*(.+?)\s*$", text)
            if not match:
                continue
            expression = match.group(1)
            if not re.search(r"\w\s*\(", expression):
                continue
            hits.append(
                Hit(
                    line=line,
                    line_end=line,
                    quote=_quote_for(record, "RIGHT", line, line),
                    extra={"expression": expression.strip()},
                )
            )
        return hits

    if language == "go":
        for line, text, hunk in _added(record):
            match = re.match(r"^\s*_\s*(?::?=|=)\s*(.+?)\s*$", text)
            if not match:
                continue
            expression = match.group(1)
            if not re.search(r"\w\s*\(", expression):
                continue
            hits.append(
                Hit(
                    line=line,
                    line_end=line,
                    quote=_quote_for(record, "RIGHT", line, line),
                    extra={"expression": expression.strip()},
                )
            )
        return hits

    if language == "typescript":
        # `void foo()` or `foo().catch(() => {})` drops the result explicitly.
        void_re = re.compile(r"^\s*void\s+\w[\w.]*\s*\(")
        empty_catch_re = re.compile(r"^\s*(?:await\s+)?[\w.]+\([^)]*\)\.catch\s*\(\s*\(\s*\)\s*=>\s*\{?\s*\}?\s*\)\s*;?\s*$")
        for line, text, hunk in _added(record):
            if void_re.match(text) or empty_catch_re.match(text):
                hits.append(
                    Hit(
                        line=line,
                        line_end=line,
                        quote=_quote_for(record, "RIGHT", line, line),
                        extra={"expression": text.strip()},
                    )
                )
        return hits

    # rust (declared primary language for this check)
    for line, text, hunk in _added(record):
        match = re.match(r"^\s*let\s+_\s*=\s*(.+?);\s*$", text)
        if not match:
            continue
        expression = match.group(1)
        if ".lock()" in expression or ".unwrap()" in expression:
            continue
        if not re.search(r"\w\s*\(", expression):
            continue
        hits.append(
            Hit(
                line=line,
                line_end=line,
                quote=_quote_for(record, "RIGHT", line, line),
                extra={"expression": expression.strip()},
            )
        )
    return hits


def _det_err_002(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """A panic reachable from a request path."""
    hits: list[Hit] = []
    for line, text, hunk in _added(record):
        if not UNWRAP_CALL.search(text):
            continue
        target = _unwrap_target(text)
        if not target:
            continue
        source = target if _is_lookup(target) else _lookup_source(
            ctx, record, "RIGHT", target.split(".")[-1], line
        )
        if not _is_lookup(source):
            continue
        if not _request_like(ctx, record, hunk):
            continue
        hits.append(
            Hit(
                line=line,
                line_end=line,
                quote=_quote_for(record, "RIGHT", line, line),
                extra={"source": source.strip()},
            )
        )
    return hits


def _det_err_003(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """Two writes with no atomic replacement between them."""
    hits: list[Hit] = []
    writes = [
        (line, text)
        for line, text, _hunk in _added(record)
        if re.search(r"\b(fs::write|File::create|write_all|write!\()", text)
    ]
    if len(writes) < 2:
        return hits
    lines = ctx.lines(record, "RIGHT")
    window = "\n".join(lines[number] for number in sorted(lines))
    if re.search(r"\b(rename|persist|atomic_write|tempfile|NamedTempFile)\b", window):
        return hits
    line, text = writes[0]
    hits.append(
        Hit(
            line=line,
            line_end=line,
            quote=_quote_for(record, "RIGHT", line, line),
            extra={"writes": len(writes)},
        )
    )
    return hits


def _enclosing_loop(lines: dict[int, str], line: int) -> int | None:
    """The line number of the loop whose body contains `line`.

    The loop is often an unchanged context line, so it is found by indentation
    in the whole file rather than in the added lines.
    """
    target = lines.get(line, "")
    indent_of_line = len(target) - len(target.lstrip())
    for number in sorted(lines):
        if number >= line:
            break
        text = lines[number]
        if not PY_LOOP.match(text):
            continue
        indent = len(text) - len(text.lstrip())
        if indent < indent_of_line:
            return number
    return None


def _enclosing_loop_braced(lines: dict[int, str], line: int, language: str) -> int | None:
    """The loop whose brace-delimited body contains `line` (non-Python).

    A loop header is matched in the whole file, then `_block_extent` locates the
    closing brace. `_block_extent` returns the header line itself when it cannot
    find a closing brace, so an unclosed block yields no hit rather than a
    speculative one.
    """
    header = LOOP_HEADER.get(language)
    if header is None:
        return None
    for number in sorted(lines):
        if number > line:
            break
        text = lines[number]
        if not header.match(text):
            continue
        end = _block_extent(lines, number, language)
        if number <= line <= end:
            return number
    return None


def _det_prf_001(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """A query issued once per row of a loop."""
    hits: list[Hit] = []
    language = _language(record)
    lines = ctx.lines(record, "RIGHT")
    if language == "python":
        window = "\n".join(lines[number] for number in sorted(lines))
        if PY_PREFETCH.search(window):
            return hits
        for line, text, _hunk in _added(record):
            if not (PY_RELATION_CALL.search(text) or PY_MANAGER_GET.search(text)):
                continue
            if _enclosing_loop(lines, line) is None:
                continue
            hits.append(
                Hit(
                    line=line,
                    line_end=line,
                    quote=_quote_for(record, "RIGHT", line, line),
                    extra={"call": text.strip()},
                )
            )
        return hits
    query = QUERY_CALL.get(language)
    if query is None:
        return hits
    for line, text, _hunk in _added(record):
        if not query.search(text):
            continue
        if _enclosing_loop_braced(lines, line, language) is None:
            continue
        hits.append(
            Hit(
                line=line,
                line_end=line,
                quote=_quote_for(record, "RIGHT", line, line),
                extra={"call": text.strip()},
            )
        )
    return hits


def _det_prf_002(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """An allocation sized by a value the run cannot bound."""
    hits: list[Hit] = []
    pattern = re.compile(r"(with_capacity|with_capacity_nonzero|reserve)\s*\(\s*([^)]*)\)")
    for line, text, hunk in _added(record):
        match = pattern.search(text)
        if not match:
            continue
        argument = match.group(2).strip()
        if argument.isdigit():
            continue
        before = _preceding(ctx, record, "RIGHT", line)
        window = "\n".join(before[-12:])
        if re.search(r"(>|<|>=|<=)\s*[A-Z_]{2,}\w*\b", window) or re.search(
            r"\bclamp\b|\bmin\s*\(", window
        ):
            continue
        hits.append(
            Hit(
                line=line,
                line_end=line,
                quote=_quote_for(record, "RIGHT", line, line),
                extra={"argument": argument},
            )
        )
    return hits


def _det_api_001(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """An exported signature changed without a compatibility path."""
    hits: list[Hit] = []
    # A helper in a test module is not part of the public contract: changing its
    # signature breaks no external caller.
    if is_test_path(record.get("path", "")):
        return hits
    language = _language(record)
    pattern = _public_fn(language)
    if pattern is None:
        return hits
    removed_sigs: dict[str, str] = {}
    for _line, text, _hunk in _removed(record):
        name = _match_name(pattern, text)
        if name and _is_public(language, name):
            removed_sigs[name] = text
    if not removed_sigs:
        return hits
    for line, text, hunk in _added(record):
        name = _match_name(pattern, text)
        if not name or not _is_public(language, name):
            continue
        if name not in removed_sigs:
            continue
        previous = removed_sigs[name]
        if _signature_shape(language, previous) == _signature_shape(language, text):
            continue
        if re.search(r"deprecated|CHANGELOG|migration|backward|compat", text, re.IGNORECASE):
            continue
        hits.append(
            Hit(
                line=line,
                line_end=line,
                quote=_quote_for(record, "RIGHT", line, line),
                extra={"symbol": name, "previous": previous.strip()},
            )
        )
    return hits


def _signature_shape(language: str, text: str) -> tuple[int, bool]:
    body = text[text.find("(") + 1 : text.rfind(")")] if "(" in text and ")" in text else ""
    params = [item.strip() for item in body.split(",") if item.strip()]
    if language == "python":
        # `self`/`cls` and defaulted parameters are not part of the call
        # contract the way a Rust or Go positional is.
        params = [item for item in params if item not in {"self", "cls"}]
    return len(params), _returns_type(language, text)


def _det_api_002(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """A serialized field renamed without keeping the old name readable."""
    hits: list[Hit] = []
    removed_renames: list[tuple[int, str, str]] = []
    for line, text, _hunk in _removed(record):
        match = SERDE_RENAME.search(text)
        if match:
            removed_renames.append((line, text, match.group(1)))
    if not removed_renames:
        return hits
    added_lines = _added(record)
    added_window = "\n".join(text for _line, text, _hunk in added_lines)
    for line, text, wire_name in removed_renames:
        if "alias" in added_window and wire_name in added_window:
            continue
        following_field = None
        for added_line, added_text, _hunk in added_lines:
            if added_line > line and re.search(r"\bpub\s+[A-Za-z_][A-Za-z0-9_]*\s*:", added_text):
                following_field = added_text
                break
        if following_field and re.search(rf"\balias\s*=\s*\"{re.escape(wire_name)}\"", following_field):
            continue
        hits.append(
            Hit(
                line=line,
                line_end=line,
                quote=_quote_for(record, "LEFT", line, line),
                side="LEFT",
                extra={"wire_name": wire_name},
            )
        )
    return hits


# In-file test markers. A test can live beside the code it exercises -- a Rust
# `#[test]` module, a Python `def test_*`, a Go `func TestX`, a Jest `it()` --
# so the path alone does not identify test code.
TEST_MARKER = {
    "rust": re.compile(r"#\[\s*(?:cfg\s*\(\s*test\s*\)|test)\s*\]"),
    "go": re.compile(r"^func\s+Test[A-Z\w]*\s*\(|^\s*func\s+Test[A-Z]"),
    "python": re.compile(r"^\s*(?:async\s+)?def\s+test[_\w]*\b|^\s*class\s+Test[A-Z]\w*"),
    "typescript": re.compile(r"^\s*(?:it|test|describe)\s*\("),
}


def _is_test_code(ctx: DetectContext, path: str, line: int) -> bool:
    """True when a line sits inside a test module or a test file."""
    if is_test_path(path):
        return True
    marker = TEST_MARKER.get(language_for_path(path) or "rust")
    if marker is None:
        return False
    content = ctx.file_text(path, "RIGHT")
    if content is None:
        return False
    body = content.replace("\r\n", "\n").split("\n")
    for number in range(min(line, len(body)), 0, -1):
        if marker.search(body[number - 1]):
            return True
    return False


def _det_tst_001(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """New public behaviour with no test that exercises it."""
    hits: list[Hit] = []
    if ctx.repo is None:
        return hits
    if record.get("classification") == "test":
        return hits
    path = record.get("path", "")
    language = _language(record)
    pattern = _public_fn(language) or _any_fn(language)
    if pattern is None:
        return hits
    for line, text, hunk in _added(record):
        name = _match_name(pattern, text)
        if not name:
            continue
        if language == "python" and not _is_public(language, name):
            continue
        if _is_test_code(ctx, path, line):
            # A function defined in a test module is test code, not new
            # behaviour that needs its own test.
            continue
        covered = False
        for other_path, number in _grep_hits(ctx.repo, ctx.head_sha or "", name):
            if _is_test_code(ctx, other_path, number):
                covered = True
                break
        if covered:
            continue
        hits.append(
            Hit(
                line=line,
                line_end=line,
                quote=_quote_for(record, "RIGHT", line, line),
                extra={"symbol": name},
            )
        )
    return hits


def _det_tst_002(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """An assertion that cannot fail."""
    hits: list[Hit] = []
    for line, text, hunk in _added(record):
        if not ASSERT_CALL.search(text):
            continue
        if re.search(r"is_ok\s*\(\s*\)[\s\S]*\|\|[\s\S]*is_err\s*\(\s*\)", text) or re.search(
            r"is_err\s*\(\s*\)[\s\S]*\|\|[\s\S]*is_ok\s*\(\s*\)", text
        ):
            hits.append(
                Hit(
                    line=line,
                    line_end=line,
                    quote=_quote_for(record, "RIGHT", line, line),
                    extra={"assertion": text.strip()},
                )
            )
            continue
        if re.search(r"assert!\s*\(\s*true\s*\)", text):
            hits.append(
                Hit(
                    line=line,
                    line_end=line,
                    quote=_quote_for(record, "RIGHT", line, line),
                    extra={"assertion": text.strip()},
                )
            )
    return hits


def _det_tst_003(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """A test assertion the diff removes without replacing it."""
    hits: list[Hit] = []
    if record.get("classification") != "test":
        return hits
    removed_asserts = [
        (line, text) for line, text, _hunk in _removed(record) if TEST_ASSERT.search(text)
    ]
    if not removed_asserts:
        return hits
    added_asserts = [
        (line, text) for line, text, _hunk in _added(record) if TEST_ASSERT.search(text)
    ]
    if added_asserts:
        return hits
    line, text = removed_asserts[0]
    hits.append(
        Hit(
            line=line,
            line_end=removed_asserts[-1][0],
            quote=_quote_for(record, "LEFT", line, removed_asserts[-1][0]),
            side="LEFT",
            extra={"removed": len(removed_asserts)},
        )
    )
    return hits


def _det_mnt_001(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """A branch the earlier code already made unreachable."""
    hits: list[Hit] = []
    language = _language(record)
    branch = _table(BRANCH_COND, language)
    if branch is None:
        return hits
    lines = ctx.lines(record, "RIGHT")
    added_numbers = {line for line, _text, _hunk in _added(record)}
    for line, text, hunk in _added(record):
        match = branch.match(text)
        if not match:
            continue
        condition = match.group("cond").strip()
        earlier = [
            (number, lines[number])
            for number in sorted(lines)
            if number < line and number not in added_numbers
        ]
        for index, (_number, earlier_text) in enumerate(earlier):
            # Compare conditions between two branch statements only. A bare
            # substring test matched unrelated lines (`if b:` against the
            # signature `def f(a, b):`), which is how a correct diff got
            # reported as unreachable code.
            earlier_match = branch.match(earlier_text)
            if earlier_match is None or earlier_match.group("cond").strip() != condition:
                continue
            body = "\n".join(t for _n, t in earlier[index + 1 : index + 12])
            if not re.search(r"\b(return|break|continue|raise|panic!)\b", body):
                continue
            end = _block_extent(lines, line, language)
            hits.append(
                Hit(
                    line=line,
                    line_end=end,
                    quote=_quote_for(record, "RIGHT", line, end),
                    extra={"condition": condition},
                )
            )
            break
    return hits


STOPWORD_TOKENS = {
    "get", "set", "new", "make", "build", "create", "parse", "read", "write",
    "do", "run", "from", "to", "for", "of", "and", "is", "in", "on", "with",
    "the", "a", "an", "into", "out", "up", "down", "load", "save", "add",
}


def _name_tokens(name: str) -> set[str]:
    """Significant words in an identifier, for comparing two names."""
    return {
        token
        for token in re.split(r"[^A-Za-z0-9]+", name.replace("_", " ").lower())
        if token and token not in STOPWORD_TOKENS
    }


def _det_mnt_002(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """A new helper that forwards to an existing one under the same name.

    The signal is a trivial wrapper around a function that already existed and
    whose name shares a significant word with the new one, so both describe
    the same operation. A wrapper with an unrelated name is a different
    operation and is not reported.
    """
    hits: list[Hit] = []
    lines = ctx.lines(record, "RIGHT")
    added_numbers = {line for line, _text, _hunk in _added(record)}
    known: set[str] = set()
    for number, text in sorted(lines.items()):
        if number in added_numbers:
            continue
        match = FN_SIG.match(text)
        if match:
            known.add(match.group(1))
    # The hunk heading names the enclosing function of the changed region. It
    # is part of the diff and proves that function already existed.
    for hunk in _hunks(record):
        match = FN_SIG.match(ctx.section(record, hunk))
        if match:
            known.add(match.group(1))
    if not known:
        return hits
    added = _added(record)
    for line, text, hunk in added:
        match = FN_SIG.match(text)
        if not match:
            continue
        name = match.group(1)
        body: list[str] = []
        for added_line, added_text, _hunk in added:
            if added_line > line:
                body.append(added_text.strip())
            if added_text.strip() == "}":
                break
        inner = "\n".join(body)
        call = re.search(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*\(", inner)
        if not call:
            continue
        callee = call.group(1)
        if callee == name or callee not in known:
            continue
        if not (_name_tokens(name) & _name_tokens(callee)):
            continue
        hits.append(
            Hit(
                line=line,
                line_end=line,
                quote=_quote_for(record, "RIGHT", line, line),
                extra={"duplicate_of": callee},
            )
        )
    return hits


def _det_mnt_003(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """An abstraction with a single implementation and a single caller."""
    hits: list[Hit] = []
    if ctx.repo is None or not ctx.head_sha:
        return hits
    for line, text, hunk in _added(record):
        match = re.match(r"^\s*pub\s+trait\s+([A-Za-z_][A-Za-z0-9_]*)", text)
        if not match:
            continue
        name = match.group(1)
        implementations = 0
        for other_path, _number in _grep_hits(ctx.repo, ctx.head_sha, f"impl {name}"):
            implementations += 1
        callers = [
            other_path
            for other_path, _number in _grep_hits(ctx.repo, ctx.head_sha, name)
            if other_path != record.get("path")
        ]
        if implementations == 1 and len(set(callers)) <= 1:
            hits.append(
                Hit(
                    line=line,
                    line_end=line,
                    quote=_quote_for(record, "RIGHT", line, line),
                    extra={"symbol": name},
                )
            )
    return hits


def _det_cmp_001(ctx: DetectContext, record: dict[str, Any]) -> list[Hit]:
    """A changed line that breaks a quoted convention rule."""
    hits: list[Hit] = []
    rules = ctx.conventions.get("rules", []) if ctx.conventions else []
    banned: list[tuple[dict[str, Any], str]] = []
    for rule in rules:
        text = str(rule.get("text", ""))
        for token in ("unwrap", "expect", "panic", "unimplemented", "todo", "println", "dbg"):
            pattern = rf"\b{re.escape(token)}\b"
            if not re.search(pattern, text, re.IGNORECASE):
                continue
            # A rule that prohibits the construct; a rule that merely mentions
            # it in passing does not ban it.
            if re.search(
                rf"(?:no|never|avoid|do not|don'?t|must not|forbid\w*|ban\w*)[^.]*\b{re.escape(token)}\b",
                text,
                re.IGNORECASE,
            ):
                banned.append((rule, token))
    if not banned:
        return hits
    for line, text, hunk in _added(record):
        for rule, token in banned:
            if not re.search(rf"\b{re.escape(token)}\b", text):
                continue
            scope = rule.get("scope", "")
            if scope and not path_matches_any(record.get("path", ""), [scope]):
                continue
            hits.append(
                Hit(
                    line=line,
                    line_end=line,
                    quote=_quote_for(record, "RIGHT", line, line),
                    extra={
                        "rule": rule,
                        "token": token,
                    },
                )
            )
            break
    return hits


DETECTORS: dict[str, Detector] = {
    "CR-COR-001": _det_cor_001,
    "CR-COR-002": _det_cor_002,
    "CR-COR-003": _det_cor_003,
    "CR-BND-001": _det_bnd_001,
    "CR-BND-002": _det_bnd_002,
    "CR-CON-001": _det_con_001,
    "CR-CON-002": _det_con_002,
    "CR-CON-003": _det_con_003,
    "CR-CON-004": _det_con_004,
    "CR-RES-001": _det_res_001,
    "CR-RES-002": _det_res_002,
    "CR-ERR-001": _det_err_001,
    "CR-ERR-002": _det_err_002,
    "CR-ERR-003": _det_err_003,
    "CR-PRF-001": _det_prf_001,
    "CR-PRF-002": _det_prf_002,
    "CR-API-001": _det_api_001,
    "CR-API-002": _det_api_002,
    "CR-TST-001": _det_tst_001,
    "CR-TST-002": _det_tst_002,
    "CR-TST-003": _det_tst_003,
    "CR-CMP-001": _det_cmp_001,
    "CR-MNT-001": _det_mnt_001,
    "CR-MNT-002": _det_mnt_002,
    "CR-MNT-003": _det_mnt_003,
}


# ---------------------------------------------------------------------------
# Rendering to candidates
# ---------------------------------------------------------------------------

TEMPLATES: dict[str, dict[str, str]] = {
    "CR-COR-001": {
        "title": "Unchecked Option dereference on a new path",
        "explanation": "The diff adds `.unwrap()`/`.expect()` on a value that a lookup can leave absent, and no guard handles that case in the same scope.",
        "trigger": "The lookup returns None for an id that is absent, so `.unwrap()` panics on the new path.",
        "impact": "The process panics instead of returning a missing-item error, taking down whatever request or task reached this line.",
        "fix": "Handle the absent case explicitly: return early on None, or use `ok_or`/`ok_or_else` and propagate the error.",
    },
    "CR-COR-002": {
        "title": "Dangling reference to a removed symbol",
        "explanation": "The diff removes a public symbol while another file in the same revision still calls it.",
        "trigger": "The remaining caller reaches the removed declaration and fails to compile.",
        "impact": "The build breaks for every consumer of the module, not only for the caller the diff touched.",
        "fix": "Update the remaining references, or keep the old name as a deprecated delegating wrapper.",
    },
    "CR-COR-003": {
        "title": "Lost validation after a removed guard",
        "explanation": "The diff deletes an early-return validation, so the value it rejected now flows into the code below.",
        "trigger": "A caller passes the value the guard used to reject and it reaches the unguarded call.",
        "impact": "The call proceeds with an invalid value and fails later, far from the actual cause.",
        "fix": "Restore the validation, or add an equivalent check with a typed error at the call site.",
    },
    "CR-BND-001": {
        "title": "Off-by-one slice or loop boundary",
        "explanation": "The diff computes an index or range end one past the bound it reads with.",
        "trigger": "A request for the full number of items computes an end index one beyond the collection.",
        "impact": "Rust and Go abort on the out-of-range access; Python raises IndexError; JavaScript and TypeScript quietly yield undefined, which is worse because the failure surfaces later as corrupt data.",
        "fix": "Bound the index explicitly (`min`/`max` or the language's clamp) so it can never exceed the collection length.",
    },
    "CR-BND-002": {
        "title": "Unchecked arithmetic overflow on new code",
        "explanation": "The diff performs plain arithmetic on a value that can reach the type's extreme, with no checked operator.",
        "trigger": "A caller supplies the maximum representable value and the addition overflows.",
        "impact": "In a debug build the process panics; in a release build the value wraps and corrupts later arithmetic.",
        "fix": "Use `checked_add`/`saturating_add` (or the equivalent in the target language) and decide what the exhausted case should do.",
    },
    "CR-CON-001": {
        "title": "Lost update across two lock acquisitions",
        "explanation": "The diff reads a shared value, releases the lock, and takes it again to write the incremented value back.",
        "trigger": "Two writers interleave between the read and the write, so the second overwrites the first's increment.",
        "impact": "Counters drift and the final value loses updates that the code appears to have recorded.",
        "fix": "Hold one lock across the whole read-modify-write, or use an atomic counter for the increment.",
    },
    "CR-CON-002": {
        "title": "Shared mutable state without synchronization",
        "explanation": "The diff mutates interior-mutable state that is captured by more than one callback.",
        "trigger": "Two callbacks run concurrently and both read the same counter before either writes it.",
        "impact": "Updates are lost, and the count diverges from the number of events actually delivered.",
        "fix": "Use an atomic type (`Arc<AtomicU32>`) for shared mutable state, or confine the state to one thread.",
    },
    "CR-CON-003": {
        "title": "Blocking call inside an async task",
        "explanation": "The diff calls a blocking API from inside an async task.",
        "trigger": "A slow disk or network stalls the executor thread that is running the task.",
        "impact": "Every other task scheduled on that worker is blocked behind the slow call.",
        "fix": "Use the async equivalent (`tokio::fs`, `aiofiles`/`asyncio.to_thread`, `fs/promises`), or move the blocking work off the event loop (`spawn_blocking`, `run_in_executor`).",
    },
    "CR-CON-004": {
        "title": "Lock held across an await point",
        "explanation": "The diff acquires a lock guard and then awaits while the guard is still alive.",
        "trigger": "The awaited operation is slow and another task needs the same lock to make progress.",
        "impact": "The lock is held for the duration of the await, so other writers block or deadlock.",
        "fix": "Await first, then take the lock, and drop the guard before any further await.",
    },
    "CR-RES-001": {
        "title": "Spawned child process never reaped",
        "explanation": "The diff spawns a child process and discards the handle without waiting on it.",
        "trigger": "Many external links are opened in one session, and each spawn leaves a zombie behind.",
        "impact": "Process table entries and file descriptors accumulate until the session ends.",
        "fix": "Keep the child handle and wait on it, or reap it deliberately in a dedicated reaper.",
    },
    "CR-RES-002": {
        "title": "Unbounded queue or buffer growth on a new path",
        "explanation": "The diff pushes into a collection with no bound on how far it may grow.",
        "trigger": "A producer enqueues faster than the consumer drains the collection.",
        "impact": "Memory grows without limit until the process is killed by the operating system.",
        "fix": "Bound the collection and apply backpressure: reject, drop, or block when the limit is reached.",
    },
    "CR-ERR-001": {
        "title": "Swallowed failure on a new path",
        "explanation": "The diff discards the result of a fallible call (e.g. `let _ =` in Rust, `_ =` in Python/Go, `void`/empty `.catch()` in TypeScript) and then continues as if it succeeded.",
        "trigger": "The call fails, for example because the target directory is not writable.",
        "impact": "The state is reset even though the write failed, so the user's data is lost without an error.",
        "fix": "Propagate the error (Rust `?`, Python `raise`, Go `if err != nil { return err }`, TypeScript `await`/`.catch` with a real handler) or handle it explicitly and report the failure.",
    },
    "CR-ERR-002": {
        "title": "Panic reachable from a request path",
        "explanation": "The diff unwraps a lookup result on a path that serves an external request.",
        "trigger": "A request arrives for an id that no longer exists and the lookup returns None.",
        "impact": "The worker panics instead of answering the client with a not-found response.",
        "fix": "Use a pattern that yields `Option` and turn the missing case into a not-found response.",
    },
    "CR-ERR-003": {
        "title": "Partial write without rollback",
        "explanation": "The diff writes several artifacts in sequence with no atomic replacement between them.",
        "trigger": "The second write fails after the first has already succeeded.",
        "impact": "The index points at a session file that was never written, so the next read sees a broken state.",
        "fix": "Write to a temporary file and rename it into place, so the replacement is atomic.",
    },
    "CR-PRF-001": {
        "title": "N+1 query on a new path",
        "explanation": "The diff issues a database, filesystem, or network call inside a loop, once per iteration.",
        "trigger": "The loop iterates a collection whose size the caller or the data controls, so one request issues one call per element plus the original.",
        "impact": "Latency and backend load grow linearly with the number of elements.",
        "fix": "Fetch the related data once before the loop -- with an eager load or join, a batched query, or a single aggregate -- and reuse the result inside it.",
    },
    "CR-PRF-002": {
        "title": "Allocation sized by untrusted input",
        "explanation": "The diff sizes an allocation from a value the peer controls, with no bound applied first.",
        "trigger": "A peer sends a header claiming a multi-gigabyte length.",
        "impact": "The process reserves the claimed size and is killed by the out-of-memory killer.",
        "fix": "Validate the length against a maximum before reserving, and return an error when it is too large.",
    },
    "CR-API-001": {
        "title": "Breaking exported signature without migration",
        "explanation": "The diff changes the signature of an exported function that external callers already use.",
        "trigger": "An existing caller invokes the function with the old argument list and now fails.",
        "impact": "Every consumer of the public contract breaks; typed languages fail at build time, Python and untyped JavaScript fail only when the path runs.",
        "fix": "Keep the old signature and add a new function, or give the new parameter a default and ship the change with a version bump and a migration note.",
    },
    "CR-API-002": {
        "title": "Removed or renamed serialized field",
        "explanation": "The diff renames a serialized field without keeping the previous wire name readable.",
        "trigger": "Existing stored data still carries the old field name and no longer deserializes into the field.",
        "impact": "Persisted data silently loses the value, because the field falls back to its default.",
        "fix": "Add `alias` for the previous wire name, or migrate the stored data before deploying the change.",
    },
    "CR-TST-001": {
        "title": "New logic without a regression test",
        "explanation": "The diff adds public behaviour and no test in the repository references the new symbol.",
        "trigger": "The new behaviour is inverted or broken and the test suite still passes because nothing calls it.",
        "impact": "The regression reaches production unnoticed and the defect is found later, in the field.",
        "fix": "Add a test that calls the new symbol and fails when its behaviour changes.",
    },
    "CR-TST-002": {
        "title": "Test that cannot fail",
        "explanation": "The diff adds an assertion that is true for every possible value of the expression.",
        "trigger": "The parser returns any value at all and the assertion still passes.",
        "impact": "The test provides no protection, but its presence suggests the behaviour is covered.",
        "fix": "Assert the exact expected value so a wrong result fails the test.",
    },
    "CR-TST-003": {
        "title": "Test deleted or weakened without replacement",
        "explanation": "The diff removes assertions from a test and adds no replacement assertions.",
        "trigger": "The behaviour the removed assertion checked regresses and the suite stays green.",
        "impact": "A check that used to catch the regression has been silently removed.",
        "fix": "Replace the removed assertions with equally strong ones, or explain why the coverage is no longer needed.",
    },
    "CR-CMP-001": {
        "title": "Written convention violated",
        "explanation": "The changed line uses a construct that a discovered convention file forbids.",
        "trigger": "The forbidden construct is reached with a value that makes the rule relevant.",
        "impact": "The codebase drifts from the rule the team wrote down, and review time is spent on it later.",
        "fix": "Apply the rule as written in the cited file, or add an allowlist entry with a reason.",
    },
    "CR-MNT-001": {
        "title": "Unreachable code added by the diff",
        "explanation": "The diff adds a branch whose condition was already handled by an earlier branch that returns.",
        "trigger": "The condition the new branch tests is reached, and the earlier branch has already returned.",
        "impact": "The new code never runs, so the behaviour it appears to implement is missing.",
        "fix": "Move the new branch above the earlier return, or merge it into the branch that already handles the case.",
    },
    "CR-MNT-002": {
        "title": "New helper duplicates an existing utility",
        "explanation": "The diff adds a function whose body forwards to a function that already exists.",
        "trigger": "The existing utility is fixed and the new wrapper keeps its old behaviour.",
        "impact": "Two names for one behaviour; a fix applied to one is missed by the other.",
        "fix": "Call the existing utility directly and delete the new wrapper.",
    },
    "CR-MNT-003": {
        "title": "Speculative generality",
        "explanation": "The diff adds an abstraction with exactly one implementation and one caller.",
        "trigger": "A second implementation is needed later and the abstraction does not actually help at that point.",
        "impact": "The indirection costs readers today for a flexibility no caller uses.",
        "fix": "Use the concrete type until a second implementation actually exists.",
    },
}


def _suggest_patch(
    ctx: DetectContext, record: dict[str, Any], side: str, start: int, end: int, replacement: list[str]
) -> str | None:
    """Build a one-hunk unified diff that replaces the cited range."""
    lines = ctx.lines(record, side)
    if not lines:
        return None
    before = [lines[number] for number in range(max(1, start - 3), start) if number in lines]
    after = [lines[number] for number in range(end + 1, end + 4) if number in lines]
    if len(before) < 3 or len(after) < 3:
        return None
    path = record.get("path", "")
    old_start = start - len(before)
    new_start = start - len(before)
    hunk = [
        f"--- a/{path}",
        f"+++ b/{path}",
        f"@@ -{old_start},{len(before) + (end - start + 1)} +{new_start},{len(before) + len(replacement)} @@",
    ]
    hunk.extend(" " + item for item in before)
    hunk.extend("-" + lines[number] for number in range(start, end + 1) if number in lines)
    hunk.extend("+" + item for item in replacement)
    hunk.extend(" " + item for item in after)
    return "\n".join(hunk)


# Fixes that can be stated as a concrete local replacement.
# Suggested fixes that are a concrete local replacement. A patcher returns None
# when it cannot express the fix in the language at hand: emitting a Rust-shaped
# "fix" for Python or Go code is worse than emitting none, because the report
# presents it as something to apply. Each patcher also returns None when the
# substitution would be a no-op, so no finding ships a patch that changes
# nothing.
def _err_001_patch(hit: Hit, language: str) -> list[str] | None:
    """Replace Rust's discarded 'let _ = call();' with 'call()?;'.

    The detector stores the right-hand side, not the whole statement, so the
    previous regex could never match and the Rust fix was silently never
    offered.
    """
    if language != "rust":
        return None
    expression = (hit.extra.get("expression") or "").strip()
    if not expression or expression.endswith("?"):
        return None
    return [f"{expression}?;"]


PATCH_FIXES: dict[str, Callable[[Hit, str], list[str] | None]] = {
    "CR-ERR-001": _err_001_patch,
    "CR-BND-001": lambda hit, language: _bnd_001_patch(hit, language),
    "CR-TST-002": lambda hit, language: None,
}


def _replace_or_none(text: str, pattern: str, repl: str) -> list[str] | None:
    fixed = re.sub(pattern, repl, text)
    return [fixed] if fixed != text else None


def _bnd_001_patch(hit: Hit, language: str) -> list[str] | None:
    bound = hit.extra.get("bound")
    if not bound:
        return None
    if language == "rust":
        # A range end needs the collection's own length (`xs.len()`); the hit
        # records the bound expression, not the receiver, so a patch here would
        # name something we have not verified. Explain instead of guessing.
        return None
    if language == "python":
        return _replace_or_none(bound, r"\[([^\[\]:]+)\s*([+\-]\s*1)\]", r"[min(\1 \2, len(\1) - 1)]")
    if language == "go":
        return _replace_or_none(bound, r"\[([^\[\]:]+)\s*([+\-]\s*1)\]", r"[min(\1 \2, len(\1)-1)]")
    if language == "typescript":
        return _replace_or_none(
            bound, r"\[([^\[\]]+)\s*([+\-]\s*1)\]", r"[Math.min(\1 \2, \1.length - 1)]"
        )
    return None



def detect_all(
    ctx: DetectContext,
    catalog: dict[str, dict[str, Any]],
    disabled: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Run every detector over every changed file and return candidates."""
    disabled = disabled or set()
    candidates: list[dict[str, Any]] = []
    for record in ctx.files:
        if record.get("classification") in {"generated", "vendored", "lockfile", "binary"}:
            continue
        for check_id, detector in DETECTORS.items():
            if check_id in disabled:
                continue
            entry = catalog.get(check_id)
            if entry is None:
                continue
            languages = entry.get("languages") or ["any"]
            path = record.get("path", "")
            if "any" not in languages:
                language = language_for_path(path)
                if language is None or language not in languages:
                    continue
            try:
                hits = sorted(detector(ctx, record), key=lambda item: item.line)
            except Exception:  # noqa: BLE001 - a broken detector must not abort the run
                continue
            for hit in hits:
                candidate = _to_candidate(ctx, record, check_id, entry, hit)
                if candidate is not None:
                    candidates.append(candidate)
    return candidates


def _to_candidate(
    ctx: DetectContext,
    record: dict[str, Any],
    check_id: str,
    entry: dict[str, Any],
    hit: Hit,
) -> dict[str, Any] | None:
    text = TEMPLATES.get(check_id)
    if text is None:
        return None
    side = hit.side
    quote = hit.quote.strip("\n")
    if not quote.strip():
        return None
    path = record.get("path", "")
    commit_sha = ctx.base_sha if side == "LEFT" else ctx.head_sha
    if not commit_sha or set(commit_sha) == {"0"}:
        return None
    location = {
        "file": path,
        "line_start": hit.line,
        "line_end": hit.line_end,
        "side": side,
        "commit_sha": commit_sha,
    }
    anchor = _anchor(ctx, record, side, hit.line)
    explanation = text["explanation"]
    trigger = text["trigger"]
    if check_id == "CR-CMP-001":
        rule = hit.extra.get("rule") or {}
        explanation = f"{explanation} The cited rule is: {rule.get('text', '')}"
    citation = None
    if check_id == "CR-CMP-001":
        rule = hit.extra.get("rule") or {}
        citation = {
            "file": rule.get("file", ""),
            "line": rule.get("line", 0),
            "rule_text": rule.get("text", ""),
        }
    suggestion = {"summary": text["fix"], "patch": None}
    patcher = PATCH_FIXES.get(check_id)
    if patcher is not None:
        replacement = patcher(hit, _language(record))
        if replacement:
            patch = _suggest_patch(ctx, record, side, hit.line, hit.line_end, replacement)
            if patch:
                suggestion["patch"] = patch
    return {
        "check_id": check_id,
        "title": text["title"],
        "severity": entry.get("default_severity", "minor"),
        "confidence": 0.9,
        "dimension": entry.get("dimension", "correctness"),
        "location": location,
        "code_quote": quote,
        "explanation": explanation,
        "trigger_scenario": trigger,
        "impact": text["impact"],
        "suggested_fix": suggestion,
        "convention_citation": citation,
        "verifier": {
            "outcome": "confirmed",
            "strength": 0.85,
            "evidence": "invariant",
            "notes": (
                "Static detector matched the check's trigger conditions on the cited lines and its "
                "false-positive guards were evaluated and did not apply."
            ),
        },
        "detected_by": ["deterministic"],
        "created_at": now_utc(),
        "fingerprint": "",
        "finding_id": "",
        "anchor": anchor,
    }


def _anchor(ctx: DetectContext, record: dict[str, Any], side: str, line: int) -> str:
    """The enclosing declaration, so a fingerprint survives unrelated line moves.

    Rust's `fn` is not the only shape: anchoring on it alone left python, go,
    and typescript candidates at `file-root`, so an inserted import changed the
    fingerprint and a dismissed finding came back as new.
    """
    language = _language(record)
    fn = _any_fn(language)
    type_decl = {
        "rust": re.compile(r"^\s*(?:pub\s+)?(?:impl|struct|enum|trait)\b"),
        "go": re.compile(r"^\s*type\s+[A-Za-z_]\w*\b"),
        "python": re.compile(r"^\s*class\s+[A-Za-z_]\w*\b"),
        "typescript": re.compile(r"^\s*(?:export\s+)?(?:abstract\s+)?(?:class|interface|type|enum)\b"),
    }
    types = type_decl.get(language, type_decl["rust"])
    lines = ctx.lines(record, side)
    for number in sorted(lines, reverse=True):
        if number > line:
            continue
        text = lines[number]
        if (fn is not None and _match_name(fn, text)) or types.match(text):
            return text.strip()
        if number < line - 80:
            break
    return "file-root"


def detector_records(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Static records that corroborate detector findings (§7.2 shape)."""
    records: list[dict[str, Any]] = []
    for candidate in candidates:
        location = candidate.get("location", {})
        records.append(
            {
                "tool": "code-review-detector",
                "rule_id": candidate.get("check_id", ""),
                "path": location.get("file", ""),
                "line_start": location.get("line_start", 0),
                "line_end": location.get("line_end", location.get("line_start", 0)),
                "severity_raw": candidate.get("severity", "minor"),
                "message": candidate.get("title", ""),
                "in_diff": True,
                "tool_exit": "findings",
                "fingerprint": "sha256:" + sha256_text(
                    f"{candidate.get('check_id')}\n{location.get('file')}\n{location.get('line_start')}"
                ),
            }
        )
    return records
