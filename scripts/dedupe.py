"""Fingerprints, within-run merges, and cross-run state (§8.3)."""

from __future__ import annotations

import re
from typing import Any

from common import fingerprint, jaccard, quote_norm, severity_at_least

FINGERPRINT_MARKER_RE = re.compile(r"code-review fingerprint=(sha256:[0-9a-f]{64})")


def ranges_overlap(a: dict[str, Any], b: dict[str, Any]) -> bool:
    left = a.get("location", {})
    right = b.get("location", {})
    if left.get("file") != right.get("file"):
        return False
    a_start = left.get("line_start", 0)
    a_end = left.get("line_end", a_start)
    b_start = right.get("line_start", 0)
    b_end = right.get("line_end", b_start)
    return a_start <= b_end and b_start <= a_end


def merge_candidates(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge pre-verification candidates by provisional fingerprint.

    The merge keeps one location, the strongest proposed severity and
    confidence, and the union of reviewers. Verification happens once, on the
    merged candidate.
    """
    merged: list[dict[str, Any]] = []
    for candidate in candidates:
        target = None
        for existing in merged:
            if (
                existing.get("check_id") == candidate.get("check_id")
                and existing.get("location", {}).get("file") == candidate.get("location", {}).get("file")
                and (
                    existing.get("fingerprint") == candidate.get("fingerprint")
                    or jaccard(
                        quote_norm(existing.get("code_quote", "")),
                        quote_norm(candidate.get("code_quote", "")),
                    )
                    >= 0.80
                )
                and ranges_overlap(existing, candidate)
            ):
                target = existing
                break
        if target is None:
            merged.append(candidate)
            continue
        target["detected_by"] = sorted(set(target.get("detected_by", []) + candidate.get("detected_by", [])))
        if severity_at_least(candidate.get("severity", "minor"), target.get("severity", "minor")):
            target["severity"] = candidate.get("severity", target["severity"])
        target["confidence"] = max(float(target.get("confidence", 0.0)), float(candidate.get("confidence", 0.0)))
        outcome_rank = {"confirmed": 3, "needs_context": 2, "pending": 1, "refuted": 0}
        target_outcome = (target.get("verifier") or {}).get("outcome")
        candidate_outcome = (candidate.get("verifier") or {}).get("outcome")
        if outcome_rank.get(candidate_outcome, 0) >= outcome_rank.get(target_outcome, 0):
            if candidate.get("verifier"):
                target["verifier"] = candidate["verifier"]
    return merged


def merge_verified(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge duplicate confirmed findings after verification.

    A refuted duplicate never drags a confirmed twin out because this runs on
    the confirmed list only.
    """
    merged: list[dict[str, Any]] = []
    for finding in findings:
        target = None
        for existing in merged:
            if (
                existing.get("check_id") == finding.get("check_id")
                and existing.get("fingerprint") == finding.get("fingerprint")
                and ranges_overlap(existing, finding)
                and jaccard(
                    quote_norm(existing.get("code_quote", "")),
                    quote_norm(finding.get("code_quote", "")),
                )
                >= 0.80
            ):
                target = existing
                break
        if target is None:
            merged.append(finding)
            continue
        target["detected_by"] = sorted(set(target.get("detected_by", []) + finding.get("detected_by", [])))
        if severity_at_least(finding.get("severity", "minor"), target.get("severity", "minor")):
            target["severity"] = finding.get("severity", target["severity"])
        target["confidence"] = max(float(target.get("confidence", 0.0)), float(finding.get("confidence", 0.0)))
    return merged


def ensure_fingerprint(finding: dict[str, Any]) -> dict[str, Any]:
    if not finding.get("fingerprint"):
        anchor = finding.get("anchor") or "file-root"
        path = finding.get("_fingerprint_path") or finding.get("location", {}).get("file", "")
        finding["fingerprint"] = fingerprint(
            finding.get("check_id", "CR-COR-000"), path, anchor, finding.get("code_quote", "")
        )
    if not finding.get("finding_id"):
        finding["finding_id"] = "F-" + finding["fingerprint"].split(":", 1)[-1][:12]
    return finding


def existing_comment_fingerprints(comments: list[dict[str, Any]]) -> set[str]:
    found: set[str] = set()
    for comment in comments:
        for match in FINGERPRINT_MARKER_RE.finditer(comment.get("body", "")):
            found.add(match.group(1))
    return found


def apply_state(
    findings: list[dict[str, Any]],
    state: dict[str, Any],
    duplicate_fingerprints: set[str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Apply §8.3 cross-run rules; return (kept, suppressed)."""
    duplicate_fingerprints = duplicate_fingerprints or set()
    kept: list[dict[str, Any]] = []
    suppressed: list[dict[str, Any]] = []
    prior = state.get("findings", {})
    for finding in findings:
        fp = finding["fingerprint"]
        entry = prior.get(fp) or prior.get(finding.get("finding_id", ""))
        finding["reopened"] = False
        if fp in duplicate_fingerprints:
            suppressed.append(
                {
                    "fingerprint": fp,
                    "check_id": finding.get("check_id"),
                    "reason": "duplicate_existing_comment",
                    "notes": "a review comment with this fingerprint already exists",
                }
            )
            continue
        if entry:
            outcome = entry.get("outcome")
            if outcome == "dismissed":
                prior_line = entry.get("line_start")
                current_line = finding.get("location", {}).get("line_start")
                if prior_line is None or prior_line == current_line:
                    suppressed.append(
                        {
                            "fingerprint": fp,
                            "check_id": finding.get("check_id"),
                            "reason": "dismissed_previously",
                            "notes": entry.get("reason", ""),
                        }
                    )
                    continue
                finding["reopened"] = True
            if outcome == "fixed":
                finding["reopened"] = True
            elif outcome == "confirmed":
                suppressed.append(
                    {
                        "fingerprint": fp,
                        "check_id": finding.get("check_id"),
                        "reason": "unchanged_since_last_review",
                        "notes": "quoted code is unchanged since the prior review",
                    }
                )
                continue
        kept.append(finding)
    return kept, suppressed


def update_state(
    state: dict[str, Any],
    findings: list[dict[str, Any]],
    run_id: str,
    manifest: dict[str, Any],
    status: str = "completed",
    partial: bool = False,
    reviewed_paths: set[str] | None = None,
) -> dict[str, Any]:
    from common import now_utc

    at = now_utc()
    for finding in findings:
        fp = finding["fingerprint"]
        entry = state.setdefault("findings", {}).setdefault(fp, {})
        entry["finding_id"] = finding.get("finding_id")
        entry["check_id"] = finding.get("check_id")
        entry["path"] = finding.get("location", {}).get("file")
        entry["severity"] = finding.get("severity")
        entry["line_start"] = finding.get("location", {}).get("line_start")
        entry["outcome"] = "confirmed"
        entry["first_seen"] = entry.get("first_seen", at)
        entry["last_seen"] = at
        entry["last_run_id"] = run_id
    current = {finding["fingerprint"] for finding in findings}
    for fingerprint, entry in state.setdefault("findings", {}).items():
        if (
            fingerprint not in current
            and entry.get("outcome") == "confirmed"
            and entry.get("last_run_id") != run_id
            and not partial
            and (reviewed_paths is None or entry.get("path") in reviewed_paths)
        ):
            entry["outcome"] = "fixed"
            entry["fixed_at"] = at
    state.setdefault("runs", {})[run_id] = {
        "head_sha": manifest.get("head_sha"),
        "diff_hash": manifest.get("diff_hash"),
        "finished_at": at,
        "status": status,
    }
    return state
