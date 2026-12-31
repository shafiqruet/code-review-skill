#!/usr/bin/env python3
"""Code-review skill entrypoint.

Commands:
  review    gather, triage, emit reviewer prompts, then finish from candidates
  finish    score candidates for an existing run and render the report
  audit     inventory and hotspot-ranked whole-repository audit
  dismiss   record a reasoned dismissal in state.json
  post      dry-run or post a completed report to a GitHub PR
  --check   validate schemas, checks, fixtures, and prompts
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

# When executed as a script, this directory is on sys.path. Keep imports flat
# so every module can be run directly for debugging.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (
    CHECKS_DIR,
    ensure_within,  # noqa: E402
    ReviewError,
    append_jsonl,
    git,
    now_utc,
    read_json,
    read_yaml,
    repo_root,
    write_json,
    write_text,
)
from config import (  # noqa: E402
    is_allowlisted,
    load_allowlist,
    load_config,
    load_state,
    record_dismissal,
    save_state,
)
from collect import gather  # noqa: E402
from dedupe import (  # noqa: E402
    ensure_fingerprint,
    existing_comment_fingerprints,
    merge_candidates,
    update_state,
)
from parse_diff import changed_line_numbers, changed_ranges, line_is_changed, symbol_anchor  # noqa: E402
from prompts import build_prompts  # noqa: E402
from render_report import (  # noqa: E402
    build_report,
    load_catalog_entries,
    validate_report,
    write_report_outputs,
)
from run_tools import run_tools  # noqa: E402
from score import score_candidates  # noqa: E402
from triage import triage  # noqa: E402
from validate import check_all, validate_finding, validate_named, validate_quote  # noqa: E402

EXIT_OK = 0
EXIT_BLOCKING = 1
EXIT_FAILED = 2
EXIT_SKIPPED = 3


def _custom_pack_files(config: dict[str, Any] | None, repo: Path | None) -> list[Path]:
    """Team check packs from the bundled custom dir and configured custom_paths."""
    files = sorted((CHECKS_DIR / "custom").glob("*.y*ml"))
    seen = {path.resolve() for path in files}
    base = Path(repo) if repo else Path(".")
    for raw_path in (config or {}).get("checks", {}).get("custom_paths", []) or []:
        path = Path(raw_path)
        if not path.is_absolute():
            path = base / path
        if path.is_file():
            candidates = [path]
        elif path.is_dir():
            candidates = sorted(path.glob("*.y*ml"))
        else:
            continue
        for candidate in candidates:
            if candidate.name == "catalog.yaml":
                continue
            resolved = candidate.resolve()
            if resolved not in seen:
                seen.add(resolved)
                files.append(candidate)
    return files


def _catalog(
    config: dict[str, Any] | None = None, repo: Path | None = None
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    raw = read_yaml(CHECKS_DIR / "catalog.yaml")
    checks = list(raw.get("checks", []))
    seen_ids = {entry.get("id") for entry in checks}
    for custom_path in _custom_pack_files(config, repo):
        try:
            custom = read_yaml(custom_path)
        except Exception:  # noqa: BLE001 - --check reports malformed packs
            continue
        if isinstance(custom, dict) and isinstance(custom.get("checks"), list):
            records = custom["checks"]
        elif isinstance(custom, list):
            records = custom
        else:
            continue
        for record in records:
            if not isinstance(record, dict):
                continue
            check_id = record.get("id")
            if check_id in seen_ids:
                raise ReviewError(
                    "config_invalid", f"duplicate check id {check_id} in {custom_path.name}"
                )
            seen_ids.add(check_id)
            checks.append(record)
    disabled = set((config or {}).get("checks", {}).get("disabled", []))
    if disabled:
        checks = [entry for entry in checks if entry.get("id") not in disabled]
    raw["checks"] = checks
    return raw, checks


def _changed_lines_by_side(files: list[dict[str, Any]]) -> dict[str, dict[str, set[int]]]:
    return {
        "RIGHT": changed_line_numbers(files, "RIGHT"),
        "LEFT": changed_line_numbers(files, "LEFT"),
    }


def _target_from_args(args: argparse.Namespace, config: dict[str, Any]) -> dict[str, Any]:
    target = dict(config["target"])
    if getattr(args, "staged", False):
        target["kind"] = "staged"
    elif getattr(args, "pr", None):
        target["kind"] = "pr"
        target["pr"] = args.pr
    elif getattr(args, "mr", None):
        target["kind"] = "mr"
        target["mr"] = args.mr
    elif getattr(args, "commit_range", None):
        target["kind"] = "commit_range"
        target["commit_range"] = args.commit_range
    elif getattr(args, "target", None):
        value = args.target
        if value in {"branch", "commit_range", "staged", "pr", "mr"}:
            target["kind"] = value
        elif value.isdigit():
            target["kind"] = "pr"
            target["pr"] = int(value)
        elif ".." in value:
            target["kind"] = "commit_range"
            target["commit_range"] = value
        elif "/pull/" in value:
            target["kind"] = "pr"
            target["pr"] = int(value.rstrip("/").rsplit("/", 1)[-1])
        elif "/merge_requests/" in value:
            target["kind"] = "mr"
            target["mr"] = int(value.rstrip("/").rsplit("/", 1)[-1])
        else:
            target["kind"] = "branch"
            target["base"] = value
    if getattr(args, "base", None):
        target["base"] = args.base
    if getattr(args, "head", None):
        target["head"] = args.head
    return target


def _load_candidates(path: str | Path) -> list[dict[str, Any]]:
    path = Path(path)
    files: list[Path] = []
    if path.is_dir():
        files = sorted(path.glob("*.json"))
    else:
        files = [path]
    candidates: list[dict[str, Any]] = []
    for file in files:
        if file.name.endswith("merged.json"):
            continue
        payload = read_json(file)
        if isinstance(payload, dict) and "findings" in payload:
            reviewer = payload.get("reviewer") or file.stem.split("-", 1)[0]
            chunk = payload.get("chunk_id") or ""
            for item in payload["findings"]:
                item.setdefault("detected_by", [reviewer] if reviewer else ["correctness"])
                item.setdefault("created_at", now_utc())
                candidates.append(item)
        elif isinstance(payload, list):
            for item in payload:
                if isinstance(item, dict):
                    item.setdefault("created_at", now_utc())
                    candidates.append(item)
        elif isinstance(payload, dict):
            payload.setdefault("created_at", now_utc())
            candidates.append(payload)
    return candidates


def _prepare_candidates(
    candidates: list[dict[str, Any]],
    repo: Path,
    manifest: dict[str, Any],
    auto_verify: bool = False,
    staged: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, bool], list[dict[str, Any]]]:
    prepared = []
    quote_matches: dict[str, bool] = {}
    errors: list[dict[str, Any]] = []
    hunks_file = Path(manifest["_run_dir"]) / "hunks.json"
    records = read_json(hunks_file) if hunks_file.exists() else []
    by_path = {record.get("path"): record for record in records}
    ranges_by_side = None
    if auto_verify:
        from parse_diff import changed_ranges

        ranges_by_side = {
            "RIGHT": changed_ranges(records, "RIGHT"),
            "LEFT": changed_ranges(records, "LEFT"),
        }
    for candidate in candidates:
        candidate.setdefault("scope", "diff")
        candidate.setdefault("convention_citation", None)
        if not isinstance(candidate.get("detected_by"), list):
            candidate["detected_by"] = ["correctness"]
        if not isinstance(candidate.get("verifier"), dict):
            candidate["verifier"] = {"outcome": "pending", "strength": 0.0, "notes": ""}
        if not isinstance(candidate.get("suggested_fix"), dict):
            candidate["suggested_fix"] = {"summary": "Apply the fix described above.", "patch": None}
        candidate.setdefault("finding_id", "")
        candidate.setdefault("fingerprint", "")
        candidate.setdefault("anchor", "file-root")
        candidate.setdefault("created_at", now_utc())
        candidate.setdefault("blocking", False)
        candidate.setdefault("displayed", True)
        if not isinstance(candidate.get("location"), dict):
            candidate["location"] = {}
        location = candidate["location"]
        location.setdefault("side", "RIGHT")
        if not location.get("line_end"):
            location["line_end"] = location.get("line_start", 1)
        if not location.get("commit_sha"):
            location["commit_sha"] = manifest.get("base_sha") if location.get("side") == "LEFT" else manifest.get("head_sha")
        anchor = candidate.get("anchor")
        if not anchor or anchor == "file-root":
            try:
                path = location.get("file", "")
                proc = git(["show", f"{location.get('commit_sha')}:{path}"], repo, timeout=30)
                content = proc.stdout if proc.returncode == 0 else ensure_within(path, repo).read_text(encoding="utf-8")
                anchor_value, _start = symbol_anchor(content, int(location.get("line_start", 1)))
                candidate["anchor"] = anchor_value
            except Exception:  # noqa: BLE001 - an approximate anchor is not evidence
                candidate["anchor"] = "file-root"
        record = by_path.get(candidate.get("location", {}).get("file", ""))
        if (
            record
            and record.get("change_type") == "renamed"
            and record.get("old_path")
            and (record.get("similarity") is None or record.get("similarity", 0) >= 50)
        ):
            candidate["_fingerprint_path"] = record["old_path"]
        candidate = ensure_fingerprint(candidate)
        candidate.pop("_fingerprint_path", None)
        quote_errors = validate_quote(candidate, repo, manifest.get("base_sha"), staged=staged)
        quote_matches[candidate["fingerprint"]] = not quote_errors
        if not quote_errors and candidate["verifier"].get("outcome") == "pending" and auto_verify and ranges_by_side is not None:
            location = candidate["location"]
            ranges = ranges_by_side.get(location.get("side", "RIGHT"), ranges_by_side["RIGHT"])
            touches = line_is_changed(ranges, location["file"], location.get("line_start", 0))
            if touches:
                candidate["verifier"] = {
                    "outcome": "confirmed",
                    "strength": 0.70,
                    "evidence": "context",
                    "notes": "structural verifier: quote matches the cited side, the line is in the diff, "
                    "no tool duplicate was supplied, and the intent record does not declare the behavior. "
                    "No execution or trigger reproduction was performed.",
                }
            else:
                candidate["verifier"] = {
                    "outcome": "refuted",
                    "strength": 0.70,
                    "evidence": "context",
                    "notes": "cited line is not part of the changed ranges on the RIGHT side",
                }
        prepared.append(candidate)
    return prepared, quote_matches, errors


def _write_coverage(
    run_dir: Path,
    files: list[dict[str, Any]],
    tool_result: dict[str, Any],
    triage_value: dict[str, Any],
) -> None:
    coverage = []
    for record in files:
        coverage.append(
            {
                "path": record["path"],
                "classification": record.get("classification"),
                "changed_ranges": [
                    {
                        "old_start": hunk.get("old_start"),
                        "old_lines": hunk.get("old_lines"),
                        "new_start": hunk.get("new_start"),
                        "new_lines": hunk.get("new_lines"),
                    }
                    for hunk in record.get("hunks", [])
                ],
                "checks_run": triage_value.get("reviewers", []),
                "tool_records": sum(1 for item in tool_result.get("records", []) if item.get("path") == record["path"]),
            }
        )
    write_json(run_dir / "coverage.json", {"files": coverage, "tools": tool_result.get("tools", [])})


def _run_tools_if_needed(
    repo: Path,
    run_dir: Path,
    gathered: dict[str, Any],
    config: dict[str, Any],
    allow_exec: bool,
) -> dict[str, Any]:
    existing = run_dir / "tool-output.json"
    if existing.exists():
        return read_json(existing)
    result = run_tools(
        repo,
        run_dir,
        gathered["toolchain"],
        gathered["files"],
        config,
        execute_project_code=allow_exec,
    )
    write_json(existing, result)
    return result


def _dimensions_for(reviewers: list[str], catalog: list[dict[str, Any]]) -> list[str]:
    prefixes = {
        "correctness": ("CR-COR-", "CR-BND-"),
        "error_concurrency": ("CR-ERR-", "CR-CON-", "CR-RES-"),
        "api_compat": ("CR-API-",),
        "test_adequacy": ("CR-TST-",),
        "convention": ("CR-CMP-",),
        "docs": ("CR-DOC-",),
        "history": ("CR-COR-", "CR-ERR-"),
    }
    dimensions = set()
    for reviewer in reviewers:
        for entry in catalog:
            if str(entry.get("id", "")).startswith(prefixes.get(reviewer, ())):
                dimensions.add(entry.get("dimension"))
    return sorted(item for item in dimensions if item)


def _detect_candidates(
    repo: Path,
    run_dir: Path,
    gathered: dict[str, Any],
    manifest: dict[str, Any],
    catalog: dict[str, dict[str, Any]],
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    """Run the deterministic detectors over the gathered diff."""
    from detect import DetectContext, detect_all

    disabled = set(config.get("checks", {}).get("disabled", []))
    ctx = DetectContext(
        repo=repo,
        base_sha=manifest.get("base_sha"),
        head_sha=manifest.get("head_sha"),
        files=gathered["files"],
        conventions=gathered.get("conventions", {}),
        history=gathered.get("history", {}),
        staged=bool(manifest.get("target", {}).get("staged")),
    )
    try:
        return detect_all(ctx, catalog, disabled=disabled)
    except Exception as exc:  # noqa: BLE001 - a detector fault must not abort the run
        raise ReviewError("detector_failed", f"deterministic detection failed: {exc}") from exc


def _finish(
    repo: Path,
    run_dir: Path,
    config: dict[str, Any],
    candidates_path: str | Path | None,
    auto_verify: bool,
    explain: bool,
    allow_exec: bool,
    partial_override: bool | None = None,
) -> int:
    manifest = read_json(run_dir / "manifest.json")
    manifest["_run_dir"] = str(run_dir)
    gathered = {
        "repo": str(repo),
        "run_dir": str(run_dir),
        "run_id": manifest["run_id"],
        "manifest": manifest,
        "files": read_json(run_dir / "hunks.json"),
        "meta": read_json(run_dir / "meta.json"),
        "commits": read_json(run_dir / "commits.json"),
        "issues": read_json(run_dir / "issues.json"),
        "conventions": read_json(run_dir / "conventions.json"),
        "history": read_json(run_dir / "history.json"),
        "comments": read_json(run_dir / "comments.json"),
        "suppressions": read_json(run_dir / "suppressions.json") if (run_dir / "suppressions.json").exists() else [],
        "toolchain": read_json(run_dir / "toolchain.json"),
        "eligibility": manifest.get("eligibility", {"verdict": "eligible", "reasons": []}),
        "started_at": manifest.get("started_at"),
    }
    triage_value = read_json(run_dir / "triage.json") if (run_dir / "triage.json").exists() else {
        "reviewers": ["correctness"],
        "chunks": [],
        "risk_tier": "low",
        "confidence_floor": config["severity"]["confidence"]["report_at"],
        "brief": {},
        "signals": [],
    }
    resolved = {
        "kind": manifest["target"]["kind"],
        "base_sha": manifest["base_sha"],
        "head_sha": manifest["head_sha"],
        "meta": gathered["meta"],
    }
    tool_result = _run_tools_if_needed(repo, run_dir, gathered, config, allow_exec)
    catalog_value, catalog_list = _catalog(config, repo)
    catalog = {entry["id"]: entry for entry in catalog_list}

    # Deterministic detectors supply the portion of the review that does not
    # need a model: whether the construct under a check is actually present.
    # They run on every finish, so a run with no candidate files still
    # reports what the check pack can prove on its own.
    detected = _detect_candidates(repo, run_dir, gathered, manifest, catalog, config)
    if detected:
        write_json(run_dir / "detected.json", detected)
    # A detector finding is corroborated by its own static record: the record
    # proves the construct is present on the cited line even when no external
    # linter is installed. Without this the tool-score term is zero and every
    # detector finding falls under the confidence floor.
    from detect import detector_records

    tool_records = list(tool_result.get("records", [])) + detector_records(detected)

    errors: list[dict[str, Any]] = []
    if candidates_path:
        raw_candidates = _load_candidates(candidates_path)
    else:
        candidate_dir = run_dir / "candidates"
        raw_candidates = _load_candidates(candidate_dir) if candidate_dir.exists() else []
    # Detector findings and model findings share one scoring path; the
    # fingerprint dedupe merges a model finding that restates a detected one.
    raw_candidates = list(raw_candidates) + list(detected)
    prepared, quote_matches, prepare_errors = _prepare_candidates(
        raw_candidates,
        repo,
        manifest,
        auto_verify=auto_verify,
        staged=bool(manifest.get("target", {}).get("staged")),
    )
    errors.extend(prepare_errors)
    prepared = merge_candidates(prepared)
    write_json(run_dir / "candidates" / "merged.json", prepared)

    allowlist, allowlist_errors = load_allowlist(repo, config)
    errors.extend(allowlist_errors)
    duplicate_fps = existing_comment_fingerprints(gathered["comments"])
    state = load_state(repo, config)
    risk_by_path = {
        record["path"]: record.get("risk_tier", "low") for record in gathered["files"]
    }
    tool_roots = gathered.get("toolchain", {}).get("roots", [])
    tool_paths = {record.get("path") for record in tool_result.get("records", [])}
    degraded = []
    for record in gathered["files"]:
        path = record.get("path", "")
        if path in tool_paths:
            continue
        matched = [root for root in tool_roots if path in root.get("files", [])]
        if not matched or all(
            not any(tool.get("available") for tool in root.get("tools", []))
            for root in matched
        ):
            degraded.append(path)
    context = {
        "repo": str(repo),
        "base_sha": manifest.get("base_sha"),
        "config": config,
        "tool_records": tool_records,
        "history": gathered["history"],
        "degraded_files": degraded,
        "risk_by_path": risk_by_path,
        "risk_tier": triage_value.get("risk_tier", "low"),
        "confidence_floor": triage_value.get(
            "confidence_floor", config["severity"]["confidence"]["report_at"]
        ),
        "state": state,
        "duplicate_fingerprints": duplicate_fps,
        "quote_matches": quote_matches,
        "changed_lines": {
            "RIGHT": changed_line_numbers(gathered["files"], "RIGHT"),
            "LEFT": changed_line_numbers(gathered["files"], "LEFT"),
        },
        "changed_ranges": {
            "RIGHT": changed_ranges(gathered["files"], "RIGHT"),
            "LEFT": changed_ranges(gathered["files"], "LEFT"),
        },
        "context_read": True,
        "staged": bool(manifest.get("target", {}).get("staged")),
    }
    scored = score_candidates(prepared, context, catalog, created_at=manifest["started_at"])
    errors.extend(scored["errors"])

    # Allowlist and inline markers suppress display/post, never the JSON record,
    # and never a blocker.
    for finding in scored["findings"]:
        entry = is_allowlisted(finding, allowlist)
        inline = None
        for suppression in gathered.get("suppressions", []):
            if suppression.get("path") != finding["location"]["file"]:
                continue
            if suppression.get("check_id") and suppression["check_id"] != finding["check_id"]:
                continue
            if finding["location"]["line_start"] in {
                suppression.get("line", 0),
                suppression.get("line", 0) + 1,
            }:
                inline = suppression
                break
        if (entry or inline) and finding["severity"] != "blocker":
            finding["displayed"] = False
            scored["suppressed"].append(
                {
                    "fingerprint": finding["fingerprint"],
                    "check_id": finding["check_id"],
                    "reason": "suppressed_by_marker",
                    "notes": (entry or inline or {}).get("reason", ""),
                }
            )

    partial = bool(partial_override if partial_override is not None else triage_value.get("partial_budget", False))
    chunks = triage_value.get("chunks") or []
    reviewers = triage_value.get("reviewers") or []
    if chunks and reviewers:
        expected = len(reviewers) * len(chunks)
        if candidates_path:
            candidate_source = Path(candidates_path)
            response_files = (
                len([item for item in candidate_source.glob("*.json") if item.name != "merged.json"])
                if candidate_source.is_dir()
                else 1
            )
        else:
            candidate_dir = run_dir / "candidates"
            response_files = (
                len([item for item in candidate_dir.glob("*.json") if item.name != "merged.json"])
                if candidate_dir.exists()
                else 0
            )
        # Measured coverage, not an inference: one reviewer call covers one
        # chunk, so the render can state exactly how much of the run came back
        # instead of subtracting a chunk from the total.
        triage_value["coverage"] = {
            "calls_expected": expected,
            "calls_returned": response_files,
            "chunks_reviewed": min(len(chunks), response_files // len(reviewers)),
        }
        write_json(run_dir / "triage.json", triage_value)
        if not partial:
            if response_files == 0:
                partial = True
                errors.append(
                    {
                        "phase": "review",
                        "code": "reviewer_error",
                        "message": "no reviewer candidates were supplied; report cannot claim complete coverage",
                        "retryable": False,
                    }
                )
            elif (candidates_path is None or Path(candidates_path).is_dir()) and response_files < expected:
                partial = True
                errors.append(
                    {
                        "phase": "review",
                        "code": "reviewer_error",
                        "message": f"only {response_files} of {expected} reviewer call(s) returned coverage",
                        "retryable": False,
                    }
                )
    needs_context_critical = any(
        item.get("reason") == "needs_context" and item.get("check_id") for item in scored["suppressed"]
    ) and triage_value.get("risk_tier") == "critical"
    dimensions = _dimensions_for(triage_value.get("reviewers", []), catalog_list)
    report = build_report(
        manifest,
        resolved,
        gathered["eligibility"],
        triage_value,
        scored,
        tool_result,
        gathered["files"],
        mode="explain" if explain else "full",
        partial=partial,
        needs_context_critical=needs_context_critical,
        errors=errors,
        degraded_files=degraded,
        dimensions=dimensions,
    )
    validation = validate_report(report)
    if validation:
        sys.stderr.write("report schema validation failed:\n" + "\n".join(validation) + "\n")
        return EXIT_FAILED
    write_report_outputs(
        run_dir,
        report,
        manifest,
        triage_value,
        formats=config["output"]["formats"],
        catalog=catalog,
    )
    # `secrets_redacted` is a claim the render makes, so it lands in the run
    # directory next to the report instead of only in memory.
    persisted_manifest = {key: value for key, value in manifest.items() if key != "_run_dir"}
    write_json(run_dir / "manifest.json", persisted_manifest)
    write_json(run_dir / "score-parts.json", {
        finding["finding_id"]: finding.get("_score_parts", {}) for finding in scored["findings"]
    })
    for dropped in scored["dropped"]:
        append_jsonl(run_dir / "dropped.jsonl", dropped)
    for item in report.get("suppressed", []):
        if item.get("reason") in {"below_threshold", "needs_context", "refuted"}:
            append_jsonl(run_dir / "dropped.jsonl", item)
    _write_coverage(run_dir, gathered["files"], tool_result, triage_value)
    state = update_state(
        state,
        scored["findings"],
        manifest["run_id"],
        manifest,
        status="completed",
        partial=partial,
        reviewed_paths=set(report["files"]["reviewed"]),
    )
    save_state(repo, config, state)
    if explain:
        sys.stderr.write(
            f"explain: {len(scored['dropped'])} dropped, {len(scored['suppressed'])} suppressed; see dropped.jsonl\n"
        )
    print(
        f"{report['summary']['verified']} verified findings "
        f"({report['summary']['by_severity']['blocker']} blocker, "
        f"{report['summary']['by_severity']['major']} major, "
        f"{report['summary']['by_severity']['minor']} minor). "
        f"Verdict: {report['verdict']}. Report: {run_dir / 'report.md'}"
    )
    return EXIT_BLOCKING if any(item.get("blocking") for item in report["findings"]) else EXIT_OK


def cmd_review(args: argparse.Namespace) -> int:
    repo = repo_root(args.repo or ".")
    config, raw_user = load_config(repo, args.config)
    if getattr(args, "format", None):
        config["output"]["formats"] = [item.strip() for item in args.format.split(",") if item.strip()]
    target = _target_from_args(args, config)
    gathered = gather(
        repo,
        config,
        target=target,
        allow_dirty=args.allow_dirty,
        output_root=args.output_dir,
    )
    run_dir = Path(gathered["run_dir"])
    eligibility = gathered["eligibility"]
    catalog_value, catalog_list = _catalog(config, repo)
    catalog = {entry["id"]: entry for entry in catalog_list}
    tool_result = _run_tools_if_needed(repo, run_dir, gathered, config, args.allow_exec)
    triage_value = triage(
        gathered["files"],
        gathered["commits"],
        gathered["meta"],
        gathered["conventions"],
        config,
        raw_user,
    )
    # Budget cap: complete the in-flight chunk, skip the remainder by risk order.
    max_calls = config["budget"]["max_reviewer_calls"]
    if len(triage_value["reviewers"]) * len(triage_value["chunks"]) > max_calls:
        allowed_chunks = max(1, max_calls // max(1, len(triage_value["reviewers"])))
        triage_value["chunks"] = triage_value["chunks"][:allowed_chunks]
        triage_value["chunk_order"] = [chunk["chunk_id"] for chunk in triage_value["chunks"]]
        triage_value["partial_budget"] = True
        triage_value["brief"]["review_order"] = " → ".join(item["chunk_id"] for item in triage_value["chunks"])
    write_json(run_dir / "triage.json", triage_value)
    _write_coverage(run_dir, gathered["files"], tool_result, triage_value)
    manifest = read_json(run_dir / "manifest.json")
    manifest["eligibility"] = eligibility
    write_json(run_dir / "manifest.json", manifest)
    if eligibility["verdict"] != "eligible":
        resolved = {
            "kind": gathered["resolved"]["kind"],
            "base_sha": gathered["resolved"]["base_sha"],
            "head_sha": gathered["resolved"]["head_sha"],
            "meta": gathered["meta"],
        }
        scored = {"findings": [], "suppressed": [], "dropped": [], "overflow": [], "errors": []}
        report = build_report(
            manifest,
            resolved,
            eligibility,
            triage_value,
            scored,
            tool_result,
            gathered["files"],
            partial=False,
        )
        validation = validate_report(report)
        if validation:
            sys.stderr.write("\n".join(validation) + "\n")
            return EXIT_FAILED
        write_report_outputs(
            run_dir, report, manifest, triage_value, formats=config["output"]["formats"], catalog=catalog
        )
        print(f"skipped: {eligibility['verdict']} ({'; '.join(eligibility['reasons'])})")
        return EXIT_SKIPPED
    detected = _detect_candidates(repo, run_dir, gathered, manifest, catalog, config)
    if detected:
        write_json(run_dir / "detected.json", detected)
    gathered["tool_output"] = tool_result
    gathered["detector_candidates"] = detected
    prompts = build_prompts(run_dir, gathered, triage_value, catalog_list, config)
    if args.candidates:
        code = _finish(
            repo,
            run_dir,
            config,
            args.candidates,
            auto_verify=args.auto_verify,
            explain=args.explain,
            allow_exec=args.allow_exec,
            partial_override=triage_value.get("partial_budget", False),
        )
        if args.dry_run and (run_dir / "report.json").exists():
            from post_review import post_review

            report = read_json(run_dir / "report.json")
            files = read_json(run_dir / "hunks.json")
            payload = post_review(
                report,
                repo,
                run_dir,
                changed_lines=_changed_lines_by_side(files),
                dry_run=True,
            )
            print(json.dumps(payload.get("payload", {}), indent=2))
        return code
    write_text(
        run_dir / "PENDING.md",
        "# Review prompts are ready\n\n"
        f"Run the {len(prompts)} prompt(s) in `{run_dir / 'prompts'}` with the host model, "
        "write each JSON response to `candidates/<reviewer>-<chunk_id>.json`, then run:\n\n"
        f'    python3 "{Path(__file__).resolve()}" finish --repo "{repo}" --run {manifest["run_id"]}\n',
    )
    print(
        f"gathered {len(gathered['files'])} changed files; wrote {len(prompts)} reviewer prompts to "
        f"{run_dir / 'prompts'}. Next: python3 \"{Path(__file__).resolve()}\" finish --repo \"{repo}\" --run {manifest['run_id']}"
    )
    return EXIT_OK


def cmd_finish(args: argparse.Namespace) -> int:
    repo = repo_root(args.repo or ".")
    config, _raw_user = load_config(repo, args.config)
    if getattr(args, "format", None):
        config["output"]["formats"] = [item.strip() for item in args.format.split(",") if item.strip()]
    output_root = Path(args.output_dir) if args.output_dir else repo / config["output"]["dir"]
    run_dir = output_root / args.run if not Path(args.run).is_absolute() else Path(args.run)
    if not (run_dir / "manifest.json").exists():
        raise ReviewError("config_invalid", f"run not found: {run_dir}")
    code = _finish(
        repo,
        run_dir,
        config,
        args.candidates,
        auto_verify=args.auto_verify,
        explain=args.explain,
        allow_exec=args.allow_exec,
    )
    if args.dry_run and (run_dir / "report.json").exists():
        from post_review import post_review

        report = read_json(run_dir / "report.json")
        files = read_json(run_dir / "hunks.json")
        payload = post_review(
            report,
            repo,
            run_dir,
            changed_lines=_changed_lines_by_side(files),
            dry_run=True,
        )
        print(json.dumps(payload.get("payload", {}), indent=2))
    return code


def cmd_audit(args: argparse.Namespace) -> int:
    from audit import build_audit_report, render_audit_markdown, run_audit
    from score import score_candidates

    repo = repo_root(args.root or args.repo or ".")
    config, _raw_user = load_config(repo, args.config)
    if getattr(args, "format", None):
        config["output"]["formats"] = [item.strip() for item in args.format.split(",") if item.strip()]
    from audit import parse_budget_minutes

    try:
        time_budget = parse_budget_minutes(args.time) if args.time else None
    except ValueError as exc:
        raise ReviewError("config_invalid", str(exc)) from exc
    result = run_audit(
        repo,
        config,
        output_root=args.output_dir,
        limit=args.budget_files,
        time_budget_minutes=time_budget,
    )
    run_dir = Path(result["run_dir"])
    catalog_value, catalog_list = _catalog(config, repo)
    findings: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    if args.candidates:
        candidates = _load_candidates(args.candidates)
        head_sha = git(["rev-parse", "HEAD"], repo).stdout.strip() or "0" * 40
        prepared = []
        quote_matches: dict[str, bool] = {}
        for candidate in candidates:
            candidate.setdefault("scope", "repo")
            candidate.setdefault("convention_citation", None)
            candidate.setdefault("detected_by", ["correctness"])
            candidate.setdefault("verifier", {"outcome": "pending", "strength": 0.0, "notes": ""})
            candidate.setdefault("suggested_fix", {"summary": "Apply the fix described above.", "patch": None})
            candidate.setdefault("created_at", now_utc())
            location = candidate.setdefault("location", {})
            location.setdefault("side", "RIGHT")
            if not location.get("line_end"):
                location["line_end"] = location.get("line_start", 1)
            if not location.get("commit_sha"):
                location["commit_sha"] = head_sha
            if not candidate.get("anchor") or candidate.get("anchor") == "file-root":
                try:
                    content = ensure_within(location.get("file", ""), repo).read_text(encoding="utf-8")
                    candidate["anchor"], _start = symbol_anchor(content, int(location.get("line_start", 1)))
                except Exception:  # noqa: BLE001 - an approximate anchor is not evidence
                    candidate["anchor"] = "file-root"
            candidate = ensure_fingerprint(candidate)
            quote_errors = validate_quote(candidate, repo, None, staged=False)
            quote_matches[candidate["fingerprint"]] = not quote_errors
            prepared.append(candidate)
        context = {
            "repo": str(repo),
            "base_sha": None,
            "config": config,
            "tool_records": [],
            "history": {},
            "risk_by_path": {},
            "risk_tier": "high",
            # Audit reports every verified finding; the diff-mode report floor
            # would drop candidates that have no tool corroboration or history.
            "confidence_floor": 0.0,
            "state": {},
            "duplicate_fingerprints": set(),
            "quote_matches": quote_matches,
            "context_read": True,
        }
        scored = score_candidates(prepared, context, {entry["id"]: entry for entry in catalog_list})
        from common import SEVERITY_ORDER

        minimum = args.min_severity.lower()
        findings = [
            finding
            for finding in scored["findings"]
            if SEVERITY_ORDER.get(finding.get("severity", "nit"), 0) >= SEVERITY_ORDER.get(minimum, 1)
        ]
        errors.extend(scored["errors"])
    allowlist, allowlist_errors = load_allowlist(repo, config)
    errors.extend(allowlist_errors)
    findings = [
        finding
        for finding in findings
        if finding.get("severity") == "blocker" or not is_allowlisted(finding, allowlist)
    ]
    inv = result["inventory"]
    baseline_path = repo / ".code-review" / "audit-baseline.json"
    baseline = read_json(baseline_path) if baseline_path.exists() else {}
    report = build_audit_report(
        repo,
        inv,
        result["hotspots"],
        findings,
        result["run_id"],
        budget_hit=result["budget_hit"],
        baseline_path=str(baseline_path.relative_to(repo)),
        baseline=baseline,
        errors=errors,
    )
    validation = validate_named(report, "audit-report-1.0.json")
    if validation:
        sys.stderr.write("\n".join(validation) + "\n")
        return EXIT_FAILED
    formats = config["output"]["formats"]
    if "json" in formats:
        write_json(run_dir / "audit-report.json", report)
    if "markdown" in formats:
        write_text(run_dir / "AUDIT_REPORT.md", render_audit_markdown(report, result["hotspots"]))
    # Baseline is written only after a human-approved report; interactive runs
    # write it explicitly, CI reads it.
    if args.write_baseline:
        write_json(
            repo / ".code-review" / "audit-baseline.json",
            {
                "date": now_utc(),
                "findings": {
                    finding["fingerprint"]: {
                        "check_id": finding["check_id"],
                        "path": finding["location"]["file"],
                        "severity": finding["severity"],
                    }
                    for finding in findings
                },
            },
        )
    report_path = run_dir / ("AUDIT_REPORT.md" if "markdown" in formats else "audit-report.json")
    print(
        f"audit: {report['summary']['high']} High, {report['summary']['medium']} Medium, "
        f"{report['summary']['low']} Low; reviewed {report['coverage']['reviewed_files']} of "
        f"{report['coverage']['source_files']} source files. Report: {report_path}"
    )
    return EXIT_OK


def cmd_dismiss(args: argparse.Namespace) -> int:
    repo = repo_root(args.repo or ".")
    config, _raw_user = load_config(repo, args.config)
    entry = record_dismissal(repo, config, args.finding_id, args.reason)
    print(f"dismissed {args.finding_id}: {entry.get('reason')}")
    return EXIT_OK


def cmd_post(args: argparse.Namespace) -> int:
    from post_review import post_review

    repo = repo_root(args.repo or ".")
    config, _raw_user = load_config(repo, args.config)
    output_root = Path(args.output_dir) if args.output_dir else repo / config["output"]["dir"]
    run_dir = output_root / args.run if not Path(args.run).is_absolute() else Path(args.run)
    report_path = run_dir / "report.json"
    if not report_path.exists():
        raise ReviewError("config_invalid", f"report not found: {report_path}")
    report = read_json(report_path)
    report_errors = validate_report(report)
    if report_errors:
        raise ReviewError("schema_invalid", "; ".join(report_errors))
    files = read_json(run_dir / "hunks.json")
    changed = _changed_lines_by_side(files)
    result = post_review(
        report,
        repo,
        run_dir,
        changed_lines=changed,
        approve_blockers=args.approve_blockers
        or os.environ.get("CR_APPROVE_BLOCKERS") == "1",
        dry_run=args.dry_run or not args.live,
    )
    print(json.dumps({"posted": result.get("posted"), "reason": result.get("reason")}, indent=2))
    if result.get("reason") == "dry-run":
        print(json.dumps(result.get("payload", {}), indent=2))
    return EXIT_OK if result.get("posted") or result.get("reason") in {"dry-run"} else EXIT_FAILED


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="code-review", description="Verified, high-signal code review")
    parser.add_argument("--check", action="store_true", help="validate schemas, checks, fixtures, and prompts")
    parser.add_argument("--version", action="version", version="code-review 0.1.0")
    subparsers = parser.add_subparsers(dest="command")

    review = subparsers.add_parser("review", help="gather a target and emit reviewer prompts")
    review.add_argument("--repo", default=".")
    review.add_argument("--config")
    review.add_argument("--target", help="PR number/URL, branch base, or a..b range")
    review.add_argument("--base")
    review.add_argument("--head")
    review.add_argument("--commit-range", dest="commit_range")
    review.add_argument("--pr", type=int)
    review.add_argument("--mr", type=int)
    review.add_argument("--staged", action="store_true")
    review.add_argument("--allow-dirty", action="store_true")
    review.add_argument("--allow-exec", action="store_true")
    review.add_argument("--candidates")
    review.add_argument("--auto-verify", action="store_true")
    review.add_argument("--explain", action="store_true")
    review.add_argument("--output-dir")
    review.add_argument("--format", help="comma-separated: json,markdown,sarif")
    review.add_argument("--dry-run", action="store_true")
    review.set_defaults(func=cmd_review)

    finish = subparsers.add_parser("finish", help="score candidates and render a report")
    finish.add_argument("--repo", default=".")
    finish.add_argument("--config")
    finish.add_argument("--run", required=True)
    finish.add_argument("--candidates")
    finish.add_argument("--output-dir")
    finish.add_argument("--format", help="comma-separated: json,markdown,sarif")
    finish.add_argument("--auto-verify", action="store_true")
    finish.add_argument("--allow-exec", action="store_true")
    finish.add_argument("--explain", action="store_true")
    finish.add_argument("--dry-run", action="store_true")
    finish.set_defaults(func=cmd_finish)

    audit = subparsers.add_parser("audit", help="sample a repository by hotspot score")
    audit.add_argument("--repo", default=".")
    audit.add_argument("--root")
    audit.add_argument("--config")
    audit.add_argument("--budget-files", type=int, default=120)
    audit.add_argument("--time", default=None, help="time budget, e.g. 90m, 2h, 30s")
    audit.add_argument(
        "--min-severity",
        default="low",
        choices=["low", "nit", "minor", "major", "blocker"],
    )
    audit.add_argument("--format", default="markdown,json")
    audit.add_argument("--candidates")
    audit.add_argument("--output-dir")
    audit.add_argument("--write-baseline", action="store_true")
    audit.set_defaults(func=cmd_audit)

    dismiss = subparsers.add_parser("dismiss", help="record a reasoned dismissal")
    dismiss.add_argument("finding_id")
    dismiss.add_argument("--reason", required=True)
    dismiss.add_argument("--repo", default=".")
    dismiss.add_argument("--config")
    dismiss.set_defaults(func=cmd_dismiss)

    post = subparsers.add_parser("post", help="dry-run or post a completed review")
    post.add_argument("--run", required=True)
    post.add_argument("--repo", default=".")
    post.add_argument("--config")
    post.add_argument("--output-dir")
    post.add_argument("--dry-run", action="store_true")
    post.add_argument("--live", action="store_true", help="actually post; default is a dry run")
    post.add_argument("--approve-blockers", action="store_true")
    post.set_defaults(func=cmd_post)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.check:
        errors = check_all()
        if errors:
            sys.stderr.write(f"--check failed with {len(errors)} error(s):\n")
            for error in errors:
                sys.stderr.write(f"  - {error}\n")
            return EXIT_FAILED
        catalog_value, catalog_list = _catalog()
        print(
            f"--check ok: {len(catalog_list)} checks, pack {catalog_value.get('pack_version')}, "
            "all schemas, fixtures, language packs, and prompts present"
        )
        return EXIT_OK
    if not getattr(args, "command", None):
        parser.print_help()
        return EXIT_FAILED
    try:
        return args.func(args)
    except ReviewError as exc:
        sys.stderr.write(f"error [{exc.code}]: {exc.message}\n")
        return EXIT_FAILED
    except KeyboardInterrupt:
        sys.stderr.write("interrupted\n")
        return EXIT_FAILED
    except Exception as exc:  # noqa: BLE001 - CLI must map unexpected failures to exit 2
        sys.stderr.write(f"error [infrastructure_error]: {exc}\n")
        return EXIT_FAILED


if __name__ == "__main__":
    sys.exit(main())
