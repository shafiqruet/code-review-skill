"""Unified diff parser and lightweight symbol mapping.

The parser is deliberately dependency-free. It emits the hunk/line shape every
later phase cites, including both sides of the diff, so a finding's LEFT quote
can be checked against the base blob and a RIGHT quote against the head blob.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterable

from common import collapse_ws, git, sha256_text

HUNK_RE = re.compile(
    r"^@@ -(?P<old_start>\d+)(?:,(?P<old_lines>\d+))? \+(?P<new_start>\d+)(?:,(?P<new_lines>\d+))? @@(?P<section>.*)$"
)
RENAME_RE = re.compile(r"^similarity index (\d+)%$")


def _strip_prefix(value: str) -> str:
    value = value.strip()
    if value.startswith('"') and value.endswith('"'):
        value = value[1:-1]
    if value.startswith("a/") or value.startswith("b/"):
        return value[2:]
    return value


def parse_unified_diff(text: str) -> list[dict[str, Any]]:
    """Parse a unified diff into a list of file records with hunks and lines."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    files: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    hunk: dict[str, Any] | None = None
    old_line = new_line = 0
    old_remaining = new_remaining = 0

    def finish_hunk() -> None:
        nonlocal hunk
        if current is not None and hunk is not None:
            current["hunks"].append(hunk)
        hunk = None

    def finish_file() -> None:
        nonlocal current
        finish_hunk()
        if current is not None:
            current.pop("_bare", None)
            files.append(current)
        current = None

    for raw in lines:
        if raw.startswith("diff --git "):
            finish_file()
            match = re.match(r'^diff --git a/(.+?) b/(.+)$', raw)
            if match:
                a_path, b_path = match.group(1), match.group(2)
            else:
                parts = raw.split()
                a_path = _strip_prefix(parts[2]) if len(parts) > 2 else ""
                b_path = _strip_prefix(parts[3]) if len(parts) > 3 else a_path
            current = {
                "path": b_path,
                "old_path": a_path,
                "new_path": b_path,
                "_bare": False,
                "change_type": "modified",
                "similarity": None,
                "binary": False,
                "mode_change": False,
                "hunks": [],
                "added_lines": 0,
                "removed_lines": 0,
                "is_new": False,
                "is_deleted": False,
            }
            continue

        if current is None and raw.startswith("--- "):
            # Bare unified diff (no `diff --git` preamble), as used by the
            # fixture pairs. The `---` handler below fills the paths.
            current = {
                "path": "",
                "old_path": "",
                "new_path": "",
                "_bare": True,
                "change_type": "modified",
                "similarity": None,
                "binary": False,
                "mode_change": False,
                "hunks": [],
                "added_lines": 0,
                "removed_lines": 0,
                "is_new": False,
                "is_deleted": False,
            }

        if current is None:
            continue

        if raw.startswith("new file mode"):
            current["is_new"] = True
            current["change_type"] = "added"
            continue
        if raw.startswith("deleted file mode"):
            current["is_deleted"] = True
            current["change_type"] = "deleted"
            continue
        if raw.startswith("old mode") or raw.startswith("new mode"):
            current["mode_change"] = True
            if current["change_type"] == "modified":
                current["change_type"] = "mode_change"
            continue
        rename_match = RENAME_RE.match(raw)
        if rename_match:
            current["similarity"] = int(rename_match.group(1))
            continue
        if raw.startswith("rename from "):
            current["old_path"] = raw[len("rename from ") :]
            current["change_type"] = "renamed"
            continue
        if raw.startswith("rename to "):
            current["new_path"] = raw[len("rename to ") :]
            current["path"] = current["new_path"]
            current["change_type"] = "renamed"
            continue
        if raw.startswith("copy from "):
            current["old_path"] = raw[len("copy from ") :]
            current["change_type"] = "added"
            continue
        if raw.startswith("copy to "):
            current["new_path"] = raw[len("copy to ") :]
            current["path"] = current["new_path"]
            continue
        if raw.startswith("Binary files ") or raw == "GIT binary patch":
            current["binary"] = True
            current["change_type"] = "binary"
            finish_hunk()
            continue
        if hunk is None and raw.startswith("--- "):
            path = _strip_prefix(raw[4:])
            if current is not None and current.get("_bare") and current.get("hunks"):
                finish_file()
            if current is None:
                current = {
                    "path": "",
                    "old_path": "",
                    "new_path": "",
                    "_bare": True,
                    "change_type": "modified",
                    "similarity": None,
                    "binary": False,
                    "mode_change": False,
                    "hunks": [],
                    "added_lines": 0,
                    "removed_lines": 0,
                    "is_new": False,
                    "is_deleted": False,
                }
            if path == "/dev/null":
                current["is_new"] = True
                current["change_type"] = "added"
            else:
                current["old_path"] = path
            finish_hunk()
            continue
        if hunk is None and raw.startswith("+++ "):
            path = _strip_prefix(raw[4:])
            if path == "/dev/null":
                current["is_deleted"] = True
                current["change_type"] = "deleted"
            else:
                current["new_path"] = path
                current["path"] = path if not current["is_deleted"] else current["old_path"]
            continue

        hunk_match = HUNK_RE.match(raw)
        if hunk_match:
            finish_hunk()
            old_start = int(hunk_match.group("old_start"))
            old_lines = int(hunk_match.group("old_lines") or "1")
            new_start = int(hunk_match.group("new_start"))
            new_lines = int(hunk_match.group("new_lines") or "1")
            hunk = {
                "old_start": old_start,
                "old_lines": old_lines,
                "new_start": new_start,
                "new_lines": new_lines,
                "section": hunk_match.group("section").strip(),
                "headers": raw,
                "lines": [],
                "symbol": "file-root",
                "anchor": "file-root",
            }
            old_line, new_line = old_start, new_start
            old_remaining, new_remaining = old_lines, new_lines
            continue

        if hunk is None:
            continue

        if raw.startswith("\\"):
            continue

        prefix = raw[:1] if raw else " "
        body = raw[1:] if raw else ""
        if prefix == "+":
            hunk["lines"].append({"type": "added", "old_line": None, "new_line": new_line, "text": body})
            current["added_lines"] += 1
            new_line += 1
            new_remaining -= 1
        elif prefix == "-":
            hunk["lines"].append({"type": "removed", "old_line": old_line, "new_line": None, "text": body})
            current["removed_lines"] += 1
            old_line += 1
            old_remaining -= 1
        elif prefix == " ":
            hunk["lines"].append(
                {"type": "context", "old_line": old_line, "new_line": new_line, "text": body}
            )
            old_line += 1
            new_line += 1
            old_remaining -= 1
            new_remaining -= 1
        else:
            # A line that starts with something else is metadata between
            # hunks. Finish the hunk and let metadata handlers see it.
            finish_hunk()
            continue

        if old_remaining <= 0 and new_remaining <= 0:
            finish_hunk()

    finish_file()

    # Drop empty sections created by malformed headers rather than silently
    # pretending they are reviewable files.
    return [record for record in files if record.get("path")]


