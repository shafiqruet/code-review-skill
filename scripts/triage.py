"""Triage: classify the change, assign risk, select reviewers, order chunks."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from common import glob_match, is_test_path, max_risk

REVIEWER_DIMENSIONS = {
    "correctness": ["correctness"],
    "error_concurrency": ["error_handling", "concurrency"],
    "api_compat": ["api_compatibility"],
    "test_adequacy": ["test_adequacy"],
    "convention": ["convention"],
    "docs": ["documentation"],
    "history": ["correctness", "error_handling"],
}

ERROR_CONCURRENCY_RE = re.compile(
    r"\b(unwrap|expect|panic!|Result<|Option<|try\b|except\b|throw\b|raise\b|Mutex|RwLock|Arc<|Rc<|spawn|async|await|thread|channel|unsafe|lock\(|select!|go func|defer)\b"
)
API_RE = re.compile(
    r"^\s*(pub\s+(fn|struct|enum|trait|mod|use|const|type)|export\s+(default\s+)?(function|class|const|type|interface)|func\s+[A-Z]|def\s+[a-z_]+\s*\(|@app\.(route|get|post|put|delete)|route\(|#[a-z]+\()"
)
def _is_test(path: str) -> bool:
    return is_test_path(path)


def _is_docs(path: str) -> bool:
    lower = path.lower()
    return lower.startswith(("docs/", "doc/")) or lower.endswith((".md", ".rst", ".adoc", ".txt"))


def _path_tier(path: str, profile: str = "portable") -> str:
    lower = path.replace("\\", "/").lower()
    if _is_docs(lower):
        return "low"
    if re.search(r"(^|/)(migrations?|auth|payments?|crypto|security)(/|$)", lower):
        return "critical"
    if re.search(r"(^|/)(lib\.rs|state\.rs|gates\.rs|main\.rs)$", lower):
        return "critical"
    if _is_test(lower) or lower.startswith(("scripts/", "tools/")):
        return "medium"
    if lower.startswith((".github/", ".gitlab/", "ci/", "checks/")):
        return "high"
    if lower.startswith(("src/", "lib/", "app/", "internal/", "pkg/", "core/")):
        return "high"
    if lower.startswith(("src/desktop/", "desktop/")):
        return "high"
    return "medium"


def _size_tier(changed_lines: int) -> str:
    if changed_lines <= 50:
        return "low"
    if changed_lines <= 250:
        return "medium"
    if changed_lines <= 800:
        return "high"
    return "critical"


def _public_surface(files: list[dict[str, Any]]) -> str:
    for record in files:
        for hunk in record.get("hunks", []):
            for line in hunk.get("lines", []):
                if line.get("type") != "added":
                    continue
                text = line.get("text", "")
                if API_RE.match(text):
                    if any(token in text for token in ("Serialize", "Deserialize", "serde", "schema", "openapi")):
                        return "critical"
                    return "high"
    return "low"


def classify_change(commits: list[dict[str, Any]], meta: dict[str, Any], files: list[dict[str, Any]]) -> tuple[str, str]:
    subject = (meta.get("title") or "")
    subjects = " ".join((meta.get("title") or "", *(commit.get("subject", "") for commit in commits)))
    classes = [record.get("classification") for record in files]
    if classes and all(item == "docs" for item in classes):
        return "docs", "all changed paths are docs"
    if classes and all(item == "test" for item in classes):
        return "test", "all changed paths are tests"
    if classes and all(item in {"config", "ci"} for item in classes):
        return "config", "all changed paths are config/CI"
    if re.search(r"(?i)\b(fix|bug|regression|hotfix)\b", subjects):
        return "bugfix", "commit/title contains a fix signal"
    if re.search(r"(?i)^(chore|build|ci|style|refactor|test)\b", subject):
        if "refactor" in subject.lower():
            return "refactor", "title starts with refactor"
        return "config", "title is a maintenance change"
    if re.search(r"(?i)\b(add|feat|feature|implement|support|introduce)\b", subjects):
        return "feature", "commit/title contains a feature signal"
    return "feature", "ambiguous"


def _semver(value: str) -> tuple[int, ...]:
    parts = []
    for item in str(value).split("."):
        digits = re.match(r"\d+", item)
        parts.append(int(digits.group(0)) if digits else 0)
    return tuple(parts)


def select_reviewers(
    files: list[dict[str, Any]],
    conventions: dict[str, Any],
    config: dict[str, Any],
    raw_user: dict[str, Any],
    risk_tier: str,
    version: str = "0.1.0",
) -> list[str]:
    explicit = raw_user.get("reviewers", {}).get("enabled")
    docs_only = files and all(record.get("classification") == "docs" for record in files)
    if explicit is not None:
        selected = list(explicit)
    else:
        selected = [] if docs_only else ["correctness"]
        added_text = "\n".join(
            line.get("text", "")
            for record in files
            for hunk in record.get("hunks", [])
            for line in hunk.get("lines", [])
            if line.get("type") in {"added", "removed"}
        )
        if ERROR_CONCURRENCY_RE.search(added_text):
            selected.append("error_concurrency")
        if any(record.get("classification") == "source" for record in files):
            selected.append("test_adequacy")
        if conventions.get("rules"):
            selected.append("convention")
        if API_RE.search(added_text):
            selected.append("api_compat")
        if docs_only or any(record.get("classification") == "docs" for record in files):
            selected.append("docs")
        if risk_tier in {"high", "critical"} and _semver(version) >= (2, 0, 0):
            selected.append("history")
    # Focus narrows reviewers; it never widens scope.
    focus = config.get("focus") or []
    if focus:
        allowed = set()
        focus_map = {
            "correctness": ["correctness"],
            "error_handling": ["error_concurrency"],
            "concurrency": ["error_concurrency"],
            "resources": ["error_concurrency"],
            "performance": ["correctness"],
            "api_compat": ["api_compat"],
            "tests": ["test_adequacy"],
            "design": ["correctness"],
            "docs": ["docs"],
            "conventions": ["convention"],
            "security": ["correctness", "error_concurrency"],
        }
        for item in focus:
            allowed.update(focus_map.get(item, []))
        selected = [reviewer for reviewer in selected if reviewer in allowed]
    if not selected and explicit is None and not focus:
        selected = ["docs"] if docs_only else ["correctness"]
    return sorted(set(selected), key=lambda name: list(REVIEWER_DIMENSIONS).index(name))


def _chunks(files: list[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for record in files:
        path = record.get("path", "")
        directory = str(Path(path).parent)
        # Nearest module boundary: a directory containing a manifest marker.
        groups.setdefault(directory if directory != "." else "root", []).append(record)
    chunks: list[dict[str, Any]] = []
    index = 1
    for directory, records in sorted(groups.items()):
        records.sort(key=lambda item: item.get("path", ""))
        current: list[dict[str, Any]] = []
        lines = 0
        for record in records:
            record_lines = record.get("added_lines", 0) + record.get("removed_lines", 0)
            if current and (len(current) >= 25 or lines + record_lines > 800):
                chunks.append(
                    {
                        "chunk_id": f"c{index:02d}",
                        "module": directory,
                        "files": [item.get("path") for item in current],
                        "changed_lines": lines,
                        "risk": max((item.get("risk_tier", "low") for item in current), key=lambda x: {"low": 0, "medium": 1, "high": 2, "critical": 3}.get(x, 0)),
                    }
                )
                index += 1
                current = []
                lines = 0
            current.append(record)
            lines += record_lines
        if current:
            chunks.append(
                {
                    "chunk_id": f"c{index:02d}",
                    "module": directory,
                    "files": [item.get("path") for item in current],
                    "changed_lines": lines,
                    "risk": max((item.get("risk_tier", "low") for item in current), key=lambda x: {"low": 0, "medium": 1, "high": 2, "critical": 3}.get(x, 0)),
                }
            )
            index += 1
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    chunks.sort(key=lambda item: (order.get(item["risk"], 9), -item["changed_lines"], item["chunk_id"]))
    return chunks


def triage(
    files: list[dict[str, Any]],
    commits: list[dict[str, Any]],
    meta: dict[str, Any],
    conventions: dict[str, Any],
    config: dict[str, Any],
    raw_user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    raw_user = raw_user or {}
    classification, classification_reason = classify_change(commits, meta, files)
    path_tier = "low"
    size_tier = "low"
    public_tier = "low"
    reasons: list[str] = []
    overrides = config.get("risk", {}).get("overrides", [])
    for record in files:
        tier = _path_tier(record.get("path", ""))
        for override in overrides:
            if glob_match(str(override.get("path_glob", "")), record.get("path", "")):
                tier = max_risk(tier, override.get("tier", tier))
        record["risk_tier"] = tier
        if record.get("risk_tier") == "critical":
            reasons.append(f"critical path: {record.get('path')}")
        changed = record.get("added_lines", 0) + min(record.get("removed_lines", 0), 50)
        record_size = _size_tier(changed)
        record["size_tier"] = record_size
        path_tier = max_risk(path_tier, record["risk_tier"])
        size_tier = max_risk(size_tier, record_size)
    public_tier = _public_surface(files)
    if public_tier != "low":
        reasons.append(f"public surface change: {public_tier}")
    if size_tier != "low":
        reasons.append(f"change size: {size_tier}")
    risk_tier = max_risk(max_risk(path_tier, size_tier), public_tier)
    if not reasons:
        reasons.append(f"default path profile: {path_tier}")

    signals: list[str] = []
    source_changed = any(record.get("classification") == "source" for record in files)
    test_changed = any(record.get("classification") == "test" for record in files)
    total_lines = sum(record.get("added_lines", 0) + record.get("removed_lines", 0) for record in files)
    if source_changed and not test_changed:
        signals.append("no_test_changes")
    if total_lines > 400:
        signals.append("oversized_diff")

    reviewers = select_reviewers(files, conventions, config, raw_user, risk_tier)
    confidence_floor = config["severity"]["confidence"]["report_at"]
    floor_reason = f"config report_at {confidence_floor}"
    if risk_tier == "critical":
        confidence_floor = round(min(1.0, confidence_floor + 0.05), 2)
        floor_reason = f"critical risk bump from {config['severity']['confidence']['report_at']} to {confidence_floor}"

    chunks = _chunks(files, config)
    if total_lines < 100:
        size_category = "small"
    elif total_lines <= 400:
        size_category = "medium"
    elif total_lines <= 1000:
        size_category = "large"
    else:
        size_category = "oversized"
    estimated = max(1, round(total_lines / 40))
    review_order = [chunk["chunk_id"] + ":" + ",".join(chunk["files"]) for chunk in chunks]
    brief = {
        "size_category": size_category,
        "changed_lines": total_lines,
        "review_order": " → ".join(chunk["chunk_id"] for chunk in chunks),
        "estimated_review_minutes": estimated,
    }
    return {
        "classification": classification,
        "classification_reason": classification_reason,
        "risk_tier": risk_tier,
        "reviewers": reviewers,
        "chunk_order": [chunk["chunk_id"] for chunk in chunks],
        "chunks": chunks,
        "confidence_floor": confidence_floor,
        "confidence_floor_reason": floor_reason,
        "reasons": reasons,
        "signals": signals,
        "brief": brief,
        "total_changed_lines": total_lines,
        "docs_only": bool(files) and all(record.get("classification") == "docs" for record in files),
    }
