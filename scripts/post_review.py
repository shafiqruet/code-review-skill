"""GitHub/GitLab review posting with dry-run and blocker checkpoint (§9.4)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import quote

from common import ReviewError, glob_match, read_json, run, write_json

SEVERITY_PREFIX = {"blocker": "**Blocker:**", "major": "**Major:**", "minor": "**Minor:**", "nit": ""}


def _suggestion_block(finding: dict[str, Any]) -> str:
    patch = finding.get("suggested_fix", {}).get("patch")
    strength = finding.get("verifier", {}).get("strength", 0.0)
    if not patch or strength != 1.0:
        return ""
    body_lines = []
    for line in patch.split("\n"):
        if line.startswith(("+++", "---", "@@")):
            continue
        if line.startswith(("+", " ")):
            body_lines.append(line[1:])
    body = "\n".join(body_lines)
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


def _is_changed_line(
    changed_lines: dict[str, Any], path: str, side: str, line: int
) -> bool:
    """Accept the side-aware shape ``{"RIGHT": {path: lines}, "LEFT": ...}``
    and the legacy flat ``{path: lines}`` shape."""
    if "RIGHT" in changed_lines and isinstance(changed_lines.get("RIGHT"), dict):
        return line in set(changed_lines.get(side, {}).get(path, set()))
    return line in set(changed_lines.get(path, set()))


def build_payload(report: dict[str, Any], changed_lines: dict[str, Any] | None = None) -> dict[str, Any]:
    changed_lines = changed_lines or {}
    comments = []
    head_sha = report["target"]["head_sha"]
    for finding in report["findings"]:
        if not finding.get("displayed"):
            continue
        location = finding["location"]
        line = location["line_start"]
        side = location["side"]
        in_diff = _is_changed_line(changed_lines, location["file"], side, line)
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


def gitlab_payload(report: dict[str, Any], changed_lines: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build GitLab MR discussions: one summary plus one per displayed finding (§9.4)."""
    changed_lines = changed_lines or {}
    target = report["target"]
    base_sha = target.get("base_sha", "")
    head_sha = target.get("head_sha", "")
    discussions = []
    for finding in report["findings"]:
        if not finding.get("displayed"):
            continue
        location = finding["location"]
        line = location["line_start"]
        in_diff = _is_changed_line(changed_lines, location["file"], location.get("side", "RIGHT"), line)
        body = comment_body(finding, report["run"]["skill_version"])
        position: dict[str, Any] | None = None
        if in_diff:
            position = {
                "position_type": "text",
                "base_sha": base_sha,
                "head_sha": head_sha,
                "start_sha": base_sha,
                "new_path": location["file"],
                "old_path": location["file"],
            }
            if location.get("side") == "LEFT":
                position["old_line"] = location.get("line_end", line)
            else:
                position["new_line"] = location.get("line_end", line)
        else:
            body = f"`{location['file']}:{line}`\n\n" + body
        discussions.append(
            {"body": body, "position": position, "fingerprint": finding["fingerprint"]}
        )
    return {
        "mr": target.get("mr"),
        "summary": review_body(report),
        "discussions": discussions,
    }


def _repo_slug(repo: Path) -> str:
    proc = run(["gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"], cwd=repo)
    if proc.returncode != 0:
        raise ReviewError("infrastructure_error", f"cannot resolve repository: {proc.stderr.strip()}")
    return proc.stdout.strip()


def _ledger_path(run_dir: str | Path) -> Path:
    return Path(run_dir) / "posted.json"


def _summary_key(report: dict[str, Any]) -> str:
    target = report.get("target", {})
    return "summary:" + str(target.get("diff_hash") or report.get("run", {}).get("run_id", ""))


