"""Score the deterministic detectors against the fixture corpus.

Each check ships a failing diff that must produce the golden finding and a
passing diff that must produce nothing. This harness materializes both into
real repositories, runs the detectors, and reports precision and recall per
check. It is the measure of whether the check pack actually detects anything.
"""

from __future__ import annotations

import json

import tempfile
from pathlib import Path
from typing import Any

from fixture_repo import materialize

from collect import discover_conventions
from config import default_config
from common import CHECKS_DIR, classify_path, read_yaml
from detect import DetectContext, detect_all
from parse_diff import parse_unified_diff

CATALOG = read_yaml(CHECKS_DIR / "catalog.yaml")
CATALOG_BY_ID = {entry["id"]: entry for entry in CATALOG["checks"]}


def _fixture_dir(check_id: str) -> Path:
    return CHECKS_DIR / "fixtures" / check_id


def _context(diff_text: str, repo: Path, base_sha: str, head_sha: str) -> DetectContext:
    files = parse_unified_diff(diff_text)
    for record in files:
        record["classification"] = classify_path(record["path"])
    changed = [record["path"] for record in files]
    conventions = discover_conventions(repo, base_sha, changed, default_config())
    return DetectContext(
        repo=repo,
        base_sha=base_sha,
        head_sha=head_sha,
        files=files,
        conventions=conventions,
    )


def _base_context(check_id: str) -> dict[str, str]:
    """Extra files that exist in the base revision of a fixture.

    A fixture that proves a symbol is still referenced outside the diff needs
    the referring file to exist in the repository; `base/` holds it.
    """
    root = _fixture_dir(check_id) / "base"
    if not root.is_dir():
        return {}
    out: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            relative = str(path.relative_to(root)).replace("\\", "/")
            out[relative] = path.read_text(encoding="utf-8")
    return out


def _candidates_for(check_id: str, diff_text: str) -> list[dict[str, Any]]:
    with tempfile.TemporaryDirectory() as directory:
        repo = Path(directory) / "repo"
        extra = _base_context(check_id)
        extra.update(_convention_source(check_id))
        base_sha, head_sha = materialize(diff_text, repo, extra)
        ctx = _context(diff_text, repo, base_sha, head_sha)
        # Only the check under test runs, so one check cannot be credited for
        # another check's hit.
        catalog = {check_id: CATALOG_BY_ID[check_id]}
        return detect_all(ctx, catalog)


def _expected(check_id: str) -> dict[str, Any]:
    return json.loads((_fixture_dir(check_id) / "expected.json").read_text(encoding="utf-8"))


def _convention_source(check_id: str) -> dict[str, str]:
    """The convention file the golden file cites, as a base-revision file.

    A convention check needs the rule to exist in the repository it reviews;
    the fixture diff carries only the changed file, so the harness supplies
    the cited rule verbatim from the golden file.
    """
    expected = _expected(check_id)
    citation = expected.get("convention_citation")
    if not citation:
        return {}
    return {citation["file"]: citation["rule_text"] + "\n"}


def evaluate(check_id: str) -> dict[str, Any]:
    """Run one check's detector against its failing and passing fixtures."""
    directory = _fixture_dir(check_id)
    expected = _expected(check_id)
    failing = (directory / "failing.diff").read_text(encoding="utf-8")
    passing = (directory / "passing.diff").read_text(encoding="utf-8")

    found = _candidates_for(check_id, failing)
    missed = [item for item in found if item["check_id"] != check_id]
    hits = [item for item in found if item["check_id"] == check_id]

    location = expected["location"]
    matched = None
    for hit in hits:
        hit_location = hit["location"]
        if (
            hit_location["file"] == location["file"]
            and hit_location["line_start"] == location["line_start"]
            and hit_location["side"] == location["side"]
        ):
            matched = hit
            break

    false_positives = _candidates_for(check_id, passing)
    return {
        "check_id": check_id,
        "detected": matched is not None,
        "lines": [hit["location"]["line_start"] for hit in hits],
        "expected_line": location["line_start"],
        "expected_side": location["side"],
        "false_positives": len(false_positives),
        "cross_check_hits": len(missed),
        "quote_ok": bool(matched) and expected["code_quote"].split("\n")[0].strip() in matched["code_quote"],
    }


def evaluate_all() -> dict[str, Any]:
    results = []
    for check_id in sorted(CATALOG_BY_ID):
        results.append(evaluate(check_id))
    detected = sum(1 for item in results if item["detected"])
    false_positives = sum(item["false_positives"] for item in results)
    return {
        "results": results,
        "checks": len(results),
        "detected": detected,
        "recall": round(detected / len(results), 4) if results else 0.0,
        "false_positives": false_positives,
    }
