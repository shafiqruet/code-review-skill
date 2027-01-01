"""Full-repository audit mode (§17)."""

from __future__ import annotations

import re
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from common import (
    SEVERITY_ORDER,
    classify_path,
    git,
    language_for_path,
    now_utc,
    run_id_for,
    write_json,
)
from dedupe import ensure_fingerprint
from render_report import public_finding

SKIP_DIRS = {
    ".git",
    ".code-review",
    ".scratch",
    ".claude",
    ".agents",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    ".venv",
    "venv",
    "node_modules",
    "vendor",
    "third_party",
    "target",
    "dist",
    "build",
    "__pycache__",
    "coverage",
    "htmlcov",
    ".next",
    ".nuxt",
    ".cache",
}
SOURCE_SUFFIXES = {".rs", ".ts", ".tsx", ".js", ".jsx", ".py", ".go", ".java", ".cs", ".kt", ".swift", ".php", ".rb", ".c", ".h", ".cc", ".cpp", ".zig", ".dart"}


def _is_source(path: Path, repo: Path) -> bool:
    rel = str(path.relative_to(repo)).replace("\\", "/")
    classification = classify_path(rel)
    if classification in {"generated", "vendored", "lockfile", "binary"}:
        return False
    if path.suffix.lower() in SOURCE_SUFFIXES:
        return True
    try:
        first = path.read_text(encoding="utf-8", errors="ignore").split("\n", 1)[0]
    except OSError:
        return False
    return first.startswith("#!") and any(token in first for token in ("python", "node", "bash", "sh"))


def inventory(repo: str | Path) -> dict[str, Any]:
    repo = Path(repo).resolve()
    files: list[dict[str, Any]] = []
    for path in sorted(repo.rglob("*")):
        if not path.is_file():
            continue
        rel_parts = set(path.relative_to(repo).parts)
        if rel_parts & SKIP_DIRS:
            continue
        rel = str(path.relative_to(repo)).replace("\\", "/")
        source = _is_source(path, repo)
        entry = {
            "path": rel,
            "language": language_for_path(rel) or "text",
            "source": source,
            "classification": classify_path(rel),
            "loc": 0,
            "complexity": 0,
        }
        if source:
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                text = ""
            entry["loc"] = text.count("\n") + (1 if text and not text.endswith("\n") else 0)
            entry["complexity"] = _complexity(text)
        files.append(entry)
    source_count = sum(1 for item in files if item["source"])
    return {
        "root": str(repo),
        "files": files,
        "source_files": source_count,
        "total_files": len(files),
        "degraded_files": [item["path"] for item in files if item["source"] and item["language"] == "text"],
    }


def _complexity(text: str) -> int:
    branches = len(re.findall(r"\b(if|elif|else|for|while|match|case|&&|\|\||and|or)\b", text))
    return min(200, branches)


def _normalize(values: dict[str, float]) -> dict[str, float]:
    if not values:
        return {}
    ordered = sorted(values.values())
    index = max(0, int(len(ordered) * 0.95) - 1)
    p95 = ordered[min(index, len(ordered) - 1)] or 1.0
    return {key: min(1.0, value / p95) for key, value in values.items()}


def parse_budget_minutes(value: str) -> float:
    """Parse a duration like ``90m``, ``2h`` or ``30s`` into minutes."""
    match = re.fullmatch(r"\s*(\d+)\s*([smh])\s*", str(value))
    if not match:
        raise ValueError(f"invalid time budget {value!r}; use e.g. 90m, 2h, or 30s")
    amount = int(match.group(1))
    unit = match.group(2)
    return amount / 60.0 if unit == "s" else amount * 60.0 if unit == "h" else float(amount)


def _git_name_counts(repo: Path, args: list[str]) -> Counter[str]:
    """Count how many commits in a git log touched each path, in one subprocess."""
    proc = git(args, repo, timeout=120)
    if proc.returncode != 0:
        return Counter()
    counts: Counter[str] = Counter()
    for line in proc.stdout.splitlines():
        path = line.strip()
        if path:
            counts[path] += 1
    return counts


