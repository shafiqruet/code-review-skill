"""Manifest detection and tool command resolution (§4.1 step 8, §5.4)."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

from common import ReviewError, run

MANIFESTS = [
    ("Cargo.toml", "rust"),
    ("package.json", "typescript"),
    ("tsconfig.json", "typescript"),
    ("pyproject.toml", "python"),
    ("setup.cfg", "python"),
    ("go.mod", "go"),
    ("pom.xml", "java"),
    ("build.gradle", "java"),
    ("Gemfile", "ruby"),
    ("composer.json", "php"),
    ("Package.swift", "swift"),
    ("pubspec.yaml", "dart"),
]

DEFAULT_COMMANDS: dict[str, dict[str, str]] = {
    "rust": {
        "format_check": "cargo fmt --all -- --check",
        "lint": "cargo clippy --all-targets --message-format=json",
        "typecheck": "cargo check --all-targets --message-format=json",
        "test": "cargo test --no-fail-fast",
    },
    "typescript": {
        "format_check": "npx --no-install prettier --check .",
        "lint": "npx --no-install eslint --format json .",
        "typecheck": "npx --no-install tsc --noEmit --pretty false",
        "test": "npm test -- --runInBand",
    },
    "python": {
        "format_check": "ruff format --check .",
        "lint": "ruff check --output-format=json --no-fix .",
        "typecheck": "mypy --no-error-summary .",
        "test": "pytest -q",
    },
    "go": {
        "format_check": "gofmt -l .",
        "lint": "golangci-lint run --out-format json ./...",
        "typecheck": "go vet ./...",
        "test": "go test ./...",
    },
}

TOOL_PROBES = {
    "rust": [
        ("rustfmt", ["rustfmt", "--version"], "format_check"),
        ("clippy", ["cargo", "clippy", "--version"], "lint"),
        ("cargo", ["cargo", "--version"], "typecheck"),
    ],
    "typescript": [
        ("tsc", ["npx", "--no-install", "tsc", "--version"], "typecheck"),
        ("eslint", ["npx", "--no-install", "eslint", "--version"], "lint"),
        ("npm", ["npm", "--version"], "test"),
    ],
    "python": [
        ("ruff", ["ruff", "--version"], "lint"),
        ("mypy", ["mypy", "--version"], "typecheck"),
        ("pytest", ["pytest", "--version"], "test"),
    ],
    "go": [
        ("gofmt", ["gofmt", "-h"], "format_check"),
        ("golangci-lint", ["golangci-lint", "--version"], "lint"),
        ("go", ["go", "version"], "test"),
    ],
}


def nearest_manifest(repo: str | Path, path: str) -> tuple[Path | None, str | None]:
    repo = Path(repo).resolve()
    directory = (repo / path).parent
    while True:
        for name, language in MANIFESTS:
            candidate = directory / name
            if candidate.exists():
                return candidate, language
        if directory == repo or repo not in directory.parents:
            break
        directory = directory.parent
    return None, None


def _parse_agents_commands(repo: str | Path) -> dict[str, str]:
    """Read commands declared in AGENTS.md or CLAUDE.md.

    Project-declared commands win over language defaults, as §4.1 requires.
    Only fenced shell lines under a Commands heading are considered.
    """
    commands: dict[str, str] = {}
    for name in ("AGENTS.md", "CLAUDE.md"):
        path = Path(repo) / name
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        section = text.split("## Commands", 1)[-1] if "## Commands" in text else text
        section = section.split("\n## ", 1)[0]
        for line in section.split("\n"):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if not (stripped.startswith("cargo ") or stripped.startswith("pytest") or stripped.startswith("npm ") or stripped.startswith("npx ") or stripped.startswith("go ")):
                continue
            if "fmt" in stripped or "format" in stripped:
                commands.setdefault("format_check", stripped)
            elif "clippy" in stripped or "lint" in stripped or "eslint" in stripped or "ruff check" in stripped:
                commands.setdefault("lint", stripped)
            elif "check" in stripped or "tsc" in stripped or "mypy" in stripped:
                commands.setdefault("typecheck", stripped)
            elif "test" in stripped:
                commands.setdefault("test", stripped)
        if commands:
            break
    return commands


def _probe(args: list[str], cwd: str | Path) -> tuple[bool, str]:
    if not args:
        return False, ""
    executable = args[0]
    if executable == "npx":
        if not shutil.which("npx"):
            return False, ""
    elif not shutil.which(executable):
        return False, ""
    try:
        proc = run(args, cwd=cwd, timeout=15)
    except Exception:  # noqa: BLE001 - probe must never abort detection
        return False, ""
    output = (proc.stdout or proc.stderr or "").strip()
    version_match = re.search(r"\d+\.\d+[^\s]*", output)
    version = version_match.group(0) if version_match else ""
    # gofmt exits nonzero for -h; the binary being present is the signal.
    available = proc.returncode == 0 or bool(version)
    return available, version


def detect_toolchain(
    repo: str | Path,
    changed_files: list[str],
    config: dict[str, Any],
) -> dict[str, Any]:
    repo = Path(repo)
    roots: dict[str, dict[str, Any]] = {}
    for path in changed_files:
        manifest, language = nearest_manifest(repo, path)
        key = str(manifest.parent.relative_to(repo)) if manifest else "."
        entry = roots.setdefault(
            key,
            {
                "root": key,
                "language": language,
                "manifest": str(manifest.relative_to(repo)) if manifest else None,
                "files": [],
                "tools": [],
            },
        )
        entry["files"].append(path)

    declared = _parse_agents_commands(repo)
    configured = config.get("tooling", {}).get("commands", {}) or {}
    explicit = config.get("tooling", {}).get("detect") == "explicit"
    for root, entry in sorted(roots.items()):
        language = entry.get("language")
        tools: list[dict[str, Any]] = []
        if explicit:
            for kind in ("format_check", "lint", "typecheck", "test"):
                command = configured.get(kind)
                if command:
                    tools.append(
                        {
                            "tool": kind,
                            "name": kind,
                            "kind": kind,
                            "command": command,
                            "available": True,
                            "version": "configured",
                            "configured": True,
                            "declared": True,
                        }
                    )
            entry["tools"] = tools
            continue
        defaults = DEFAULT_COMMANDS.get(language or "", {})
        for tool, args, kind in TOOL_PROBES.get(language or "", []):
            available, version = _probe(args, repo)
            command = configured.get(kind) or declared.get(kind) or defaults.get(kind)
            tools.append(
                {
                    "tool": tool,
                    "kind": kind,
                    "path": shutil.which(tool) or (shutil.which("npx") if tool in {"tsc", "eslint"} else ""),
                    "version": version,
                    "available": available,
                    "command": command,
                    "declared": bool(not configured.get(kind) and declared.get(kind)),
                    "manifest_root": root,
                }
            )
        if language == "go":
            available, version = _probe(["go", "version"], repo)
            tools.append(
                {
                    "tool": "go-test",
                    "kind": "test",
                    "path": shutil.which("go") or "",
                    "version": version,
                    "available": available,
                    "command": configured.get("test") or declared.get("test") or defaults.get("test"),
                    "declared": bool(not configured.get("test") and declared.get("test")),
                    "manifest_root": root,
                }
            )
        entry["tools"] = tools
    return {
        "declared_commands": declared,
        "configured_commands": configured,
        "roots": [roots[key] for key in sorted(roots)],
    }


def discover_manifests(repo: str | Path) -> list[str]:
    repo = Path(repo)
    found: list[str] = []
    for name, _language in MANIFESTS:
        found.extend(str(path.relative_to(repo)) for path in repo.rglob(name))
    return sorted(set(found))


def load_toolchain_run(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    if not path.exists():
        raise ReviewError("config_invalid", f"toolchain file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))
