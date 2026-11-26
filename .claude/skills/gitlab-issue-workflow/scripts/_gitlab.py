#!/usr/bin/env python3
"""Shared validation and glab helpers for the GitLab issue workflow skill."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NoReturn
from urllib.parse import quote, urlparse


@dataclass(frozen=True)
class ProjectTarget:
    url: str
    hostname: str
    path: str


def fail(message: str) -> NoReturn:
    raise SystemExit(message)


def refuse_overwrite(path: Path, force: bool) -> None:
    if path.exists() and not force:
        fail(f"Refusing to overwrite {path}; pass --force to replace this local preview.")


def load_text(path_value: str, label: str) -> tuple[Path, str]:
    path = Path(path_value).expanduser().resolve()
    if not path.is_file():
        fail(f"{label} does not exist: {path}")
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        fail(f"{label} is empty: {path}")
    return path, text


def parse_project_url(value: str) -> ProjectTarget:
    raw = value.strip()
    parsed = urlparse(raw)
    if parsed.scheme != "https" or not parsed.hostname:
        fail("Live operations require a full HTTPS project URL: https://<host>/<namespace>/<project>.")
    if parsed.params or parsed.query or parsed.fragment or parsed.username or parsed.password:
        fail("Project URL must not contain credentials, parameters, a query, or a fragment.")
    path = parsed.path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    segments = [segment for segment in path.split("/") if segment]
    if len(segments) < 2 or any(segment in {".", ".."} for segment in segments):
        fail("Project URL must include a namespace and project path.")
    hostname = parsed.hostname.lower()
    port = f":{parsed.port}" if parsed.port else ""
    normalized = f"https://{hostname}{port}/{'/'.join(segments)}"
    return ProjectTarget(url=normalized, hostname=hostname, path="/".join(segments))


def preview_repo(value: str) -> str:
    if value.strip() == "not selected":
        return "not selected"
    return parse_project_url(value).url


def positive_int(value: str, label: str) -> int:
    try:
        parsed = int(value)
    except ValueError:
        fail(f"{label} must be a positive integer.")
    if parsed <= 0:
        fail(f"{label} must be a positive integer.")
    return parsed


def ensure_glab() -> None:
    if shutil.which("glab") is None:
        fail("glab is not installed or not on PATH.")


def run_glab(command: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(command, check=False, text=True, capture_output=True)
    if check and completed.returncode != 0:
        detail = completed.stderr.strip() or completed.stdout.strip() or "unknown glab error"
        fail(f"glab command failed: {detail}")
    return completed


def parse_json_output(completed: subprocess.CompletedProcess[str], label: str) -> Any:
    try:
        return json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        fail(f"{label} returned invalid JSON: {exc}")


def authenticate(target: ProjectTarget) -> None:
    ensure_glab()
    run_glab(["glab", "auth", "status", "--hostname", target.hostname])


def verify_project(target: ProjectTarget) -> dict[str, Any]:
    encoded = quote(target.path, safe="")
    completed = run_glab(
        ["glab", "api", f"projects/{encoded}", "--hostname", target.hostname]
    )
    data = parse_json_output(completed, "Project readback")
    if not isinstance(data, dict):
        fail("Project readback was not a JSON object.")
    actual = data.get("path_with_namespace")
    if actual != target.path:
        fail(f"Exact-project mismatch: requested {target.path!r}, read back {actual!r}.")
    return data


def read_issue(target: ProjectTarget, iid: int, *, comments: bool = False) -> dict[str, Any]:
    command = [
        "glab",
        "issue",
        "view",
        str(iid),
        "--repo",
        target.url,
        "--output",
        "json",
    ]
    if comments:
        command.append("--comments")
    completed = run_glab(command)
    data = parse_json_output(completed, "Issue readback")
    if not isinstance(data, dict):
        fail("Issue readback was not a JSON object.")
    return data


def write_preview(path_value: str, content: str, force: bool) -> Path:
    output = Path(path_value).expanduser().resolve()
    refuse_overwrite(output, force)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(content, encoding="utf-8")
    print(output)
    return output


def require_approved_preview(path_value: str, expected: str) -> None:
    path, actual = load_text(path_value, "Approved preview")
    if actual != expected.strip():
        fail(
            "Approved preview no longer matches the exact target or content. "
            f"Render and approve a new preview: {path}"
        )


def relay(completed: subprocess.CompletedProcess[str]) -> None:
    if completed.stdout:
        print(completed.stdout.rstrip())
    if completed.stderr:
        print(completed.stderr.rstrip())
