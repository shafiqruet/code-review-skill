"""Configuration loading, defaults, allowlist, and local state."""

from __future__ import annotations

import copy
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from common import (
    ReviewError,
    glob_match,
    read_json,
    read_yaml,
    write_json,
    collapse_ws,
)
from validate import validate_named

DEFAULTS: dict[str, Any] = {
    "version": 1,
    "target": {
        "kind": "branch",
        "base": "origin/main",
        "head": "HEAD",
        "path_filters": [],
        "linked_issues": [],
    },
    "reviewers": {
        "enabled": ["correctness", "error_concurrency", "test_adequacy", "convention"],
        "verifier": {"enabled": True, "max_disproof_attempts": 3},
    },
    "risk": {"use_codeowners": True, "overrides": []},
    "checks": {"disabled": [], "custom_paths": ["checks/"]},
    "state": {"path": ".code-review/state.json", "reuse_existing": True},
    "budget": {
        "max_reviewer_calls": 60,
        "max_total_input_tokens": 600000,
        "max_wall_clock_seconds": 1800,
        "max_audit_files": 120,
        "max_audit_minutes": 90,
    },
    "severity": {
        "report_at": "minor",
        "block_at": "blocker",
        "confidence": {"report_at": 0.65, "block_at": 0.85},
        "max_findings": 12,
    },
    "scope": {
        "max_files": 200,
        "max_changed_lines": 5000,
        "max_diff_bytes": 1500000,
        "skip_generated": True,
        "skip_vendored": True,
        "skip_lockfiles": True,
    },
    "tooling": {
        "detect": "auto",
        "commands": {
            "format_check": None,
            "lint": None,
            "typecheck": None,
            "test": None,
        },
        "timeout_seconds": 900,
        "execute_project_code": False,
    },
    # v1.5 Advanced Analysis Tier (§18). Declared here so config validation and
    # the report contract exist before any layer executes; no consumer reads
    # these keys until the corresponding §18 layer ships, and each layer runs
    # only when its probe succeeds and budget remains (§18.11).
    "advanced": {
        "enabled": "auto",
        "max_total_input_tokens": 1500000,
        "impact": {"mode": "auto", "max_hops": 2, "max_nodes": 200, "lsp_warmup_seconds": 20},
        "dataflow": {"mode": "auto"},
        "mutation": {"mode": "auto", "max_mutants": 150, "max_minutes": 20},
        "unsafe": {"mode": "auto", "safety_min_chars": 40},
        "api_surface": {"mode": "auto"},
        "architecture": {
            "mode": "auto",
            "max_new_transitive": 25,
            "allowed_licenses": ["Apache-2.0", "MIT", "BSD-2-Clause", "BSD-3-Clause", "ISC", "MPL-2.0"],
        },
        "intent": {"mode": "auto", "max_promises": 8},
        "ensemble": {"mode": "auto", "k": 3, "near_block_band": 0.05},
        "re_review": {"mode": "auto"},
        "context": {"mode": "auto", "call_site_window_lines": 12},
    },
    "conventions": {
        "files": ["CLAUDE.md", "AGENTS.md", "CONTRIBUTING.md", ".claude/rules/*.md"],
        "precedence": ["CLAUDE.md", "AGENTS.md", "CONTRIBUTING.md", ".claude/rules/*.md"],
        "codeowners": ["CODEOWNERS", ".github/CODEOWNERS", "docs/CODEOWNERS"],
        "quote_rule": True,
    },
    "suppression": {
        "inline_marker": "code-review: ignore",
        "allowlist_file": ".code-review-allowlist.yaml",
        "max_allowlist_entries": 200,
    },
    "focus": [],
    "output": {"formats": ["json", "markdown"], "dir": ".code-review/runs", "post_comment": False},
}


def default_config() -> dict[str, Any]:
    return copy.deepcopy(DEFAULTS)


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def find_config(repo: str | Path, explicit: str | None = None) -> Path | None:
    if explicit:
        path = Path(explicit)
        if not path.exists():
            raise ReviewError("config_invalid", f"config not found: {explicit}")
        return path
    candidate = Path(repo) / ".code-review.yaml"
    return candidate if candidate.exists() else None


