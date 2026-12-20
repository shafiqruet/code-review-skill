"""Fusion score, gates, ranking, and caps (§7.6, §8)."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from common import (
    DIMENSION_CEILING,
    SEVERITY_WEIGHT,
    collapse_ws,
    is_test_path,
    max_severity,
    min_severity,
    now_utc,
    severity_at_least,
)
from dedupe import apply_state, ensure_fingerprint, merge_verified
from parse_diff import line_is_changed
from run_tools import tool_corroboration
from validate import read_side, validate_finding, validate_named

WEIGHTS = {"E": 0.35, "T": 0.30, "H": 0.10, "L": 0.25}
DATA_LOSS_RE = re.compile(
    r"(?i)\b(data loss|data corruption|corrupt|authz|authorization bypass|every consumer|broken public contract|session lost|credential|leak)\b"
)


def clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def evidence_score(candidate: dict[str, Any], quote_matches: bool, context_read: bool) -> float:
    """E from §7.6: quote 0.40, trigger 0.25, context 0.15, mechanism 0.20."""
    score = 0.0
    if quote_matches:
        score += 0.40
    trigger = collapse_ws(candidate.get("trigger_scenario", ""))
    # A hedged or generic trigger earns nothing; a named input/sequence earns
    # the full sub-score.
    hedged = re.search(r"(?i)\b(might|could|possibly|may|perhaps|looks like|seems)\b", trigger)
    if trigger and not hedged and len(trigger) >= 15:
        score += 0.25
    if context_read:
        score += 0.15
    impact = collapse_ws(candidate.get("impact", ""))
    explanation = collapse_ws(candidate.get("explanation", ""))
    if len(impact) >= 10 and len(explanation) >= 20:
        score += 0.20
    return clamp01(score)


def history_prior(candidate: dict[str, Any], history: dict[str, Any]) -> float:
    path = candidate.get("location", {}).get("file", "")
    record = (history or {}).get("files", {}).get(path, {})
    fixes = record.get("fix_commits", []) if isinstance(record, dict) else []
    if not fixes:
        return 0.0
    for fix in fixes:
        try:
            when = datetime.fromisoformat(str(fix.get("date", "")).replace("Z", "+00:00"))
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            age_days = (datetime.now(timezone.utc) - when).days
        except Exception:  # noqa: BLE001 - an undated fix is still history, but not recent
            continue
        if age_days <= 90:
            return 1.0
    return 0.50


def reviewer_confidence(candidate: dict[str, Any], degraded: bool = False) -> float:
    value = float(candidate.get("confidence", 0.0) or 0.0)
    ceiling = DIMENSION_CEILING.get(candidate.get("dimension", "correctness"), 0.60)
    value = min(value, ceiling)
    if degraded:
        value = min(value, 0.60)
    return clamp01(value)


def adjust_severity(candidate: dict[str, Any], catalog_entry: dict[str, Any] | None) -> str:
    severity = candidate.get("severity", "minor")
    default = (catalog_entry or {}).get("default_severity")
    if default:
        severity = max_severity(severity, default)
    text = " ".join(
        str(candidate.get(key, "")) for key in ("title", "explanation", "impact", "trigger_scenario")
    )
    path = candidate.get("location", {}).get("file", "")
    if DATA_LOSS_RE.search(text):
        severity = max_severity(severity, "major")
    # Rule 2: unreachable/test-only/comment-only caps at minor.
    if is_test_path(path) or "unreachable" in text.lower() or "comment-only" in text.lower():
        severity = min_severity(severity, "minor")
    # Rule 3: missing test or stale docstring caps at minor.
    if candidate.get("check_id", "").startswith(("CR-TST-", "CR-DOC-")):
        severity = min_severity(severity, "minor")
    if candidate.get("check_id", "").startswith("CR-CMP-"):
        severity = min_severity(severity, "minor")
    return severity


def _patch_matches_content(content: str, hunk_lines: list[str], old_start: int) -> bool:
    content_lines = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    index = old_start - 1
    for line in hunk_lines:
        if line.startswith("\\"):
            continue
        if line.startswith((" ", "-")):
            if index < 0 or index >= len(content_lines):
                return False
            if content_lines[index].rstrip("\r") != line[1:].rstrip("\r"):
                return False
            index += 1
    return True


def validate_suggestion(
    finding: dict[str, Any], content: str | None = None
) -> tuple[dict[str, Any], str | None]:
    suggestion = finding.get("suggested_fix") or {}
    patch = suggestion.get("patch")
    if patch is None:
        return finding, None
    file = finding.get("location", {}).get("file", "")
    lines = patch.split("\n")
    if not any(line.startswith("--- ") for line in lines) or not any(line.startswith("+++ ") for line in lines):
        suggestion["patch"] = None
        return finding, "patch missing headers"
    if sum(1 for line in lines if line.startswith("@@")) != 1:
        suggestion["patch"] = None
        return finding, "patch must contain exactly one hunk"
    if not any(line == f"--- a/{file}" for line in lines) or not any(line == f"+++ b/{file}" for line in lines):
        suggestion["patch"] = None
        return finding, "patch headers must name location.file"
    hunk = next(line for line in lines if line.startswith("@@"))
    hunk_match = re.match(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", hunk)
    if not hunk_match:
        suggestion["patch"] = None
        return finding, "patch hunk header is malformed"
    old_start = int(hunk_match.group(1))
    new_start = int(hunk_match.group(3))
    new_count = int(hunk_match.group(4) or "1")
    line_start = int(finding.get("location", {}).get("line_start", 0) or 0)
    if line_start and not (new_start <= line_start <= new_start + max(new_count - 1, 0)):
        suggestion["patch"] = None
        return finding, "patch hunk does not cover the cited line"
    if content is not None:
        hunk_index = lines.index(hunk)
        if not _patch_matches_content(content, lines[hunk_index + 1 :], old_start):
            suggestion["patch"] = None
            return finding, "patch context does not match the cited file"
    changed = sum(1 for line in lines if line.startswith(("+", "-")) and not line.startswith(("+++", "---")))
    if changed > 40:
        suggestion["patch"] = None
        return finding, "patch changes more than 40 lines"
    context = sum(1 for line in lines if line.startswith(" "))
    if context < 3:
        suggestion["patch"] = None
        return finding, "patch needs at least three context lines"
    return finding, None


def candidate_to_finding(
    candidate: dict[str, Any],
    context: dict[str, Any],
    catalog_entry: dict[str, Any] | None,
    created_at: str | None = None,
) -> dict[str, Any]:
    finding = dict(candidate)
    finding.setdefault("scope", "diff")
    finding.setdefault("convention_citation", None)
    finding.setdefault("blocking", False)
    finding.setdefault("reopened", False)
    finding.setdefault("displayed", True)
    finding.setdefault("anchor", "file-root")
    finding.setdefault("created_at", created_at or now_utc())
    finding = ensure_fingerprint(finding)
    finding["severity"] = adjust_severity(finding, catalog_entry)

    quote_ok = bool(context.get("quote_matches", {}).get(finding["fingerprint"], False))
    # A deterministic detector is its own evidence. Missing external tooling
    # degrades model-only reasoning, not a construct the pipeline proved.
    degraded = (
        finding.get("location", {}).get("file") in set(context.get("degraded_files", []))
        and "deterministic" not in (finding.get("detected_by") or [])
    )
    E = evidence_score(finding, quote_ok, context.get("context_read", True))
    T = tool_corroboration(context.get("tool_records", []), finding)
    H = history_prior(finding, context.get("history", {}))
    L = reviewer_confidence(finding, degraded)
    rho = float(finding.get("verifier", {}).get("strength", 0.0) or 0.0)
    raw = WEIGHTS["E"] * E + WEIGHTS["T"] * T + WEIGHTS["H"] * H + WEIGHTS["L"] * L
    confident = clamp01(rho * raw)
    finding["confidence"] = round(confident, 4)
    finding["_score_parts"] = {"E": E, "T": T, "H": H, "L": L, "rho": rho, "raw": raw}
    location = finding.get("location", {})
    content = read_side(
        context.get("repo", "."),
        location.get("file", ""),
        location.get("side", "RIGHT"),
        location.get("commit_sha", ""),
        staged=bool(context.get("staged", False)),
    )
    finding, suggestion_error = validate_suggestion(finding, content=content)
    if suggestion_error:
        finding["_suggestion_error"] = suggestion_error
    block_threshold = context["config"]["severity"]["confidence"]["block_at"]
    block_severity = context["config"]["severity"].get("block_at", "blocker")
    finding["blocking"] = (
        severity_at_least(finding["severity"], block_severity) and confident >= block_threshold
    )
    return finding


def sort_key(finding: dict[str, Any]) -> tuple[Any, ...]:
    risk_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    risk = risk_order.get(finding.get("risk_tier", "low"), 9)
    return (
        -SEVERITY_WEIGHT[finding["severity"]] * float(finding["confidence"]),
        risk,
        finding.get("location", {}).get("file", ""),
        finding.get("location", {}).get("line_start", 0),
        finding.get("check_id", ""),
    )


def apply_cap(findings: list[dict[str, Any]], max_findings: int) -> tuple[list[dict[str, Any]], list[str]]:
    ranked = sorted(findings, key=sort_key)
    displayed_slots = max(0, int(max_findings))
    shown = 0
    for finding in ranked:
        if finding.get("blocking") or finding.get("severity") == "blocker":
            finding["displayed"] = True
            shown += 1
        elif shown < displayed_slots:
            finding["displayed"] = True
            shown += 1
        else:
            finding["displayed"] = False
    overflow = [finding["finding_id"] for finding in ranked if not finding.get("displayed")]
    return ranked, overflow


def verdict_for(
    findings: list[dict[str, Any]],
    partial: bool,
    eligibility_verdict: str,
    needs_context_critical: bool = False,
) -> str | None:
    if eligibility_verdict != "eligible":
        return None
    displayed = [finding for finding in findings if finding.get("displayed")]
    if partial:
        return "needs-human-attention"
    if any(finding.get("severity") == "blocker" or finding.get("blocking") for finding in displayed):
        return "needs-human-attention"
    if needs_context_critical:
        return "needs-human-attention"
    if any(finding.get("severity") in {"major", "minor"} for finding in displayed):
        return "needs-changes"
    return "approve-ready"


def score_candidates(
    candidates: list[dict[str, Any]],
    context: dict[str, Any],
    catalog: dict[str, dict[str, Any]],
    created_at: str | None = None,
) -> dict[str, Any]:
    """Validate, score, gate, dedupe, rank, and cap candidates."""
    config = context["config"]
    errors: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []
    suppressed: list[dict[str, Any]] = []
    confirmed: list[dict[str, Any]] = []

    for candidate in candidates:
        errors_before = validate_named(candidate, "finding-1.0.json")
        if errors_before:
            dropped.append(
                {
                    "fingerprint": candidate.get("fingerprint", ""),
                    "check_id": candidate.get("check_id", ""),
                    "reason": "schema_invalid",
                    "notes": "; ".join(errors_before),
                }
            )
            errors.append(
                {
                    "phase": "review",
                    "code": "schema_invalid",
                    "message": "; ".join(errors_before),
                    "retryable": False,
                }
            )
            continue
        check_id = candidate.get("check_id", "")
        if check_id not in catalog:
            dropped.append(
                {
                    "fingerprint": candidate.get("fingerprint", ""),
                    "check_id": check_id,
                    "reason": "unknown_check",
                    "notes": "check_id is not in the loaded catalog",
                }
            )
            errors.append(
                {
                    "phase": "review",
                    "code": "schema_invalid",
                    "message": f"unknown check {check_id}",
                    "retryable": False,
                }
            )
            continue
        catalog_entry = catalog[check_id]
        if candidate.get("dimension") != catalog_entry.get("dimension"):
            dropped.append(
                {
                    "fingerprint": candidate.get("fingerprint", ""),
                    "check_id": check_id,
                    "reason": "unknown_check",
                    "notes": "dimension does not match the catalog record",
                }
            )
            errors.append(
                {
                    "phase": "review",
                    "code": "schema_invalid",
                    "message": f"check {check_id} dimension {candidate.get('dimension')!r} does not match catalog dimension {catalog_entry.get('dimension')!r}",
                    "retryable": False,
                }
            )
            continue
        # A supplied quote-match result is authoritative: a reviewer that could
        # not match the citation cannot be rescued by a tool score.
        supplied_matches = context.get("quote_matches") or {}
        candidate_fp = candidate.get("fingerprint", "")
        if candidate_fp in supplied_matches and not supplied_matches[candidate_fp]:
            dropped.append(
                {
                    "fingerprint": candidate_fp,
                    "check_id": check_id,
                    "reason": "quote_mismatch",
                    "notes": "the pipeline could not match the quoted code at the cited location",
                }
            )
            errors.append(
                {
                    "phase": "verify",
                    "code": "quote_mismatch",
                    "message": "quoted code does not match the cited file and line",
                    "retryable": False,
                }
            )
            continue
        # A diff finding must cite a changed line on its claimed side.
        location = candidate.get("location", {})
        side = location.get("side", "RIGHT")
        side_ranges = (context.get("changed_ranges") or {}).get(side)
        if (
            context.get("scope", "diff") == "diff"
            and side_ranges is not None
            and not line_is_changed(side_ranges, location.get("file", ""), location.get("line_start", 0))
        ):
            suppressed.append(
                {
                    "fingerprint": candidate.get("fingerprint", ""),
                    "check_id": check_id,
                    "reason": "refuted",
                    "notes": "cited line is not part of the changed ranges on the claimed side",
                }
            )
            continue
        # A citation must match the file before verification.
        finding_errors = validate_finding(
            candidate, context["repo"], context.get("base_sha"), staged=context.get("staged", False)
        )
        if finding_errors:
            reason = "quote_mismatch" if any("quote" in err for err in finding_errors) else "refuted"
            dropped.append(
                {
                    "fingerprint": candidate.get("fingerprint", ""),
                    "check_id": check_id,
                    "reason": reason,
                    "notes": "; ".join(finding_errors),
                }
            )
            if reason == "quote_mismatch":
                errors.append(
                    {
                        "phase": "verify",
                        "code": "quote_mismatch",
                        "message": "; ".join(finding_errors),
                        "retryable": False,
                    }
                )
            continue

        verifier = candidate.get("verifier") or {}
        outcome = verifier.get("outcome", "pending")
        if outcome == "refuted":
            suppressed.append(
                {
                    "fingerprint": candidate["fingerprint"],
                    "check_id": check_id,
                    "reason": "refuted",
                    "notes": verifier.get("notes", ""),
                }
            )
            continue
        if outcome == "pending":
            suppressed.append(
                {
                    "fingerprint": candidate["fingerprint"],
                    "check_id": check_id,
                    "reason": "needs_context",
                    "notes": "candidate was never verified; run the verifier before scoring",
                }
            )
            continue
        if outcome == "needs_context":
            suppressed.append(
                {
                    "fingerprint": candidate["fingerprint"],
                    "check_id": check_id,
                    "reason": "needs_context",
                    "notes": verifier.get("notes", ""),
                }
            )
            continue
        if outcome != "confirmed":
            dropped.append(
                {
                    "fingerprint": candidate["fingerprint"],
                    "check_id": check_id,
                    "reason": "refuted",
                    "notes": f"unknown verifier outcome {outcome}",
                }
            )
            continue

        finding = candidate_to_finding(candidate, context, catalog_entry, created_at)
        finding["risk_tier"] = context.get("risk_by_path", {}).get(
            finding["location"]["file"], context.get("risk_tier", "low")
        )
        # Nits are suppressed below the configured report floor; raising the
        # floor to nit is an explicit opt-in.
        if finding["severity"] == "nit" and not severity_at_least(
            finding["severity"], config["severity"]["report_at"]
        ):
            suppressed.append(
                {
                    "fingerprint": finding["fingerprint"],
                    "check_id": finding["check_id"],
                    "reason": "nit_suppressed",
                    "notes": "nits are below the configured report floor",
                }
            )
            continue
        if not severity_at_least(finding["severity"], config["severity"]["report_at"]):
            suppressed.append(
                {
                    "fingerprint": finding["fingerprint"],
                    "check_id": finding["check_id"],
                    "reason": "below_threshold",
                    "notes": f"severity {finding['severity']} is below {config['severity']['report_at']}",
                }
            )
            continue
        confidence_floor = context.get(
            "confidence_floor", config["severity"]["confidence"]["report_at"]
        )
        if finding["confidence"] < confidence_floor:
            suppressed.append(
                {
                    "fingerprint": finding["fingerprint"],
                    "check_id": finding["check_id"],
                    "reason": "below_threshold",
                    "notes": f"confidence {finding['confidence']} is below {confidence_floor}",
                }
            )
            continue
        confirmed.append(finding)

    confirmed = merge_verified(confirmed)
    confirmed, state_suppressed = apply_state(
        confirmed, context.get("state", {}), context.get("duplicate_fingerprints", set())
    )
    suppressed.extend(state_suppressed)

    # Attach convention text and suggestion drops to errors.
    for finding in confirmed:
        if finding.get("_suggestion_error"):
            errors.append(
                {
                    "phase": "score",
                    "code": "suggestion_dropped",
                    "message": f"{finding['finding_id']}: {finding['_suggestion_error']}",
                    "retryable": False,
                }
            )

    confirmed, overflow = apply_cap(confirmed, config["severity"]["max_findings"])
    return {
        "findings": confirmed,
        "suppressed": suppressed,
        "dropped": dropped,
        "overflow": overflow,
        "errors": errors,
    }
