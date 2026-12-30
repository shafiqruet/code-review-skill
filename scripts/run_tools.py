"""Tool execution, normalization, and failure classes (§5.4, §11.3).

Nothing that compiles or runs repository code is executed unless the caller
opted in via ``tooling.execute_project_code`` and a sandbox capability has been
declared. The default path runs only read-only analyzers.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
from pathlib import Path
from typing import Any

from common import collapse_ws, redact, run, sha256_text
from parse_diff import changed_ranges, line_is_changed

READ_ONLY_TOOLS = {
    "rustfmt",
    "cargo-fmt",
    "ruff",
    "mypy",
    "tsc",
    "eslint",
    "semgrep",
    "gitleaks",
    "gofmt",
}
EXECUTING_TOOLS = {
    "clippy",
    "cargo-clippy",
    "cargo",
    "go",
    "golangci-lint",
    "pytest",
    "npm",
    "npx-test",
}


def _tool_status(entry: dict[str, Any], allow_exec: bool) -> tuple[bool, str]:
    if not entry.get("available"):
        return False, "unavailable"
    name = entry.get("tool", "")
    kind = entry.get("kind", "")
    command = entry.get("command") or ""
    if not command:
        return False, "unavailable"
    if entry.get("declared") and not allow_exec:
        return False, "unavailable"
    if kind == "test" and not allow_exec:
        return False, "unavailable"
    if name in EXECUTING_TOOLS and not allow_exec:
        return False, "unavailable"
    if name not in READ_ONLY_TOOLS and kind != "test" and not entry.get("configured"):
        # Unknown commands are project code until proven otherwise.
        return False, "unavailable"
    if any(token in command for token in ("|", "&&", "||", ";", ">", "<")):
        return False, "unavailable"
    return True, "ok"


def _record(
    tool: str,
    rule_id: str,
    path: str,
    line: int,
    message: str,
    severity_raw: str,
    files: list[dict[str, Any]],
    ranges: dict[str, list[tuple[int, int]]],
    tool_exit: str = "findings",
) -> dict[str, Any]:
    message, _ = redact(message)
    fingerprint = "sha256:" + sha256_text(f"{tool}\n{rule_id}\n{path}\n{line}\n{collapse_ws(message)}")
    return {
        "tool": tool,
        "tool_version": "",
        "rule_id": rule_id,
        "path": path,
        "line_start": max(1, int(line or 1)),
        "line_end": max(1, int(line or 1)),
        "severity_raw": severity_raw,
        "message": message,
        "in_diff": line_is_changed(ranges, path, int(line or 1)),
        "tool_exit": tool_exit,
        "fingerprint": fingerprint,
    }


def _rel(repo: Path, value: str) -> str:
    path = Path(value)
    try:
        return str(path.resolve().relative_to(repo.resolve())).replace("\\", "/")
    except (ValueError, OSError):
        return value.replace("\\", "/")


def _parse_ruff(repo: Path, stdout: str, files: list[dict[str, Any]], ranges: dict[str, list[tuple[int, int]]]) -> list[dict[str, Any]]:
    records = []
    try:
        payload = json.loads(stdout or "[]")
    except json.JSONDecodeError:
        return records
    for item in payload:
        location = item.get("location") or {}
        records.append(
            _record(
                "ruff",
                item.get("code", "ruff"),
                _rel(repo, item.get("filename", "")),
                location.get("row", 1),
                item.get("message", ""),
                "warning",
                files,
                ranges,
            )
        )
    return records


def _parse_eslint(repo: Path, stdout: str, files: list[dict[str, Any]], ranges: dict[str, list[tuple[int, int]]]) -> list[dict[str, Any]]:
    records = []
    try:
        payload = json.loads(stdout or "[]")
    except json.JSONDecodeError:
        return records
    for file_entry in payload:
        path = _rel(repo, file_entry.get("filePath", ""))
        for message in file_entry.get("messages", []):
            records.append(
                _record(
                    "eslint",
                    message.get("ruleId") or "eslint",
                    path,
                    message.get("line", 1),
                    message.get("message", ""),
                    "error" if message.get("severity") == 2 else "warning",
                    files,
                    ranges,
                )
            )
    return records


def _parse_clippy(repo: Path, stdout: str, files: list[dict[str, Any]], ranges: dict[str, list[tuple[int, int]]]) -> list[dict[str, Any]]:
    records = []
    for line in stdout.split("\n"):
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if item.get("reason") != "compiler-message":
            continue
        message = item.get("message") or {}
        spans = [span for span in message.get("spans", []) if span.get("is_primary")] or message.get("spans", [])
        if not spans:
            continue
        span = spans[0]
        code = message.get("code") or {}
        records.append(
            _record(
                "clippy",
                code.get("code", "clippy"),
                _rel(repo, span.get("file_name", "")),
                span.get("line_start", 1),
                message.get("message", ""),
                message.get("level", "warning"),
                files,
                ranges,
            )
        )
    return records


def _parse_tsc(repo: Path, stdout: str, files: list[dict[str, Any]], ranges: dict[str, list[tuple[int, int]]]) -> list[dict[str, Any]]:
    records = []
    pattern = re.compile(r"^(?P<file>.+?)\((?P<line>\d+),(?P<col>\d+)\): (?P<severity>error|warning) (?P<code>TS\d+): (?P<message>.+)$")
    for line in stdout.split("\n"):
        match = pattern.match(line.strip())
        if match:
            records.append(
                _record(
                    "tsc",
                    match.group("code"),
                    _rel(repo, match.group("file")),
                    int(match.group("line")),
                    match.group("message"),
                    match.group("severity"),
                    files,
                    ranges,
                )
            )
    return records


def _parse_mypy(repo: Path, stdout: str, files: list[dict[str, Any]], ranges: dict[str, list[tuple[int, int]]]) -> list[dict[str, Any]]:
    records = []
    pattern = re.compile(r"^(?P<file>[^:]+):(?P<line>\d+): (?:(?P<col>\d+): )?(?P<sev>error|warning|note): (?P<message>.+)$")
    for line in stdout.split("\n"):
        match = pattern.match(line.strip())
        if match:
            records.append(
                _record(
                    "mypy",
                    "mypy",
                    _rel(repo, match.group("file")),
                    int(match.group("line")),
                    match.group("message"),
                    match.group("sev"),
                    files,
                    ranges,
                )
            )
    return records


def _parse_generic(repo: Path, tool: str, stdout: str, files: list[dict[str, Any]], ranges: dict[str, list[tuple[int, int]]]) -> list[dict[str, Any]]:
    records = []
    pattern = re.compile(r"^(?P<file>[^:]+):(?P<line>\d+)(?::\d+)?:\s*(?P<message>.+)$")
    for line in stdout.split("\n"):
        match = pattern.match(line.strip())
        if match and Path(match.group("file")).suffix:
            records.append(
                _record(
                    tool,
                    tool,
                    _rel(repo, match.group("file")),
                    int(match.group("line")),
                    match.group("message"),
                    "warning",
                    files,
                    ranges,
                )
            )
    return records


PARSERS = {
    "ruff": _parse_ruff,
    "eslint": _parse_eslint,
    "clippy": _parse_clippy,
    "tsc": _parse_tsc,
    "mypy": _parse_mypy,
}


def _classify_failure(proc: subprocess.CompletedProcess) -> str:
    if proc.returncode == 0:
        return "ok"
    combined = (proc.stdout or "") + (proc.stderr or "")
    if "not found" in combined.lower() or "command not found" in combined.lower():
        return "not_installed"
    if "timed out" in combined.lower():
        return "timeout"
    if proc.stdout.strip():
        return "findings"
    return "infrastructure"


def run_tools(
    repo: str | Path,
    run_dir: str | Path,
    toolchain: dict[str, Any],
    files: list[dict[str, Any]],
    config: dict[str, Any],
    execute_project_code: bool = False,
) -> dict[str, Any]:
    repo = Path(repo)
    run_dir = Path(run_dir)
    timeout = int(config.get("tooling", {}).get("timeout_seconds", 900))
    allow_exec = bool(
        execute_project_code
        and config.get("tooling", {}).get("execute_project_code")
        and os.environ.get("CODE_REVIEW_SANDBOX") == "1"
    )
    ranges = changed_ranges(files, "RIGHT")
    tool_status: list[dict[str, Any]] = []
    records: list[dict[str, Any]] = []
    tests = {
        "ran": False,
        "passed": 0,
        "failed": 0,
        "skipped": 0,
        "note": "test execution disabled; set tooling.execute_project_code and CODE_REVIEW_SANDBOX=1 to run tests in a sandbox",
    }
    output_dir = run_dir / "tool-output"
    output_dir.mkdir(parents=True, exist_ok=True)

    for root in toolchain.get("roots", []):
        for entry in root.get("tools", []):
            name = entry.get("tool", "")
            runnable, status = _tool_status(entry, allow_exec)
            label = f"{name}@{root.get('root', '.')}"
            if not runnable:
                tool_status.append(
                    {
                        "name": label,
                        "version": entry.get("version", ""),
                        "status": "unavailable" if status == "unavailable" else "failed",
                    }
                )
                continue
            command = entry.get("command") or ""
            try:
                args = shlex.split(command)
            except ValueError:
                tool_status.append({"name": label, "version": entry.get("version", ""), "status": "failed"})
                continue
            try:
                proc = run(args, cwd=repo, timeout=timeout)
            except subprocess.TimeoutExpired:
                tool_status.append({"name": label, "version": entry.get("version", ""), "status": "failed"})
                continue
            raw_path = output_dir / (re.sub(r"[^A-Za-z0-9_.-]+", "_", label) + ".log")
            stdout, _ = redact(proc.stdout or "")
            stderr, _ = redact(proc.stderr or "")
            raw_path.write_text(stdout + ("\n" + stderr if stderr else ""), encoding="utf-8")
            failure = _classify_failure(proc)
            status_text = "ok" if failure in {"ok", "findings"} else "failed"
            tool_status.append(
                {
                    "name": label,
                    "version": entry.get("version", ""),
                    "status": status_text,
                }
            )
            if entry.get("kind") == "test":
                tests["ran"] = True
                tests["passed"] = sum(int(n) for n in re.findall(r"\b(\d+) passed\b", stdout))
                tests["failed"] = sum(int(n) for n in re.findall(r"\b(\d+) failed\b", stdout))
                tests["skipped"] = sum(int(n) for n in re.findall(r"\b(\d+) skipped\b", stdout))
                tests["note"] = "test runner executed under the caller's opt-in"
                continue
            parser = PARSERS.get(name)
            if parser:
                records.extend(parser(repo, stdout, files, ranges))
            else:
                records.extend(_parse_generic(repo, name, stdout, files, ranges))

    # Include rule records only for lines inside the diff; out-of-diff records
    # are kept for corroboration of context but never become findings.
    return {"tools": tool_status, "records": records, "tests": tests}


def set_tool_versions(records: list[dict[str, Any]], tools: list[dict[str, Any]]) -> None:
    versions = {item.get("name", "").split("@")[0]: item.get("version", "") for item in tools}
    for record in records:
        record["tool_version"] = versions.get(record.get("tool", ""), "")


def tool_corroboration(records: list[dict[str, Any]], finding: dict[str, Any]) -> float:
    """§7.6 T: 1.00 same line/symbol, 0.60 context only, 0.00 none."""
    path = finding.get("location", {}).get("file")
    line_start = finding.get("location", {}).get("line_start", 0)
    line_end = finding.get("location", {}).get("line_end", line_start)
    same_file = [
        record for record in records if record.get("path") == path and record.get("in_diff", True)
    ]
    for record in same_file:
        if line_start <= record.get("line_start", -100) <= line_end:
            return 1.00
    return 0.60 if same_file else 0.00