def load_config(repo: str | Path, explicit: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Load config with defaults; return (merged, raw user overrides)."""
    path = find_config(repo, explicit)
    user: dict[str, Any] = {}
    if path:
        loaded = read_yaml(path)
        if loaded is None:
            loaded = {}
        if not isinstance(loaded, dict):
            raise ReviewError("config_invalid", f"{path}: top level must be a mapping")
        user = loaded
    merged = deep_merge(default_config(), user)
    errors = validate_named(merged, "config-1.0.json")
    if errors:
        raise ReviewError("config_invalid", "; ".join(errors))
    return merged, user


def config_snapshot(config: dict[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(config)


def load_allowlist(repo: str | Path, config: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Load and validate the allowlist.

    Returns (valid_entries, errors). Errors use the report error shape.
    """
    path = Path(repo) / config["suppression"]["allowlist_file"]
    if not path.exists():
        return [], []
    raw = read_yaml(path)
    errors: list[dict[str, Any]] = []
    if not isinstance(raw, dict):
        return [], [
            {
                "phase": "gather",
                "code": "suppression_invalid",
                "message": f"{path.name}: top level must be a mapping",
                "retryable": False,
            }
        ]
    entries = raw.get("entries", [])
    if not isinstance(entries, list):
        return [], [
            {
                "phase": "gather",
                "code": "suppression_invalid",
                "message": f"{path.name}: entries must be a list",
                "retryable": False,
            }
        ]
    if len(entries) > config["suppression"]["max_allowlist_entries"]:
        raise ReviewError(
            "suppression_invalid",
            f"allowlist has {len(entries)} entries, over the {config['suppression']['max_allowlist_entries']} limit",
        )
    valid: list[dict[str, Any]] = []
    today = date.today()
    for index, entry in enumerate(entries):
        label = f"allowlist entry {index + 1}"
        if not isinstance(entry, dict):
            errors.append(
                {
                    "phase": "gather",
                    "code": "suppression_invalid",
                    "message": f"{label}: not a mapping",
                    "retryable": False,
                }
            )
            continue
        schema_errors = validate_named({"version": 1, "entries": [entry]}, "allowlist-1.0.json")
        if schema_errors:
            errors.append(
                {
                    "phase": "gather",
                    "code": "suppression_invalid",
                    "message": f"{label}: {'; '.join(schema_errors)}",
                    "retryable": False,
                }
            )
            continue
        if not entry.get("reason"):
            errors.append(
                {
                    "phase": "gather",
                    "code": "suppression_invalid",
                    "message": f"{label}: missing reason",
                    "retryable": False,
                }
            )
            continue
        if entry.get("expires"):
            try:
                expires = date.fromisoformat(str(entry["expires"]))
            except ValueError:
                errors.append(
                    {
                        "phase": "gather",
                        "code": "suppression_invalid",
                        "message": f"{label}: invalid expires {entry['expires']!r}",
                        "retryable": False,
                    }
                )
                continue
            if expires < today:
                errors.append(
                    {
                        "phase": "gather",
                        "code": "suppression_invalid",
                        "message": f"{label}: expired on {expires.isoformat()}",
                        "retryable": False,
                    }
                )
                continue
        if not entry.get("fingerprint") and not (entry.get("check_id") and entry.get("path_glob")):
            errors.append(
                {
                    "phase": "gather",
                    "code": "suppression_invalid",
                    "message": f"{label}: needs fingerprint or check_id + path_glob",
                    "retryable": False,
                }
            )
            continue
        valid.append(entry)
    return valid, errors


def is_allowlisted(finding: dict[str, Any], entries: list[dict[str, Any]]) -> dict[str, Any] | None:
    today = date.today().isoformat()
    for entry in entries:
        expires = entry.get("expires")
        if expires and str(expires) < today:
            continue
        if entry.get("fingerprint") and entry["fingerprint"] == finding.get("fingerprint"):
            return entry
        check_id = entry.get("check_id")
        glob = entry.get("path_glob")
        if check_id and glob:
            path = finding.get("location", {}).get("file", "")
            if finding.get("check_id") == check_id and glob_match(glob, path):
                return entry
    return None


def state_path(repo: str | Path, config: dict[str, Any]) -> Path:
    return Path(repo) / config["state"]["path"]


def load_state(repo: str | Path, config: dict[str, Any]) -> dict[str, Any]:
    path = state_path(repo, config)
    if not path.exists():
        return {"version": 1, "findings": {}, "runs": {}}
    state = read_json(path)
    if not isinstance(state, dict):
        return {"version": 1, "findings": {}, "runs": {}}
    state.setdefault("version", 1)
    state.setdefault("findings", {})
    state.setdefault("runs", {})
    return state


def save_state(repo: str | Path, config: dict[str, Any], state: dict[str, Any]) -> None:
    state["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    write_json(state_path(repo, config), state)


def record_dismissal(
    repo: str | Path, config: dict[str, Any], finding_id: str, reason: str
) -> dict[str, Any]:
    if not reason or not collapse_ws(reason):
        raise ReviewError("suppression_invalid", "dismissal requires a non-empty --reason")
    state = load_state(repo, config)
    matched_key = None
    for key, entry in state["findings"].items():
        if key == finding_id or entry.get("finding_id") == finding_id:
            matched_key = key
            break
    if matched_key is None:
        raise ReviewError("config_invalid", f"unknown finding id: {finding_id}")
    state["findings"][matched_key]["outcome"] = "dismissed"
    state["findings"][matched_key]["reason"] = reason
    state["findings"][matched_key]["dismissed_at"] = datetime.now(timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    save_state(repo, config, state)
    return state["findings"][matched_key]
