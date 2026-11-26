"""GitHub/GitLab review posting with dry-run and blocker checkpoint (§9.4)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from common import ReviewError, glob_match, read_json, run, write_json

SEVERITY_PREFIX = {"blocker": "**Blocker:**", "major": "**Major:**", "minor": "**Minor:**", "nit": ""}


def _suggestion_block(finding: dict[str, Any]) -> str:
    patch = finding.get("suggested_fix", {}).get("patch")
    strength = finding.get("verifier", {}).get("strength", 0.0)
    if not patch or strength != 1.0:
        return ""
    body = "\n".join(line[1:] for line in patch.split("\n") if line.startswith(("+", " ")))
    return "\n\n```suggestion\n" + body + "\n```"


def comment_body(finding: dict[str, Any], skill_version: str = "0.1.0") -> str:
    severity = SEVERITY_PREFIX.get(finding["severity"], "")
    if severity:
        header = f"{severity} {finding['title']} ({finding['check_id']}, confidence {finding['confidence']:.2f})"
    else:
        header = f"{finding['title']} ({finding['check_id']}, confidence {finding['confidence']:.2f})"
    return (
        f"{header}\n\n"
        f"```\n{finding['code_quote']}\n```\n\n"
        f"{finding['trigger_scenario']} → {finding['impact']}\n"
        f"{_suggestion_block(finding)}\n\n"
        f"<!-- code-review fingerprint={finding['fingerprint']} check={finding['check_id']} "
        f"severity={finding['severity']} skill={skill_version} -->"
    )


def review_body(report: dict[str, Any]) -> str:
    summary = report["summary"]
    displayed = [item for item in report["findings"] if item.get("displayed")]
    lines = [
        f"**Code review** — {report['verdict'] or 'not reviewed'}",
        "",
        f"{summary['verified']} verified findings: {summary['by_severity']['blocker']} blocker, "
        f"{summary['by_severity']['major']} major, {summary['by_severity']['minor']} minor.",
    ]
    if report.get("partial"):
        lines.append("")
        lines.append("Coverage is partial; see report.md for skipped files.")
    overflow = [item for item in report["findings"] if not item.get("displayed")]
    if overflow:
        lines.append("")
        lines.append(
            f"+{len(overflow)} additional verified findings omitted; see the full report: "
            + ", ".join(item["finding_id"] for item in overflow)
        )
    if not displayed:
        lines.append("")
        lines.append("No verified findings above the report floor.")
    return "\n".join(lines)


def build_payload(report: dict[str, Any], changed_lines: dict[str, set[int]] | None = None) -> dict[str, Any]:
    changed_lines = changed_lines or {}
    comments = []
    head_sha = report["target"]["head_sha"]
    for finding in report["findings"]:
        if not finding.get("displayed"):
            continue
        location = finding["location"]
        line = location["line_start"]
        side = location["side"]
        in_diff = line in changed_lines.get(location["file"], set())
        if in_diff:
            comment = {
                "path": location["file"],
                "line": location.get("line_end", line),
                "side": side,
                "body": comment_body(finding, report["run"]["skill_version"]),
            }
            if location.get("line_end", line) != line:
                comment["start_line"] = line
                comment["start_side"] = side
            comments.append(comment)
        else:
            comments.append(
                {
                    "path": location["file"],
                    "subject_type": "file",
                    "body": f"`{location['file']}:{line}`\n\n" + comment_body(finding, report["run"]["skill_version"]),
                }
            )
    return {
        "commit_id": head_sha,
        "body": review_body(report),
        "event": "COMMENT",
        "comments": comments,
    }


def _repo_slug(repo: Path) -> str:
    proc = run(["gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"], cwd=repo)
    if proc.returncode != 0:
        raise ReviewError("infrastructure_error", f"cannot resolve repository: {proc.stderr.strip()}")
    return proc.stdout.strip()


def _ledger_path(run_dir: str | Path) -> Path:
    return Path(run_dir) / "posted.json"


def post_review(
    report: dict[str, Any],
    repo: str | Path,
    run_dir: str | Path,
    changed_lines: dict[str, set[int]] | None = None,
    approve_blockers: bool = False,
    dry_run: bool = True,
) -> dict[str, Any]:
    repo = Path(repo)
    run_dir = Path(run_dir)
    payload = build_payload(report, changed_lines)
    blockers = [item for item in report["findings"] if item.get("severity") == "blocker" and item.get("displayed")]
    if blockers and not approve_blockers:
        return {
            "posted": False,
            "reason": "blocker withheld pending human approval (set CR_APPROVE_BLOCKERS=1)",
            "payload": payload,
            "withheld_blockers": [item["finding_id"] for item in blockers],
        }
    if dry_run:
        return {"posted": False, "reason": "dry-run", "payload": payload}
    pr = report["target"].get("pr")
    if not pr:
        return {"posted": False, "reason": "not a PR target", "payload": payload}
    slug = _repo_slug(repo)
    ledger = read_json(_ledger_path(run_dir)) if _ledger_path(run_dir).exists() else {}
    already = set(ledger.keys())
    payload["comments"] = [
        comment
        for comment in payload["comments"]
        if not any(marker in comment["body"] for marker in already)
    ]
    if ledger and not payload["comments"]:
        return {"posted": False, "reason": "already posted", "payload": payload}
    if not payload["comments"] and not payload["body"]:
        return {"posted": False, "reason": "nothing to post", "payload": payload}
    proc = run(
        [
            "gh",
            "api",
            f"repos/{slug}/pulls/{pr}/reviews",
            "--method",
            "POST",
            "--input",
            "-",
        ],
        cwd=repo,
        timeout=180,
        input_text=json.dumps(payload),
    )
    if proc.returncode != 0:
        return {
            "posted": False,
            "reason": f"gh api failed: {proc.stderr.strip()}",
            "payload": payload,
        }
    try:
        response = json.loads(proc.stdout)
    except json.JSONDecodeError:
        response = {}
    for finding in report["findings"]:
        if finding.get("displayed"):
            ledger[finding["fingerprint"]] = {
                "comment_id": response.get("id"),
                "posted_at": report["run"]["finished_at"],
                "finding_id": finding["finding_id"],
            }
    write_json(_ledger_path(run_dir), ledger)
    return {"posted": True, "payload": payload, "response_id": response.get("id")}


def allowlist_matches(path: str, glob: str) -> bool:
    return glob_match(glob, path)