def hotspot_scores(
    repo: str | Path,
    inv: dict[str, Any],
    time_budget_minutes: float | None = None,
) -> list[dict[str, Any]]:
    repo = Path(repo)
    source = [item for item in inv["files"] if item["source"]]
    deadline = time.monotonic() + time_budget_minutes * 60.0 if time_budget_minutes else None
    texts: dict[str, str] = {}
    for item in inv["files"]:
        try:
            texts[item["path"]] = (repo / item["path"]).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            texts[item["path"]] = ""
    churn_counts: Counter[str] = Counter()
    bug_counts: Counter[str] = Counter()
    if deadline is None or time.monotonic() < deadline:
        churn_counts = _git_name_counts(
            repo, ["log", "--since=180.days", "--format=", "--name-only"]
        )
    if deadline is None or time.monotonic() < deadline:
        bug_counts = _git_name_counts(
            repo, ["log", "--since=365.days", "--grep=^fix", "--format=", "--name-only"]
        )
    churn: dict[str, float] = {}
    bugs: dict[str, float] = {}
    fan_in: dict[str, float] = {}
    test_gap: dict[str, float] = {}
    complexity: dict[str, float] = {}
    for item in source:
        path = item["path"]
        churn[path] = float(churn_counts.get(path, 0))
        bugs[path] = float(bug_counts.get(path, 0))
        complexity[path] = float(item.get("complexity", 0))
        stem = Path(path).stem
        if stem and len(stem) > 2:
            references = [
                other
                for other, text in texts.items()
                if other != path and stem in text
            ]
        else:
            references = []
        fan_in[path] = float(min(50, len(references)))
        stem_lower = stem.lower()
        has_test = any(
            other.get("classification") == "test"
            and (
                Path(other["path"]).stem.lower() == stem_lower
                or Path(other["path"]).stem.lower() == f"test_{stem_lower}"
                or Path(other["path"]).stem.lower() == f"{stem_lower}_test"
                or Path(other["path"]).stem.lower().endswith(f"_{stem_lower}")
            )
            for other in inv["files"]
        )
        test_gap[path] = 0.0 if has_test else 1.0
    churn_n = _normalize(churn)
    bugs_n = _normalize(bugs)
    fan_n = _normalize(fan_in)
    complexity_n = _normalize(complexity)
    ranked = []
    for item in source:
        path = item["path"]
        score = (
            0.30 * churn_n.get(path, 0.0)
            + 0.25 * complexity_n.get(path, 0.0)
            + 0.20 * fan_n.get(path, 0.0)
            + 0.15 * test_gap.get(path, 0.0)
            + 0.10 * bugs_n.get(path, 0.0)
        )
        ranked.append(
            {
                "path": path,
                "score": round(score, 4),
                "signals": {
                    "churn": round(churn_n.get(path, 0.0), 4),
                    "complexity": round(complexity_n.get(path, 0.0), 4),
                    "fan_in": round(fan_n.get(path, 0.0), 4),
                    "test_gap": test_gap.get(path, 0.0),
                    "bug_history": round(bugs_n.get(path, 0.0), 4),
                },
            }
        )
    ranked.sort(key=lambda item: (-item["score"], item["path"]))
    return ranked