def diff_hash(files: Iterable[dict[str, Any]]) -> str:
    pieces: list[str] = []
    for record in sorted(files, key=lambda item: item.get("path", "")):
        pieces.append(record.get("path", ""))
        pieces.append(record.get("old_path", ""))
        pieces.append(record.get("new_path", ""))
        pieces.append(record.get("change_type", ""))
        for hunk in record.get("hunks", []):
            pieces.append(hunk.get("headers", ""))
            for line in hunk.get("lines", []):
                pieces.append(f"{line.get('type', '')}:{line.get('text', '')}")
    return "sha256:" + sha256_text("\n".join(pieces))


RUST_IMPL_RE = re.compile(r"^\s*(?:pub\s+)?impl(?:<[^>]*>)?\s+([A-Za-z_][\w:<> ,]*?)(?:\s+for\s+[^{]+)?\s*\{")
RUST_FN_RE = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?fn\s+([A-Za-z_]\w*)")
PY_CLASS_RE = re.compile(r"^(\s*)class\s+([A-Za-z_]\w*)")
PY_DEF_RE = re.compile(r"^(\s*)(?:async\s+)?def\s+([A-Za-z_]\w*)")
TS_CLASS_RE = re.compile(r"^\s*(?:export\s+)?(?:default\s+)?class\s+([A-Za-z_]\w*)")
TS_FUNC_RE = re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s+([A-Za-z_]\w*)")
TS_METHOD_RE = re.compile(
    r"^\s*(?:(?:public|private|protected|static|async|readonly|override|abstract|get|set)\s+)*"
    r"([A-Za-z_$][\w$]*)\s*\([^;{}]*\)\s*(?::[^{]+)?\{\s*$"
)
TS_CONTROL_NAMES = {"if", "for", "while", "switch", "catch", "function", "return", "with"}
GO_FUNC_RE = re.compile(r"^\s*func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)")


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" \t"))


