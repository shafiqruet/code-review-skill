"""Report construction, Markdown rendering, and SARIF export (§9.3–§9.5)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from common import (
    CHECKS_DIR,
    SEVERITY_ORDER,
    language_for_path,
    now_utc,
    redact_structure,
    write_json,
    write_text,
)
from validate import validate_named

PUBLIC_FINDING_FIELDS = {
    "finding_id",
    "check_id",
    "title",
    "severity",
    "confidence",
    "dimension",
    "location",
    "scope",
    "code_quote",
    "explanation",
    "trigger_scenario",
    "impact",
    "suggested_fix",
    "convention_citation",
    "verifier",
    "detected_by",
    "created_at",
    "fingerprint",
    "blocking",
    "reopened",
    "displayed",
    "anchor",
    "effort",
}


def _public_finding(finding: dict[str, Any]) -> tuple[dict[str, Any], int]:
    public = {key: value for key, value in finding.items() if key in PUBLIC_FINDING_FIELDS}
    # Secrets must not leave the process through the report, a Markdown render,
    # a SARIF result, or a posted review.
    return redact_structure(public)


def public_finding(finding: dict[str, Any]) -> dict[str, Any]:
    public, _redactions = _public_finding(finding)
    return public


def build_report(
    manifest: dict[str, Any],
    resolved: dict[str, Any],
    eligibility: dict[str, Any],
    triage: dict[str, Any],
    scored: dict[str, Any],
    tool_result: dict[str, Any],
    files: list[dict[str, Any]],
    mode: str = "full",
    partial: bool = False,
    finished_at: str | None = None,
    needs_context_critical: bool = False,
    errors: list[dict[str, Any]] | None = None,
    degraded_files: list[str] | None = None,
    dimensions: list[str] | None = None,
) -> dict[str, Any]:
    # Every redaction the report performed is counted: the rendered security
    # line states this number, and a claim the report cannot back is a defect.
    redactions = 0
    findings = []
    for item in scored.get("findings", []):
        public, count = _public_finding(item)
        redactions += count
        findings.append(public)
    suppressed, count = redact_structure(scored.get("suppressed", []))
    redactions += count
    errors, count = redact_structure(errors or [])
    redactions += count
    tests_value, count = redact_structure(
        tool_result.get(
            "tests",
            {
                "ran": False,
                "passed": 0,
                "failed": 0,
                "skipped": 0,
                "note": "test execution disabled",
            },
        )
    )
    redactions += count
    tools_value, count = redact_structure(tool_result.get("tools", []))
    redactions += count
    displayed = [item for item in findings if item.get("displayed")]
    by_severity = {
        "blocker": sum(1 for item in displayed if item["severity"] == "blocker"),
        "major": sum(1 for item in displayed if item["severity"] == "major"),
        "minor": sum(1 for item in displayed if item["severity"] == "minor"),
        "nit": sum(1 for item in displayed if item["severity"] == "nit"),
    }
    from score import verdict_for

    verdict = verdict_for(findings, partial, eligibility.get("verdict", "eligible"), needs_context_critical)
    skipped = [
        {"path": record["path"], "reason": record["classification"]}
        for record in files
        if record.get("classification") in {"generated", "vendored", "lockfile", "binary", "submodule"}
    ]
    reviewed = [
        record["path"]
        for record in files
        if record.get("classification") not in {"generated", "vendored", "lockfile", "binary", "submodule"}
    ]
    dimensions_covered = dimensions or sorted({item.get("dimension") for item in findings if item.get("dimension")})
    report = {
        "schema_version": "1.0",
        "run": {
            "run_id": manifest["run_id"],
            "skill_version": manifest.get("skill_version", "0.1.0"),
            "check_pack_version": manifest.get("check_pack_version", "1.0.0"),
            "mode": mode,
            "started_at": manifest["started_at"],
            "finished_at": finished_at or now_utc(),
        },
        "target": {
            "kind": resolved["kind"],
            "base_sha": resolved["base_sha"],
            "head_sha": resolved["head_sha"],
            "pr": (resolved.get("meta") or {}).get("number") if resolved["kind"] == "pr" else None,
            "mr": (resolved.get("meta") or {}).get("mr") if resolved["kind"] == "mr" else None,
            "url": (resolved.get("meta") or {}).get("url"),
            "diff_hash": manifest["diff_hash"],
        },
        "eligibility": eligibility,
        "verdict": verdict,
        "tests": tests_value,
        "tools": tools_value,
        "partial": partial,
        "summary": {
            "verified": len(findings),
            "displayed": len(displayed),
            "suppressed": len(suppressed),
            "by_severity": by_severity,
        },
        "dimensions_covered": dimensions_covered,
        "files": {"reviewed": reviewed, "skipped": skipped},
        "degraded_files": degraded_files or [],
        "findings": findings,
        "suppressed": suppressed,
        "errors": errors or [],
    }
    # Redact every string that leaves the phase.
    report, count = redact_structure(report)
    redactions += count
    # The report schema has no field for it, so the count rides on the manifest,
    # where `injection_attempts` already lives, and the render reads it from there.
    manifest["secrets_redacted"] = redactions
    return report


def validate_report(report: dict[str, Any]) -> list[str]:
    return validate_named(report, "report-1.0.json")


def target_label(report: dict[str, Any], manifest: dict[str, Any]) -> str:
    target = report["target"]
    if target.get("pr"):
        return f"PR #{target['pr']}"
    if target.get("url"):
        return target["url"]
    manifest_target = manifest.get("target", {})
    return f"{manifest_target.get('base_ref', target['base_sha'][:7])}...{manifest_target.get('head_ref', 'HEAD')}"


def _md_escape(value: str) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_markdown(report: dict[str, Any], manifest: dict[str, Any], triage: dict[str, Any] | None = None) -> str:
    triage = triage or {}
    findings = report["findings"]
    displayed = [item for item in findings if item.get("displayed")]
    summary = report["summary"]
    brief = triage.get("brief", {})
    target = target_label(report, manifest)
    changed = len(report["files"]["reviewed"])
    skipped = report["files"]["skipped"]
    skip_reasons = ", ".join(
        f"{reason}: {sum(1 for item in skipped if item['reason'] == reason)}"
        for reason in sorted({item["reason"] for item in skipped})
    ) or "none"
    chunks_total = len(triage.get("chunks", [])) or 1
    chunks_reviewed = _reviewed_chunks(report, triage, chunks_total)
    tools_unavailable = [item["name"] for item in report.get("tools", []) if item.get("status") == "unavailable"]
    checks_run = ", ".join(triage.get("reviewers", [])) or "none"
    needs_context = [item for item in report.get("suppressed", []) if item.get("reason") == "needs_context"]
    lines: list[str] = []
    lines.append(f"# Code review: {target}")
    lines.append("")
    lines.append(
        f"{summary['verified']} verified findings across {changed} changed files "
        f"({summary['by_severity']['blocker']} blocker, {summary['by_severity']['major']} major, "
        f"{summary['by_severity']['minor']} minor)."
    )
    lines.append(
        f"Reviewed {chunks_reviewed} of {chunks_total} chunks; {len(skipped)} files skipped ({skip_reasons})."
    )
    lines.append(
        f"Checks: {checks_run} run, {len(tools_unavailable)} tools unavailable "
        f"({', '.join(tools_unavailable) or 'none'}). Mode: {report['run']['mode']}."
    )
    lines.append("")
    if brief:
        lines.append(
            f"**Review brief:** {brief.get('size_category', 'unknown')} diff "
            f"({brief.get('changed_lines', 0)} lines, {changed} files)"
            + ("; no test files changed" if "no_test_changes" in triage.get("signals", []) else "")
            + ("; split suggested before line-by-line review" if "oversized_diff" in triage.get("signals", []) else "")
            + f". Suggested order: {brief.get('review_order', 'n/a')}. "
            f"Estimated human review: {brief.get('estimated_review_minutes', 0)} min."
        )
        lines.append("")
    lines.append(f"**Verdict: {report['verdict'] or 'not reviewed'}** — {verdict_reason(report)}")
    lines.append("")
    lines.append("## Findings")
    lines.append("")
    if not displayed:
        lines.append("No verified findings.")
        lines.append("")
    else:
        lines.append("| # | Severity | Confidence | Check | Location | Title |")
        lines.append("|---|---|---|---|---|---|")
        for index, finding in enumerate(displayed, start=1):
            location = finding["location"]
            lines.append(
                f"| {index} | {finding['severity']} | {finding['confidence']:.2f} | {finding['check_id']} | "
                f"`{location['file']}:{location['line_start']}` | {_md_escape(finding['title'])} |"
            )
        lines.append("")
        overflow = [item for item in findings if not item.get("displayed")]
        if overflow:
            lines.append(
                f"+{len(overflow)} additional verified findings omitted from this view; ids: "
                f"{', '.join(item['finding_id'] for item in overflow)}. Full set in report.json."
            )
            lines.append("")
        for index, finding in enumerate(displayed, start=1):
            location = finding["location"]
            language = language_for_path(location["file"]) or "text"
            lines.append(f"## {index}. {finding['title']}")
            lines.append("")
            lines.append(
                f"**{finding['severity'].capitalize()} · confidence {finding['confidence']:.2f} · {finding['check_id']}**"
            )
            lines.append("")
            lines.append(f"`{location['file']}:{location['line_start']}`")
            lines.append("")
            lines.append(f"```{language}")
            lines.append(finding["code_quote"])
            lines.append("```")
            lines.append("")
            lines.append(finding["explanation"])
            lines.append("")
            lines.append(f"**Trigger:** {finding['trigger_scenario']}")
            lines.append("")
            lines.append(f"**Impact:** {finding['impact']}")
            lines.append("")
            lines.append(f"**Fix:** {finding['suggested_fix']['summary']}")
            if finding["suggested_fix"].get("patch"):
                lines.append("")
                lines.append("```diff")
                lines.append(finding["suggested_fix"]["patch"])
                lines.append("```")
            lines.append("")
            verifier = finding["verifier"]
            lines.append(
                f"**Verified:** {verifier['outcome']} (strength {float(verifier.get('strength', 0.0)):.2f}) — "
                f"{verifier.get('notes', '')}"
            )
            lines.append("")
            if finding.get("convention_citation"):
                citation = finding["convention_citation"]
                lines.append(f"**Rule:** {citation['rule_text']} — `{citation['file']}`")
                lines.append("")
    lines.append("## Appendix")
    lines.append("")
    lines.append(f"**Checked:** {checks_run}")
    lines.append(
        f"**Not checked:** {', '.join(tools_unavailable) or 'none'}"
    )
    lines.append(
        "**Files skipped:** "
        + (", ".join(f"`{item['path']}` ({item['reason']})" for item in skipped) or "none")
    )
    lines.append(
        f"**Spec:** `{report['run']['check_pack_version']}`, skill `{report['run']['skill_version']}`, "
        f"commit `{report['target']['head_sha']}`"
    )
    tests = report.get("tests", {})
    if tests.get("ran"):
        lines.append(
            f"**Tests:** {tests.get('passed', 0)} passed, {tests.get('failed', 0)} failed, "
            f"{tests.get('skipped', 0)} skipped"
        )
    else:
        lines.append(f"**Tests:** not run — {tests.get('note', 'execution disabled')}")
    if needs_context:
        lines.append("")
        lines.append("**Needs human context:**")
        for item in needs_context:
            lines.append(f"- `{item.get('check_id')}` — {item.get('notes', 'one specific question')}")
    lines.append(
        f"**Security:** {manifest.get('injection_attempts', 0)} injection attempts ignored; "
        f"{manifest.get('secrets_redacted', 0)} secrets redacted."
    )
    lines.append(
        "**Tools:** "
        + (", ".join(f"{item['name']} {item.get('version', '')}".strip() for item in report.get("tools", [])) or "none")
    )
    lines.append("")
    return "\n".join(lines)


def _reviewed_chunks(report: dict[str, Any], triage: dict[str, Any], chunks_total: int) -> int:
    """Chunks a reviewer actually returned, never a guess.

    Finish measures this as `calls_returned / reviewers` and stores it on the
    triage record; only a run that predates that record falls back to the old
    heuristic.
    """
    coverage = triage.get("coverage") or {}
    if "chunks_reviewed" in coverage:
        return min(chunks_total, max(0, int(coverage["chunks_reviewed"])))
    if not report["partial"]:
        return chunks_total
    return max(0, chunks_total - 1)


def verdict_reason(report: dict[str, Any]) -> str:
    if report["eligibility"]["verdict"] != "eligible":
        return f"not reviewed: {report['eligibility']['verdict']}"
    if report["partial"]:
        # Name the cause the run actually recorded. A budget cap is only one
        # way to end early, and a missing reviewer call is not one; the message
        # carries the cause in its first clause.
        for error in report.get("errors", []):
            if error.get("code") == "reviewer_error":
                return f"coverage is incomplete; {error['message'].split(';')[0].strip()}"
        return "coverage is incomplete; a budget cap stopped the run"
    displayed = [item for item in report["findings"] if item.get("displayed")]
    blockers = [item for item in displayed if item["severity"] == "blocker" or item.get("blocking")]
    if blockers:
        return f"{len(blockers)} blocker finding(s) need human attention"
    if any(item["severity"] == "major" for item in displayed):
        return "major findings need changes before merge"
    if any(item["severity"] == "minor" for item in displayed):
        return "minor findings should be addressed before merge"
    return "no verified findings above the report floor"


def sarif_export(report: dict[str, Any], catalog: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    catalog = catalog or {}
    rules: dict[str, dict[str, Any]] = {}
    results = []
    level_map = {"blocker": "error", "major": "error", "minor": "warning", "nit": "note"}
    for finding in report["findings"]:
        check_id = finding["check_id"]
        if check_id not in rules:
            entry = catalog.get(check_id, {})
            rules[check_id] = {
                "id": check_id,
                "shortDescription": {"text": entry.get("name", finding["title"])},
                "helpUri": (entry.get("references") or ["https://example.org/code-review-skill"])[0],
                "defaultConfiguration": {"level": level_map[finding["severity"]]},
            }
        location = finding["location"]
        results.append(
            {
                "ruleId": check_id,
                "level": level_map[finding["severity"]],
                "message": {"text": finding["title"] + "\n" + finding["explanation"]},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": location["file"]},
                            "region": {
                                "startLine": location["line_start"],
                                "endLine": location.get("line_end", location["line_start"]),
                                "startColumn": 1,
                            },
                        }
                    }
                ],
                "partialFingerprints": {"primaryLocationLineHash": finding["fingerprint"]},
            }
        )
    execution_successful = not any(
        error.get("retryable") is False for error in report.get("errors", [])
    )
    return {
        "version": "2.1.0",
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "code-review",
                        "version": report["run"]["skill_version"],
                        "rules": list(rules.values()),
                    }
                },
                "results": results,
                "invocations": [{"executionSuccessful": execution_successful}],
                "properties": {
                    "truncated": any(
                        not finding.get("displayed") for finding in report.get("findings", [])
                    ),
                    "omitted": sum(
                        1 for finding in report.get("findings", []) if not finding.get("displayed")
                    ),
                },
            }
        ],
    }


def write_report_outputs(
    run_dir: str | Path,
    report: dict[str, Any],
    manifest: dict[str, Any],
    triage: dict[str, Any] | None,
    formats: list[str] | None = None,
    catalog: dict[str, dict[str, Any]] | None = None,
) -> dict[str, str]:
    run_dir = Path(run_dir)
    formats = formats or ["json", "markdown"]
    written: dict[str, str] = {}
    write_json(run_dir / "report.json", report)
    written["json"] = str(run_dir / "report.json")
    if "markdown" in formats:
        write_text(run_dir / "report.md", render_markdown(report, manifest, triage))
        written["markdown"] = str(run_dir / "report.md")
    if "sarif" in formats:
        write_json(run_dir / "report.sarif", sarif_export(report, catalog))
        written["sarif"] = str(run_dir / "report.sarif")
    return written


def load_catalog_entries() -> dict[str, dict[str, Any]]:
    from common import read_yaml

    catalog = read_yaml(CHECKS_DIR / "catalog.yaml")
    return {entry["id"]: entry for entry in catalog.get("checks", [])}