def select_hotspots(ranked: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    return ranked[:limit]


def improvements_from(findings: list[dict[str, Any]], hotspots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    suggestions: list[dict[str, Any]] = []
    by_check: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for finding in findings:
        by_check[finding.get("check_id", "")].append(finding)
    for check_id, items in sorted(by_check.items(), key=lambda pair: -len(pair[1])):
        if len(items) < 2 or len(suggestions) >= 8:
            continue
        paths = sorted({item["location"]["file"] for item in items})
        suggestions.append(
            {
                "id": f"IMP-{len(suggestions) + 1:02d}",
                "title": f"Reduce repeated {check_id} findings",
                "evidence": f"{len(items)} verified findings in {len(paths)} files: {', '.join(paths[:5])}",
                "impact": "medium",
                "effort": "M",
                "first_step": f"Fix the highest-confidence {check_id} finding and codify the pattern in the check pack.",
            }
        )
    if not suggestions and hotspots:
        top = hotspots[0]
        suggestions.append(
            {
                "id": "IMP-01",
                "title": "Review the highest-risk file before the next change",
                "evidence": f"{top['path']} has hotspot score {top['score']} (highest in the inventory)",
                "impact": "medium",
                "effort": "S",
                "first_step": f"Read {top['path']} end to end and add a regression test for its least-covered branch.",
            }
        )
    return suggestions


def _audit_label(finding: dict[str, Any]) -> str:
    if finding["severity"] == "blocker":
        return "High"
    if finding["severity"] == "major":
        return "High" if finding.get("confidence", 0) >= 0.80 else "Medium"
    return "Low"


def build_audit_report(
    repo: str | Path,
    inv: dict[str, Any],
    hotspots: list[dict[str, Any]],
    findings: list[dict[str, Any]],
    run_id: str,
    check_pack_version: str = "1.0.0",
    skill_version: str = "0.1.0",
    budget_hit: bool = False,
    baseline_path: str = ".code-review/audit-baseline.json",
    baseline: dict[str, Any] | None = None,
    errors: list[dict[str, Any]] | None = None,
    tool_coverage_pct: float = 0.0,
) -> dict[str, Any]:
    findings = sorted(
        [public_finding(ensure_fingerprint(item)) for item in findings],
        key=lambda item: (-SEVERITY_ORDER.get(item.get("severity", "nit"), 0), -item.get("confidence", 0.0)),
    )
    caps = {"High": 10, "Medium": 15, "Low": 20}
    seen: Counter[str] = Counter()
    for finding in findings:
        label = _audit_label(finding)
        seen[label] += 1
        finding["displayed"] = seen[label] <= caps[label]
    covered = [item["path"] for item in hotspots]
    labels = Counter(_audit_label(item) for item in findings)
    baseline = baseline or {}
    prior = baseline.get("findings", {})
    new = existing = fixed = 0
    for finding in findings:
        if finding["fingerprint"] in prior:
            existing += 1
        else:
            new += 1
    fixed = len(set(prior) - {finding["fingerprint"] for finding in findings})
    scorecard_map: dict[str, dict[str, Any]] = {}
    for item in inv["files"]:
        if not item["source"]:
            continue
        area = item["path"].split("/", 1)[0] if "/" in item["path"] else "root"
        scorecard_map.setdefault(area, {"area": area, "files": 0, "high": 0, "medium": 0, "low": 0})
        scorecard_map[area]["files"] += 1
    for finding in findings:
        area = finding["location"]["file"].split("/", 1)[0] if "/" in finding["location"]["file"] else "root"
        entry = scorecard_map.setdefault(area, {"area": area, "files": 0, "high": 0, "medium": 0, "low": 0})
        entry[_audit_label(finding).lower()] += 1
    improvements = improvements_from(findings, hotspots)
    report = {
        "schema_version": "1.0",
        "run": {
            "run_id": run_id,
            "skill_version": skill_version,
            "check_pack_version": check_pack_version,
            "started_at": now_utc(),
            "finished_at": now_utc(),
        },
        "target": {
            "root": str(Path(repo).resolve()),
            "head_sha": git(["rev-parse", "HEAD"], repo).stdout.strip() or "0" * 40,
            "branch": git(["rev-parse", "--abbrev-ref", "HEAD"], repo).stdout.strip() or None,
        },
        "coverage": {
            "source_files": inv["source_files"],
            "reviewed_files": len(covered),
            "tool_coverage_pct": tool_coverage_pct,
            "degraded_files": inv.get("degraded_files", []),
            "budget_hit": budget_hit,
        },
        "summary": {
            "high": labels.get("High", 0),
            "medium": labels.get("Medium", 0),
            "low": labels.get("Low", 0),
            "new": new,
            "existing": existing,
            "fixed": fixed,
            "improvements": len(improvements),
        },
        "scorecard": [scorecard_map[key] for key in sorted(scorecard_map)],
        "findings": findings,
        "improvements": improvements,
        "baseline": {
            "path": baseline_path,
            "date": baseline.get("date", now_utc()),
        },
        "errors": errors or [],
    }
    return report


def render_audit_markdown(report: dict[str, Any], hotspots: list[dict[str, Any]]) -> str:
    coverage = report["coverage"]
    summary = report["summary"]
    total = coverage["source_files"] or 1
    pct = round(100.0 * coverage["reviewed_files"] / total, 1)
    lines = [
        f"# Codebase audit: {Path(report['target']['root']).name} @ {report['target']['head_sha'][:7]}",
        "",
        f"**Coverage** {coverage['reviewed_files']} of {coverage['source_files']} source files ({pct}%) "
        f"deep-reviewed, selected by hotspot score. Static analysis covered {coverage['tool_coverage_pct']}% "
        f"of the inventory. Budget: {'hit' if coverage['budget_hit'] else 'within limits'}.",
        f"**Findings** {summary['high']} High · {summary['medium']} Medium · {summary['low']} Low — "
        f"{summary['new']} new, {summary['existing']} carried over, {summary['fixed']} fixed since baseline.",
        f"**Verdict:** {'partial' if coverage['budget_hit'] else 'completed'} — sampled audit; absence of a finding is not evidence of absence.",
        "",
        "## Scorecard",
        "",
        "| Area | Files | High | Medium | Low |",
        "|---|---|---|---|---|",
    ]
    for entry in report["scorecard"]:
        lines.append(f"| {entry['area']} | {entry['files']} | {entry['high']} | {entry['medium']} | {entry['low']} |")
    lines.append("")
    for label in ("High", "Medium", "Low"):
        items = [item for item in report["findings"] if _audit_label(item) == label]
        lines.append(f"## {label}")
        lines.append("")
        if not items:
            lines.append("No findings.")
            lines.append("")
            continue
        for index, finding in enumerate(items[: 10 if label == "High" else 15 if label == "Medium" else 20], start=1):
            location = finding["location"]
            lines.append(f"### {label[0]}{index}. {finding['title']} — `{location['file']}:{location['line_start']}`")
            lines.append("")
            lines.append(f"**{finding['check_id']}** · confidence {finding['confidence']:.2f} · {finding['dimension']}")
            lines.append("")
            lines.append(f"**Problem** {finding['explanation']}")
            lines.append("")
            lines.append("```")
            lines.append(finding["code_quote"])
            lines.append("```")
            lines.append("")
            lines.append(f"**Trigger** {finding['trigger_scenario']}")
            lines.append("")
            lines.append(f"**Impact** {finding['impact']}")
            lines.append("")
            lines.append(f"**Fix** {finding['suggested_fix']['summary']}")
            lines.append("")
            lines.append(f"**Verified** {finding['verifier']['outcome']} ({finding['verifier']['strength']}) — {finding['verifier']['notes']}")
            lines.append("")
        if len(items) > (10 if label == "High" else 15 if label == "Medium" else 20):
            lines.append(f"+{len(items) - (10 if label == 'High' else 15 if label == 'Medium' else 20)} additional {label} findings in audit-report.json.")
            lines.append("")
    lines.append("## Improvement roadmap")
    lines.append("")
    lines.append("| # | Suggestion | Evidence | Impact | Effort | First step |")
    lines.append("|---|---|---|---|---|---|")
    for improvement in report["improvements"]:
        lines.append(
            f"| {improvement['id']} | {improvement['title']} | {improvement['evidence']} | "
            f"{improvement['impact']} | {improvement['effort']} | {improvement['first_step']} |"
        )
    lines.append("")
    lines.append("## Coverage and limits")
    lines.append("")
    lines.append(f"- **Reviewed** {coverage['reviewed_files']} files: {', '.join(item['path'] for item in hotspots[:20])}")
    lines.append(f"- **Not reviewed** {max(0, coverage['source_files'] - coverage['reviewed_files'])} source files, sampled by hotspot score")
    lines.append(f"- **Budget** {'hit' if coverage['budget_hit'] else 'within limits'}")
    lines.append("- **Not exhaustive.** The audit finds what the hotspot model surfaces.")
    lines.append("")
    lines.append("## Appendix")
    lines.append("")
    lines.append("Fingerprints: `audit-report.json`. Methodology: `docs/audit.md`.")
    lines.append("")
    return "\n".join(lines)


def run_audit(
    repo: str | Path,
    config: dict[str, Any],
    output_root: str | Path | None = None,
    limit: int = 120,
    time_budget_minutes: float | None = None,
) -> dict[str, Any]:
    repo = Path(repo).resolve()
    inv = inventory(repo)
    if time_budget_minutes is None:
        time_budget_minutes = float(config.get("budget", {}).get("max_audit_minutes", 90))
    ranked = hotspot_scores(repo, inv, time_budget_minutes=time_budget_minutes)
    budget_hit = len(ranked) > limit
    hotspots = select_hotspots(ranked, limit)
    run_id = run_id_for(git(["rev-parse", "HEAD"], repo).stdout.strip() or "0" * 40)
    output_root = Path(output_root) if output_root else repo / config["output"]["dir"]
    run_dir = output_root / run_id
    write_json(run_dir / "inventory.json", inv)
    write_json(run_dir / "hotspots.json", hotspots)
    return {
        "repo": str(repo),
        "run_id": run_id,
        "run_dir": str(run_dir),
        "inventory": inv,
        "hotspots": hotspots,
        "budget_hit": budget_hit,
    }