def _post_gitlab(report: dict[str, Any], repo: Path, run_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    """Post MR discussions via glab api; ledger dedupe mirrors the GitHub path."""
    from collect import gitlab_project_from_remote, remote_url

    parsed = gitlab_project_from_remote(remote_url(repo) or "")
    if not parsed:
        return {"posted": False, "reason": "origin is not a GitLab remote", "payload": payload}
    project, host = parsed
    mr = report["target"].get("mr")
    if not mr:
        return {"posted": False, "reason": "not an MR target", "payload": payload}
    api_base = f"projects/{quote(project, safe='')}/merge_requests/{mr}/discussions"
    env = {"GITLAB_HOST": host} if host else None
    ledger = read_json(_ledger_path(run_dir)) if _ledger_path(run_dir).exists() else {}
    fingerprint_markers = {key for key in ledger if key.startswith("sha256:")}
    summary_key = _summary_key(report)
    already_summary = summary_key in ledger
    discussions = [
        item
        for item in payload["discussions"]
        if not any(marker in item["body"] for marker in fingerprint_markers)
    ]
    posts: list[tuple[str, dict[str, Any], str | None]] = []
    if not already_summary and payload["summary"]:
        posts.append(("summary", {"body": payload["summary"]}, None))
    for item in discussions:
        body_payload = {"body": item["body"]}
        if item.get("position"):
            body_payload["position"] = item["position"]
        posts.append(("finding", body_payload, item.get("fingerprint")))
    if not posts:
        if ledger and not discussions:
            return {"posted": False, "reason": "already posted", "payload": payload}
        return {"posted": False, "reason": "nothing to post", "payload": payload}
    response_ids: list[Any] = []
    finding_ids: dict[str, Any] = {}
    summary_id = None
    for kind, body_payload, fingerprint in posts:
        proc = run(
            ["glab", "api", api_base, "--method", "POST", "--input", "-"],
            cwd=repo,
            timeout=180,
            env=env,
            input_text=json.dumps(body_payload),
        )
        if proc.returncode != 0:
            return {
                "posted": False,
                "reason": f"glab api failed: {proc.stderr.strip()}",
                "payload": payload,
            }
        try:
            response = json.loads(proc.stdout)
        except json.JSONDecodeError:
            response = {}
        response_id = response.get("id")
        response_ids.append(response_id)
        if kind == "summary":
            summary_id = response_id
        elif fingerprint:
            finding_ids[fingerprint] = response_id
    if not already_summary:
        ledger[summary_key] = {
            "comment_id": summary_id,
            "posted_at": report["run"]["finished_at"],
        }
    for finding in report["findings"]:
        if finding.get("displayed") and finding["fingerprint"] in finding_ids:
            ledger[finding["fingerprint"]] = {
                "comment_id": finding_ids[finding["fingerprint"]],
                "posted_at": report["run"]["finished_at"],
                "finding_id": finding["finding_id"],
            }
    write_json(_ledger_path(run_dir), ledger)
    return {"posted": True, "payload": payload, "response_id": response_ids[0] if response_ids else None}


def post_review(
    report: dict[str, Any],
    repo: str | Path,
    run_dir: str | Path,
    changed_lines: dict[str, Any] | None = None,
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
    from collect import is_gitlab_remote, remote_url

    if report["target"].get("kind") == "mr" or is_gitlab_remote(remote_url(repo)):
        return _post_gitlab(report, repo, run_dir, gitlab_payload(report, changed_lines))
    pr = report["target"].get("pr")
    if not pr:
        return {"posted": False, "reason": "not a PR target", "payload": payload}
    slug = _repo_slug(repo)
    ledger = read_json(_ledger_path(run_dir)) if _ledger_path(run_dir).exists() else {}
    fingerprint_markers = {key for key in ledger if key.startswith("sha256:")}
    new_fingerprints = {
        finding["fingerprint"]
        for finding in report["findings"]
        if finding.get("displayed") and finding["fingerprint"] not in fingerprint_markers
    }
    summary_key = _summary_key(report)
    already_summary = summary_key in ledger
    payload["comments"] = [
        comment
        for comment in payload["comments"]
        if not any(marker in comment["body"] for marker in fingerprint_markers)
    ]
    if already_summary:
        payload.pop("body", None)
    if ledger and not payload["comments"] and already_summary:
        return {"posted": False, "reason": "already posted", "payload": payload}
    if not payload["comments"] and not payload.get("body"):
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
    if not already_summary:
        ledger[summary_key] = {
            "comment_id": response.get("id"),
            "posted_at": report["run"]["finished_at"],
        }
    for finding in report["findings"]:
        if finding.get("displayed") and finding["fingerprint"] in new_fingerprints:
            ledger[finding["fingerprint"]] = {
                "comment_id": response.get("id"),
                "posted_at": report["run"]["finished_at"],
                "finding_id": finding["finding_id"],
            }
    write_json(_ledger_path(run_dir), ledger)
    return {"posted": True, "payload": payload, "response_id": response.get("id")}


def allowlist_matches(path: str, glob: str) -> bool:
    return glob_match(glob, path)
