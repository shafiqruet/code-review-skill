"""Materialize a fixture diff into a real repository.

The fixture diffs are hunks with context, not full files. To give a detector
the same view it gets in a real run (whole files at both sides of the diff,
the repository at base and head), the harness rebuilds each file from its
hunks and commits both sides.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from parse_diff import parse_unified_diff


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, check=False
    )
    return proc.stdout.strip()


def _side_files(text: str, side: str) -> dict[str, str]:
    """Rebuild file contents for one side of a unified diff."""
    files = parse_unified_diff(text)
    out: dict[str, str] = {}
    for record in files:
        path = record["path"]
        old_path = record.get("old_path") or path
        lines: dict[int, str] = {}
        for hunk in record.get("hunks", []):
            for line in hunk.get("lines", []):
                if side == "RIGHT":
                    number = line.get("new_line")
                else:
                    number = line.get("old_line")
                if number and line.get("type") in {"added", "removed", "context"}:
                    lines[int(number)] = line.get("text", "")
        if not lines:
            continue
        top = max(lines)
        body = [lines.get(index, "") for index in range(1, top + 1)]
        name = path if side == "RIGHT" else old_path
        out[name] = "\n".join(body) + "\n"
    return out


def materialize(diff_text: str, repo: Path, base_files_extra: dict[str, str] | None = None) -> tuple[str, str]:
    """Create a repository with the diff applied; return (base_sha, head_sha).

    `base_files_extra` adds files that exist in the base revision but not in
    the diff, such as the convention file a convention check cites.
    """
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "fixture@example.com")
    _git(repo, "config", "user.name", "Fixture")

    base_files = _side_files(diff_text, "LEFT")
    head_files = _side_files(diff_text, "RIGHT")
    base_files.update(base_files_extra or {})

    for path, content in base_files.items():
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "base")
    base_sha = _git(repo, "rev-parse", "HEAD")

    for path, content in head_files.items():
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "head")
    head_sha = _git(repo, "rev-parse", "HEAD")
    return base_sha, head_sha
