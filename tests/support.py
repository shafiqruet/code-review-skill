"""Shared test helpers: temporary repositories and a deterministic report."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


def init_repo(tmp: Path) -> None:
    git(tmp, "init", "-q")
    git(tmp, "config", "user.email", "test@example.com")
    git(tmp, "config", "user.name", "Test User")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def make_branch_repo(tmp: Path, base_source: str, head_source: str, agents: str | None = None) -> dict[str, str]:
    init_repo(tmp)
    write(tmp / "src/lib.rs", base_source)
    if agents is not None:
        write(tmp / "AGENTS.md", agents)
    git(tmp, "add", ".")
    git(tmp, "commit", "-qm", "base")
    base = git(tmp, "rev-parse", "HEAD")
    git(tmp, "checkout", "-qb", "feature")
    write(tmp / "src/lib.rs", head_source)
    git(tmp, "commit", "--allow-empty", "-qam", "feat: add behavior")
    head = git(tmp, "rev-parse", "HEAD")
    return {"base": base, "head": head}


def make_report(secret: str | None = None) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Build a deterministic report from a confirmed test-adequacy finding.

    `secret` plants a credential in the finding so a test can assert that the
    render redacts it and counts the redaction.
    """
    from config import default_config
    from render_report import build_report
    from score import apply_cap, candidate_to_finding, verdict_for

    manifest = {
        "run_id": "2026-01-01T00-00-00Z-abcdef0",
        "head_sha": "2" * 40,
        "base_sha": "1" * 40,
        "diff_hash": "sha256:" + "a" * 64,
        "skill_version": "0.1.0",
        "check_pack_version": "1.0.0",
        "started_at": "2026-01-01T00:00:00Z",
        "target": {"kind": "branch", "base_ref": "origin/main", "head_ref": "HEAD"},
        "injection_attempts": 0,
    }
    resolved = {"kind": "branch", "base_sha": "1" * 40, "head_sha": "2" * 40, "meta": {}}
    triage_value = {
        "reviewers": ["test_adequacy"],
        "chunks": [{"chunk_id": "c01", "files": ["src/lib.rs"], "risk": "medium", "changed_lines": 2}],
        "risk_tier": "medium",
        "confidence_floor": 0.65,
        "brief": {
            "size_category": "small",
            "changed_lines": 2,
            "review_order": "c01",
            "estimated_review_minutes": 1,
        },
        "signals": ["no_test_changes"],
    }
    config = default_config()
    context = {
        "repo": ".",
        "base_sha": "1" * 40,
        "config": config,
        "tool_records": [
            {
                "tool": "clippy",
                "rule_id": "clippy::dead_code",
                "path": "src/lib.rs",
                "line_start": 3,
                "line_end": 3,
                "severity_raw": "warning",
                "message": "function is never used",
                "in_diff": True,
                "tool_exit": "findings",
                "fingerprint": "sha256:" + "b" * 64,
            }
        ],
        "history": {},
        "degraded_files": [],
        "risk_by_path": {"src/lib.rs": "medium"},
        "risk_tier": "medium",
        "confidence_floor": 0.65,
        "state": {},
        "duplicate_fingerprints": set(),
        "quote_matches": {},
        "context_read": True,
    }
    candidate = {
        "check_id": "CR-TST-001",
        "title": "New behavior has no regression test",
        "severity": "minor",
        "confidence": 0.80,
        "dimension": "test_adequacy",
        "location": {
            "file": "src/lib.rs",
            "line_start": 3,
            "line_end": 3,
            "side": "RIGHT",
            "commit_sha": "2" * 40,
        },
        "code_quote": "pub fn double() -> u32 { 2 }",
        "explanation": "The new public function is added without a test that calls it.",
        "trigger_scenario": "Invert the return value to 3; the suite still passes because no test calls double().",
        "impact": "A regression in double() will not be caught by CI.",
        "suggested_fix": {"summary": "Add a test that asserts double() returns 2.", "patch": None},
        "convention_citation": None,
        "verifier": {
            "outcome": "confirmed",
            "strength": 0.85,
            "evidence": "invariant",
            "notes": "Quote matches; line is new; no test references; no tool duplicate; intent silent.",
        },
        "detected_by": ["test_adequacy"],
        "created_at": "2026-01-01T00:00:00Z",
        "fingerprint": "",
        "finding_id": "",
        "blocking": False,
        "displayed": True,
    }
    if secret:
        candidate["explanation"] = f"{candidate['explanation']} Leaked value: {secret}"

    from common import fingerprint

    candidate["fingerprint"] = fingerprint(
        candidate["check_id"], "src/lib.rs", "fn double", candidate["code_quote"]
    )
    candidate["finding_id"] = "F-" + candidate["fingerprint"].split(":")[1][:12]
    context["quote_matches"][candidate["fingerprint"]] = True
    catalog = {
        "CR-TST-001": {
            "id": "CR-TST-001",
            "dimension": "test_adequacy",
            "default_severity": "minor",
        }
    }
    finding = candidate_to_finding(candidate, context, catalog["CR-TST-001"], "2026-01-01T00:00:00Z")
    finding["risk_tier"] = "medium"
    findings, _overflow = apply_cap([finding], 12)
    scored = {"findings": findings, "suppressed": [], "dropped": [], "errors": []}
    files = [
        {
            "path": "src/lib.rs",
            "classification": "source",
            "added_lines": 2,
            "removed_lines": 0,
            "hunks": [],
        }
    ]
    tool_result = {
        "tools": [],
        "records": context["tool_records"],
        "tests": {"ran": False, "passed": 0, "failed": 0, "skipped": 0, "note": "test execution disabled"},
    }
    report = build_report(
        manifest,
        resolved,
        {"verdict": "eligible", "reasons": []},
        triage_value,
        scored,
        tool_result,
        files,
        mode="full",
        partial=False,
        finished_at="2026-01-01T00:00:01Z",
        dimensions=["test_adequacy"],
    )
    return report, manifest, triage_value