def symbol_anchor(content: str, line_number: int) -> tuple[str, str]:
    """Return (symbol, enclosing_start) for a 1-based line.

    This is a deterministic approximation of the tree-sitter mapping the plan
    specifies. It is used only for fingerprint stability and reviewer context,
    never as evidence that a finding is real.
    """
    lines = content.split("\n")
    if line_number < 1 or line_number > len(lines):
        return "file-root", "1"
    class_name: str | None = None
    class_indent = -1
    impl_name: str | None = None
    impl_indent = -1
    symbol: str | None = None
    symbol_indent = -1
    symbol_start = 1
    for index in range(0, line_number):
        line = lines[index]
        if not line.strip():
            continue
        indent = _indent(line)
        if indent <= class_indent and class_name and index > 0:
            class_name = None
        if indent <= impl_indent and impl_name and index > 0:
            impl_name = None
        if indent <= symbol_indent and symbol and index > 0:
            symbol = None
        match = RUST_IMPL_RE.match(line)
        if match:
            impl_name = collapse_ws(match.group(1))
            impl_indent = indent
            continue
        match = RUST_FN_RE.match(line)
        if match:
            symbol = match.group(1)
            symbol_indent = indent
            symbol_start = index + 1
            continue
        match = PY_CLASS_RE.match(line)
        if match:
            class_name = match.group(2)
            class_indent = len(match.group(1))
            continue
        match = PY_DEF_RE.match(line)
        if match:
            symbol = match.group(2)
            symbol_indent = len(match.group(1))
            symbol_start = index + 1
            continue
        match = TS_CLASS_RE.match(line)
        if match:
            class_name = match.group(1)
            class_indent = indent
            continue
        match = TS_FUNC_RE.match(line)
        if match:
            symbol = match.group(1)
            symbol_indent = indent
            symbol_start = index + 1
            continue
        match = TS_METHOD_RE.match(line)
        if match and match.group(1) not in TS_CONTROL_NAMES:
            symbol = match.group(1)
            symbol_indent = indent
            symbol_start = index + 1
            continue
        match = GO_FUNC_RE.match(line)
        if match:
            symbol = match.group(1)
            symbol_indent = indent
            symbol_start = index + 1
            continue

    if impl_name and symbol:
        anchor = f"impl {impl_name}::{symbol}"
    elif class_name and symbol:
        anchor = f"{class_name}::{symbol}"
    elif symbol:
        anchor = f"fn {symbol}"
    elif class_name:
        anchor = f"class {class_name}"
    elif impl_name:
        anchor = f"impl {impl_name}"
    else:
        anchor = "file-root"
    return anchor, str(symbol_start)


def _read_blob(repo: str | Path, sha: str, path: str) -> str | None:
    proc = git(["show", f"{sha}:{path}"], repo, timeout=60)
    if proc.returncode != 0:
        return None
    return proc.stdout


def _read_index(repo: str | Path, path: str) -> str | None:
    proc = git(["show", f":{path}"], repo, timeout=60)
    if proc.returncode != 0:
        return None
    return proc.stdout


def annotate_symbols(
    repo: str | Path,
    files: list[dict[str, Any]],
    base_sha: str,
    head_sha: str,
    staged: bool = False,
) -> list[dict[str, Any]]:
    for record in files:
        new_path = record.get("new_path") or record.get("path", "")
        old_path = record.get("old_path") or record.get("path", "")
        head_content = _read_index(repo, new_path) if staged else _read_blob(repo, head_sha, new_path)
        base_content = _read_blob(repo, base_sha, old_path)
        if head_content is None and base_content is None:
            continue
        for hunk in record.get("hunks", []):
            anchor_line = hunk.get("new_start") if head_content is not None else hunk.get("old_start")
            content = head_content if head_content is not None else base_content or ""
            anchor, start = symbol_anchor(content, anchor_line)
            hunk["symbol"] = anchor
            hunk["anchor"] = anchor
            hunk["symbol_start"] = int(start)
        record["head_content_available"] = head_content is not None
        record["base_content_available"] = base_content is not None
    return files


def changed_ranges(files: list[dict[str, Any]], side: str = "RIGHT") -> dict[str, list[tuple[int, int]]]:
    """Return contiguous ranges of added (RIGHT) or removed (LEFT) lines.

    Context lines are deliberately excluded: a finding on an unmodified line is
    out of scope even though it appears inside a hunk.
    """
    ranges: dict[str, list[tuple[int, int]]] = {}
    for record in files:
        path = record.get("path", "")
        if side == "LEFT":
            path = record.get("old_path") or path
        elif side == "RIGHT":
            path = record.get("new_path") or path
        numbers: list[int] = []
        for hunk in record.get("hunks", []):
            for line in hunk.get("lines", []):
                if side == "RIGHT" and line.get("type") == "added" and line.get("new_line"):
                    numbers.append(int(line["new_line"]))
                elif side == "LEFT" and line.get("type") == "removed" and line.get("old_line"):
                    numbers.append(int(line["old_line"]))
        file_ranges: list[tuple[int, int]] = []
        for number in sorted(set(numbers)):
            if file_ranges and number == file_ranges[-1][1] + 1:
                file_ranges[-1] = (file_ranges[-1][0], number)
            else:
                file_ranges.append((number, number))
        ranges[path] = file_ranges
    return ranges


def line_is_changed(ranges: dict[str, list[tuple[int, int]]], path: str, line: int) -> bool:
    path = path.replace("\\", "/")
    for start, end in ranges.get(path, []):
        if start <= line <= end:
            return True
    return False


def changed_line_numbers(files: list[dict[str, Any]], side: str = "RIGHT") -> dict[str, set[int]]:
    """Return the exact added/removed line numbers, excluding context."""
    out: dict[str, set[int]] = {}
    for path, ranges in changed_ranges(files, side).items():
        numbers: set[int] = set()
        for start, end in ranges:
            numbers.update(range(start, end + 1))
        out[path] = numbers
    return out
