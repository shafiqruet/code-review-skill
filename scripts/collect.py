"""Gather phase: diff, metadata, conventions, history, toolchain (§4.1)."""

from __future__ import annotations

import json
import posixpath
import re
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import quote

from common import (
    ReviewError,
    append_jsonl,
    classify_path,
    detect_injection,
    git,
    glob_match,
    now_utc,
    path_matches_any,
    read_json,
    redact,
    repo_root,
    run,
    run_id_for,
    write_json,
    write_text,
)
from config import load_state
from detect_toolchain import detect_toolchain
from parse_diff import annotate_symbols, diff_hash, parse_unified_diff
from validate import validate_named

ISSUE_RE = re.compile(r"(?:(?:fixes|closes|resolves)\s+)?#(\d+)", re.IGNORECASE)
COMMENT_RE = re.compile(r"^\s*(//|#|/\*|\*|<!--|--)\s*(.*)$")
LOCKFILES = {
    "cargo.lock",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "poetry.lock",
    "go.sum",
    "gemfile.lock",
    "composer.lock",
}
INLINE_SUPPRESSION_RE = re.compile(
    r"code-review:\s*ignore(?:\s+(CR-[A-Z]{3}-\d{3}))?\s+reason:\s*(.+)$",
    re.IGNORECASE,
)
BINARY_SUFFIXES = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".pdf",
    ".woff",
    ".woff2",
    ".so",
    ".dll",
    ".dylib",
    ".wasm",
    ".ico",
    ".zip",
    ".gz",
}


def _sha(repo: Path, ref: str) -> str | None:
    proc = git(["rev-parse", ref], repo)
    if proc.returncode != 0:
        return None
    return proc.stdout.strip()


def remote_url(repo: Path) -> str | None:
    proc = git(["remote", "get-url", "origin"], repo)
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None


GITLAB_HOST_RE = re.compile(r"gitlab[.-]")


def gitlab_project_from_remote(url: str) -> tuple[str, str] | None:
    """Return (url-encoded-safe project path, host) for a GitLab remote URL."""
    url = url.strip()
    https = re.match(r"^https?://([^/]+)/(.+?)(?:\.git)?/?$", url)
    ssh = re.match(r"^(?:[^@]+@)?([^:]+):(.+?)(?:\.git)?/?$", url)
    if https:
        host, project = https.group(1), https.group(2)
    elif ssh and ":" in url and not url.startswith("file:"):
        host, project = ssh.group(1), ssh.group(2)
    else:
        return None
    if not GITLAB_HOST_RE.search(host) and "gitlab" not in host.lower():
        return None
    return project, f"https://{host}"


def is_gitlab_remote(url: str | None) -> bool:
    return bool(url) and gitlab_project_from_remote(url) is not None


def _mr_meta(repo: Path, number: int, project: str, host: str) -> dict[str, Any]:
    """Fetch MR metadata via `glab api`; mirror the GitHub meta keys."""
    api_path = f"projects/{quote(project, safe='')}/merge_requests/{number}"
    env = {"GITLAB_HOST": host} if host else None
    try:
        proc = run(["glab", "api", api_path], cwd=repo, timeout=180, env=env)
    except FileNotFoundError:
        raise ReviewError(
            "mr_metadata_unavailable",
            "glab is not installed or not on PATH; install glab or fallback: "
            "git diff --find-renames --unified=0 origin/main...HEAD",
        ) from None
    if proc.returncode != 0:
        raise ReviewError(
            "mr_metadata_unavailable",
            f"glab api {api_path} failed: {proc.stderr.strip()}; "
            "fallback: git diff --find-renames --unified=0 origin/main...HEAD",
        )
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise ReviewError("mr_metadata_unavailable", f"glab api returned invalid JSON: {exc}") from exc
    return {
        "mr": number,
        "title": data.get("title", ""),
        "body": data.get("description", "") or "",
        "state": data.get("state", ""),
        "author": data.get("author") or {},
        "source_branch": data.get("source_branch", ""),
        "baseRefName": data.get("target_branch", ""),
        "headRefOid": data.get("sha", ""),
        "diff_refs": data.get("diff_refs") or {},
        "url": data.get("web_url", ""),
        "labels": data.get("labels", []),
    }


def _merge_base(repo: Path, base: str, head: str) -> str | None:
    proc = git(["merge-base", base, head], repo)
    if proc.returncode != 0:
        return None
    return proc.stdout.strip()


def _empty_tree(repo: Path) -> str:
    proc = git(["hash-object", "-t", "tree", "/dev/null"], repo)
    return proc.stdout.strip() if proc.returncode == 0 else "0" * 40


def _target_args(target: dict[str, Any]) -> list[str]:
    return list(target.get("path_filters") or [])


def _run_diff(
    repo: Path, target: dict[str, Any], base: str, head: str, staged: bool
) -> str:
    pathspec = _target_args(target)
    if target["kind"] == "pr":
        number = target.get("pr")
        proc = run(["gh", "pr", "diff", str(number)], cwd=repo, timeout=180)
        if proc.returncode != 0:
            raise ReviewError(
                "pr_metadata_unavailable",
                f"gh pr diff {number} failed: {proc.stderr.strip()}; fallback: "
                f"git diff --find-renames --unified=0 {base}...{head}",
            )
        return proc.stdout
    if staged:
        args = ["diff", "--cached", "--find-renames", "--find-copies", "--unified=0", "--no-color"]
    else:
        args = [
            "diff",
            "--find-renames",
            "--find-copies",
            "--unified=0",
            "--no-color",
            f"{base}...{head}",
        ]
    if pathspec:
        args.append("--")
        args.extend(pathspec)
    proc = git(args, repo, timeout=180)
    if proc.returncode != 0:
        raise ReviewError("diff_parse_failed", f"git diff failed: {proc.stderr.strip()}")
    return proc.stdout


def _name_status(repo: Path, target: dict[str, Any], base: str, head: str, staged: bool) -> dict[str, str]:
    if target["kind"] == "pr":
        return {}
    if staged:
        args = ["diff", "--cached", "--name-status", "--find-renames", "--find-copies"]
    else:
        args = ["diff", "--name-status", "--find-renames", "--find-copies", f"{base}...{head}"]
    pathspec = _target_args(target)
    if pathspec:
        args.append("--")
        args.extend(pathspec)
    proc = git(args, repo, timeout=120)
    statuses: dict[str, str] = {}
    for line in proc.stdout.split("\n"):
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        code = parts[0]
        if code.startswith("R") and len(parts) >= 3:
            statuses[parts[2]] = code
            statuses[parts[1]] = code
        else:
            statuses[parts[1]] = code
    return statuses


def _numstat(repo: Path, target: dict[str, Any], base: str, head: str, staged: bool) -> dict[str, tuple[int | None, int | None]]:
    if target["kind"] == "pr":
        return {}
    if staged:
        args = ["diff", "--cached", "--numstat", "--find-renames", "--find-copies"]
    else:
        args = ["diff", "--numstat", "--find-renames", "--find-copies", f"{base}...{head}"]
    pathspec = _target_args(target)
    if pathspec:
        args.append("--")
        args.extend(pathspec)
    proc = git(args, repo, timeout=120)
    out: dict[str, tuple[int | None, int | None]] = {}
    for line in proc.stdout.split("\n"):
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        added = None if parts[0] == "-" else int(parts[0])
        removed = None if parts[1] == "-" else int(parts[1])
        out[parts[2]] = (added, removed)
    return out


def _submodule_paths(repo: Path, target: dict[str, Any], base: str, head: str, staged: bool) -> set[str]:
    if target["kind"] == "pr":
        return set()
    if staged:
        args = ["diff", "--cached", "--raw", "--find-renames"]
    else:
        args = ["diff", "--raw", "--find-renames", f"{base}...{head}"]
    proc = git(args, repo, timeout=120)
    paths: set[str] = set()
    for line in proc.stdout.split("\n"):
        if not line.startswith(":"):
            continue
        meta, _, path = line.partition("\t")
        fields = meta[1:].split()
        if len(fields) >= 2 and "160000" in {fields[0], fields[1]}:
            paths.add(path)
    return paths


def _inline_suppressions(files: list[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    marker = config.get("suppression", {}).get("inline_marker", "code-review: ignore")
    pattern = re.compile(
        re.escape(marker) + r"(?:\s+(CR-[A-Z]{3}-\d{3}))?\s+reason:\s*(.+)$",
        re.IGNORECASE,
    )
    suppressions: list[dict[str, Any]] = []
    for record in files:
        path = record.get("path", "")
        for hunk in record.get("hunks", []):
            for line in hunk.get("lines", []):
                number = line.get("new_line") or line.get("old_line")
                text = line.get("text", "")
                match = pattern.search(text)
                if match and number and match.group(2).strip():
                    suppressions.append(
                        {
                            "path": path,
                            "line": int(number),
                            "check_id": match.group(1),
                            "reason": match.group(2).strip(),
                        }
                    )
    return suppressions


def _frontmatter_paths(text: str) -> list[str]:
    if not text.startswith("---"):
        return []
    end = text.find("\n---", 3)
    if end == -1:
        return []
    block = text[3:end].strip("\n")
    paths: list[str] = []
    in_paths = False
    for line in block.split("\n"):
        if re.match(r"^\s*paths\s*:", line):
            in_paths = True
            inline = line.split(":", 1)[1].strip()
            if inline.startswith("["):
                paths.extend(item.strip().strip("'\"") for item in inline.strip("[]").split(",") if item.strip())
            continue
        if in_paths:
            match = re.match(r"^\s*-\s*(.+)$", line)
            if match:
                paths.append(match.group(1).strip().strip("'\""))
            elif line.strip() and not line.startswith(" "):
                in_paths = False
    return paths


def _read_at(repo: Path, sha: str, path: str) -> str | None:
    proc = git(["show", f"{sha}:{path}"], repo, timeout=60)
    if proc.returncode != 0:
        return None
    return proc.stdout


def _import_paths(path: str, imported: str) -> list[str]:
    """Resolve an ``@import`` target without stripping leading dots from names."""
    imported = imported.strip().replace("\\", "/")
    if not imported or imported.startswith("/"):
        return []
    if imported.startswith(("./", "../")):
        base = posixpath.dirname(path)
        candidate = posixpath.normpath(posixpath.join(base, imported))
        return [] if candidate == ".." or candidate.startswith("../") else [candidate]
    candidates = [posixpath.normpath(imported)]
    if "/" in path:
        relative = posixpath.normpath(posixpath.join(posixpath.dirname(path), imported))
        if relative not in candidates and relative != ".." and not relative.startswith("../"):
            candidates.append(relative)
    return [candidate for candidate in candidates if candidate != ".." and not candidate.startswith("../")]


def _resolve_imports(repo: Path, sha: str, path: str, text: str, seen: set[str]) -> list[tuple[str, str]]:
    """Return [(path, text)] for @import lines, recursively."""
    out: list[tuple[str, str]] = []
    if path in seen:
        return out
    seen.add(path)
    for line in text.split("\n"):
        match = re.match(r"^\s*@([^\s]+)\s*$", line)
        if not match:
            continue
        for imported in _import_paths(path, match.group(1)):
            imported_text = _read_at(repo, sha, imported)
            if imported_text is None:
                continue
            out.append((imported, imported_text))
            out.extend(_resolve_imports(repo, sha, imported, imported_text, seen))
            break
    return out


def _rule_kind(path: str) -> str:
    name = Path(path).name
    lower = path.lower()
    if name in {"CLAUDE.md", "AGENTS.md"}:
        return "agent"
    if name == "CONTRIBUTING.md":
        return "contributing"
    if lower.startswith(".claude/rules/") or lower.startswith("rules/"):
        return "rules_dir"
    if name == "CODEOWNERS":
        return "codeowners"
    if name in {"PULL_REQUEST_TEMPLATE.md", "pull_request_template.md"}:
        return "pr_template"
    return "lint_config"


def _rules_from_text(path: str, text: str, scope: str, paths_scope: list[str], changed: list[str]) -> list[dict[str, Any]]:
    if paths_scope and not any(path_matches_any(item, paths_scope) for item in changed):
        return []
    rules: list[dict[str, Any]] = []
    in_fence = False
    frontmatter_end = 0
    if text.startswith("---"):
        idx = text.find("\n---", 3)
        if idx != -1:
            frontmatter_end = text[: idx + 4].count("\n")
    for number, line in enumerate(text.split("\n"), start=1):
        if number <= frontmatter_end:
            continue
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence or not stripped or stripped.startswith("#") or stripped.startswith("|"):
            continue
        if stripped.startswith("<!--"):
            continue
        content = re.sub(r"^([-*+]|\d+[.)])\s+", "", stripped)
        if not content or len(content) < 10 or len(content) > 500:
            continue
        normative = re.search(
            r"\b(must|never|always|avoid|use|keep|follow|require[sd]?|do not|don't|no |only|prefer|ensure|should|mandatory|non-negotiable)\b",
            content,
            re.IGNORECASE,
        )
        if not normative and not stripped.startswith(("-", "*", "+")):
            continue
        # Quote the whole rule, not just its first sentence: a prohibition often
        # names the banned construct in a later clause of the same line, and a
        # half-quoted rule cannot be matched against the changed line.
        rule_text = content.strip()
        if len(rule_text) < 10:
            continue
        rules.append(
            {
                "file": path,
                "line": number,
                "text": rule_text[:500],
                "scope": scope,
                "kind": _rule_kind(path),
            }
        )
    return rules


def discover_conventions(
    repo: Path,
    base_sha: str,
    changed_files: list[str],
    config: dict[str, Any],
) -> dict[str, Any]:
    repo = repo.resolve()
    candidates: dict[tuple[str, str], list[str]] = {}
    configured = list(config["conventions"]["files"])
    codeowners = list(config["conventions"]["codeowners"])
    for changed in changed_files:
        directory = Path(changed).parent
        parts = [] if str(directory) == "." else str(directory).split("/")
        while True:
            scope = "/".join(parts)
            for pattern in configured + codeowners:
                if "*" in pattern:
                    for path in repo.glob(str(Path(scope) / pattern) if scope else pattern):
                        rel = str(path.relative_to(repo)).replace("\\", "/")
                        candidates.setdefault((rel, scope), []).append(scope)
                else:
                    rel = f"{scope}/{pattern}" if scope else pattern
                    if (repo / rel).exists() or _read_at(repo, base_sha, rel) is not None:
                        candidates.setdefault((rel, scope), []).append(scope)
            if not parts:
                break
            parts.pop()
    sources: list[dict[str, Any]] = []
    rules: list[dict[str, Any]] = []
    seen_sources: set[str] = set()
    rule_number = 0
    for (path, scope), _scopes in sorted(candidates.items()):
        if path in seen_sources:
            continue
        text = _read_at(repo, base_sha, path)
        if text is None:
            continue
        seen_sources.add(path)
        paths_scope = _frontmatter_paths(text)
        imported = _resolve_imports(repo, base_sha, path, text, set())
        sources.append(
            {
                "path": path,
                "kind": _rule_kind(path),
                "scope": scope,
                "imported_from": [],
            }
        )
        # A convention file changed by the diff cannot supply the rules used to
        # judge that same diff.
        extracted = (
            []
            if path in changed_files
            else _rules_from_text(path, text, scope, paths_scope, changed_files)
        )
        for item in extracted:
            rule_number += 1
            item["id"] = f"RULE-{rule_number:03d}"
            rules.append(item)
        for imported_path, imported_text in imported:
            if imported_path not in seen_sources:
                seen_sources.add(imported_path)
                sources.append(
                    {
                        "path": imported_path,
                        "kind": _rule_kind(imported_path),
                        "scope": scope,
                        "imported_from": [path],
                    }
                )
            imported_paths_scope = _frontmatter_paths(imported_text)
            imported_rules = (
                []
                if imported_path in changed_files
                else _rules_from_text(
                    imported_path, imported_text, scope, imported_paths_scope, changed_files
                )
            )
            for item in imported_rules:
                rule_number += 1
                item["id"] = f"RULE-{rule_number:03d}"
                rules.append(item)

    result = {"schema_version": "1.0", "sources": sources, "rules": rules}
    errors = validate_named(result, "conventions-1.0.json")
    if errors:
        raise ReviewError("schema_invalid", f"conventions.json: {'; '.join(errors)}")
    return result


def _issues_from_text(text: str) -> list[int]:
    return sorted({int(match.group(1)) for match in ISSUE_RE.finditer(text or "")})


def _commit_log(repo: Path, base: str, head: str) -> list[dict[str, Any]]:
    proc = git(["log", "--format=%H%x00%s%x00%b%x00", f"{base}..{head}"], repo, timeout=120)
    commits = []
    if proc.returncode != 0:
        return commits
    tokens = proc.stdout.split("\x00")
    for index in range(0, len(tokens) - 2, 3):
        sha = tokens[index].strip()
        if not sha:
            continue
        commits.append(
            {
                "sha": sha,
                "subject": tokens[index + 1],
                "body": tokens[index + 2],
                "issues": _issues_from_text(tokens[index + 1] + " " + tokens[index + 2]),
            }
        )
    return commits


def _history(repo: Path, base_sha: str, files: list[dict[str, Any]]) -> dict[str, Any]:
    shallow = git(["rev-parse", "--is-shallow-repository"], repo, timeout=30)
    if shallow.returncode == 0 and shallow.stdout.strip() == "true":
        return {
            "available": False,
            "reason": "shallow repository: blame and history mining are unreliable",
            "files": {},
            "fix_commits": {},
        }
    out: dict[str, Any] = {"available": True, "reason": "", "files": {}, "fix_commits": {}}
    for record in files:
        path = record.get("path", "")
        if not path:
            continue
        log = git(
            ["log", "-1", "--format=%an%x00%aI%x00%s", base_sha, "--", path],
            repo,
            timeout=60,
        )
        last_parts = log.stdout.strip().split("\x00") if log.returncode == 0 else []
        fix = git(
            [
                "log",
                "--since=365.days",
                "--format=%H%x00%aI%x00%s",
                "--grep=^fix",
                base_sha,
                "--",
                path,
            ],
            repo,
            timeout=60,
        )
        fixes = []
        if fix.returncode == 0:
            for line in fix.stdout.strip().split("\n"):
                if not line.strip():
                    continue
                fix_parts = line.split("\x00")
                fixes.append(
                    {
                        "sha": fix_parts[0] if fix_parts else "",
                        "date": fix_parts[1] if len(fix_parts) > 1 else "",
                        "subject": fix_parts[2] if len(fix_parts) > 2 else "",
                    }
                )
        out["files"][path] = {
            "last_author": last_parts[0] if len(last_parts) > 0 else "",
            "last_change": last_parts[1] if len(last_parts) > 1 else "",
            "last_subject": last_parts[2] if len(last_parts) > 2 else "",
            "fix_commits": fixes,
            "blame_available": log.returncode == 0 and bool(log.stdout.strip()),
        }
        out["fix_commits"][path] = fixes
    return out


def _pr_meta(repo: Path, number: int) -> dict[str, Any]:
    fields = "number,title,body,state,isDraft,baseRefName,headRefOid,author,files,commits,comments,reviews,labels,url"
    try:
        proc = run(["gh", "pr", "view", str(number), "--json", fields], cwd=repo, timeout=180)
    except FileNotFoundError:
        raise ReviewError(
            "pr_metadata_unavailable",
            "gh is not installed or not on PATH; install gh or fallback: "
            "git diff --find-renames --unified=0 origin/main...HEAD",
        ) from None
    if proc.returncode != 0:
        raise ReviewError(
            "pr_metadata_unavailable",
            f"gh pr view {number} failed: {proc.stderr.strip()}; "
            "fallback: git diff --find-renames --unified=0 origin/main...HEAD",
        )
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise ReviewError("pr_metadata_unavailable", f"gh pr view returned invalid JSON: {exc}") from exc


def _resolve_target(
    repo: Path, target: dict[str, Any], allow_dirty: bool
) -> dict[str, Any]:
    kind = target.get("kind", "branch")
    if kind == "staged":
        head = _sha(repo, "HEAD") or "0" * 40
        return {
            "kind": "staged",
            "base_sha": head,
            "head_sha": head,
            "base_ref": "HEAD",
            "head_ref": "INDEX",
            "staged": True,
            "meta": {},
        }
    if kind == "pr":
        number = target.get("pr")
        if not number:
            raise ReviewError("pr_metadata_unavailable", "target.pr is required for kind=pr")
        meta = _pr_meta(repo, int(number))
        head_ref = meta.get("headRefOid") or "HEAD"
        base_ref = meta.get("baseRefName") or "origin/main"
        if not _sha(repo, head_ref):
            # The PR head may not be fetched locally; fetch read-only.
            git(["fetch", "--no-tags", "origin", head_ref], repo, timeout=180)
        head_sha = _sha(repo, head_ref)
        if not head_sha:
            raise ReviewError(
                "pr_metadata_unavailable",
                f"cannot resolve PR head {head_ref}; run: git fetch origin {head_ref}",
            )
        base_sha = _merge_base(repo, base_ref, head_sha)
        if not base_sha:
            base_sha = _sha(repo, base_ref) or _empty_tree(repo)
        return {
            "kind": "pr",
            "base_sha": base_sha,
            "head_sha": head_sha,
            "base_ref": base_ref,
            "head_ref": head_ref,
            "staged": False,
            "meta": meta,
        }
    if kind == "commit_range":
        commit_range = target.get("commit_range") or ""
        if ".." not in commit_range:
            raise ReviewError("config_invalid", "target.commit_range must look like a..b")
        left, right = commit_range.split("..", 1)
        base_sha = _sha(repo, left)
        head_sha = _sha(repo, right or "HEAD")
        if not base_sha or not head_sha:
            raise ReviewError("config_invalid", f"cannot resolve commit range {commit_range}")
        if not allow_dirty and git(["status", "--porcelain"], repo).stdout.strip():
            raise ReviewError(
                "config_invalid",
                "working tree is dirty; commit/stash first or pass --allow-dirty",
            )
        return {
            "kind": "commit_range",
            "base_sha": base_sha,
            "head_sha": head_sha,
            "base_ref": left,
            "head_ref": right or "HEAD",
            "staged": False,
            "meta": {},
        }
    if kind == "mr":
        number = target.get("mr")
        if not number:
            raise ReviewError("mr_metadata_unavailable", "target.mr is required for kind=mr")
        url = remote_url(repo)
        parsed = gitlab_project_from_remote(url) if url else None
        if not parsed:
            raise ReviewError(
                "mr_metadata_unavailable",
                "origin is not a GitLab remote; use --pr for GitHub or --base/--head for a branch",
            )
        project, host = parsed
        meta = _mr_meta(repo, int(number), project, host)
        head_sha = meta.get("headRefOid") or ""
        if not head_sha or not _sha(repo, head_sha):
            # The MR head may not be fetched locally; fetch read-only.
            git(["fetch", "--no-tags", "origin", head_sha], repo, timeout=180)
        head_sha = _sha(repo, head_sha)
        if not head_sha:
            raise ReviewError(
                "mr_metadata_unavailable",
                f"cannot resolve MR head {meta.get('source_branch')}; run: git fetch origin",
            )
        diff_refs = meta.get("diff_refs") or {}
        base_sha = diff_refs.get("base_sha") or ""
        if not base_sha or not _sha(repo, base_sha):
            base_sha = _sha(repo, meta.get("baseRefName") or "origin/main") or _empty_tree(repo)
        return {
            "kind": "mr",
            "base_sha": base_sha,
            "head_sha": head_sha,
            "base_ref": meta.get("baseRefName") or "origin/main",
            "head_ref": meta.get("source_branch") or head_sha,
            "staged": False,
            "meta": meta,
        }
    base_ref = target.get("base", "origin/main")
    head_ref = target.get("head", "HEAD")
    if not _sha(repo, base_ref):
        # Fall back to the repository's root commit for a fresh repository.
        proc = git(["rev-list", "--max-parents=0", "HEAD"], repo)
        base_ref = proc.stdout.split("\n")[0].strip() or head_ref
    head_sha = _sha(repo, head_ref)
    if not head_sha:
        raise ReviewError("config_invalid", f"cannot resolve head ref {head_ref}")
    if not allow_dirty and git(["status", "--porcelain"], repo).stdout.strip():
        raise ReviewError(
            "config_invalid",
            "working tree is dirty for a branch target; commit/stash first or pass --allow-dirty",
        )
    base_sha = _merge_base(repo, base_ref, head_sha) or _sha(repo, base_ref) or _empty_tree(repo)
    return {
        "kind": "branch",
        "base_sha": base_sha,
        "head_sha": head_sha,
        "base_ref": base_ref,
        "head_ref": head_ref,
        "staged": False,
        "meta": {},
    }


def _is_comment_only(files: list[dict[str, Any]]) -> bool:
    for record in files:
        for hunk in record.get("hunks", []):
            for line in hunk.get("lines", []):
                if line.get("type") == "context":
                    continue
                text = line.get("text", "").strip()
                if text and not COMMENT_RE.match(text):
                    return False
    return bool(files)


def eligibility(
    repo: Path,
    resolved: dict[str, Any],
    files: list[dict[str, Any]],
    meta: dict[str, Any],
    config: dict[str, Any],
    diff_text: str,
    diff_hash_value: str,
) -> dict[str, Any]:
    reasons: list[str] = []
    if not diff_text.strip():
        return {"verdict": "skipped_no_diff", "reasons": ["no diff for the chosen target"]}
    if meta.get("state") in {"CLOSED", "MERGED"}:
        return {"verdict": "skipped_closed", "reasons": [f"PR state is {meta['state']}"]}
    if meta.get("isDraft") is True:
        return {"verdict": "skipped_draft", "reasons": ["PR is a draft"]}
    classes = {record.get("classification") for record in files}
    skip_generated = config["scope"].get("skip_generated", True)
    skip_vendored = config["scope"].get("skip_vendored", True)
    skip_lockfiles = config["scope"].get("skip_lockfiles", True)
    if skip_lockfiles and files and classes == {"lockfile"}:
        return {"verdict": "skipped_trivial", "reasons": ["lockfile-only diff"]}
    skipped_classes = set()
    if skip_generated:
        skipped_classes.add("generated")
    if skip_vendored:
        skipped_classes.add("vendored")
    if skip_lockfiles:
        skipped_classes.add("lockfile")
    if files and classes <= skipped_classes and classes & {"generated", "vendored"}:
        return {"verdict": "skipped_generated", "reasons": ["generated or vendored-only diff"]}
    if files and all(record.get("classification") == "binary" for record in files):
        return {"verdict": "skipped_trivial", "reasons": ["binary-only diff"]}
    if files and all(record.get("classification") == "submodule" for record in files):
        return {"verdict": "eligible", "reasons": ["submodule pointer bump; review the referenced commit range"]}
    if _is_comment_only(files):
        return {"verdict": "skipped_trivial", "reasons": ["whitespace/comment-only diff"]}
    state = load_state(repo, config)
    if config["state"].get("reuse_existing", True):
        for run_info in state.get("runs", {}).values():
            if (
                run_info.get("head_sha") == resolved["head_sha"]
                and run_info.get("diff_hash") == diff_hash_value
                and run_info.get("status") == "completed"
            ):
                return {
                    "verdict": "skipped_already_reviewed",
                    "reasons": [f"already reviewed at {resolved['head_sha'][:7]}"],
                }
    changed_lines = sum(record.get("added_lines", 0) + record.get("removed_lines", 0) for record in files)
    if len(files) > config["scope"]["max_files"]:
        reasons.append(f"files {len(files)} over max_files {config['scope']['max_files']}")
    if changed_lines > config["scope"]["max_changed_lines"]:
        reasons.append(
            f"changed lines {changed_lines} over max_changed_lines {config['scope']['max_changed_lines']}"
        )
    return {"verdict": "eligible", "reasons": reasons}


def gather(
    repo: str | Path,
    config: dict[str, Any],
    target: dict[str, Any] | None = None,
    allow_dirty: bool = False,
    output_root: str | Path | None = None,
) -> dict[str, Any]:
    repo = Path(repo).resolve()
    target = target or config["target"]
    resolved = _resolve_target(repo, target, allow_dirty)
    base_sha = resolved["base_sha"]
    head_sha = resolved["head_sha"]
    staged = resolved["staged"]
    diff_text = _run_diff(repo, target, base_sha, head_sha, staged)
    if len(diff_text.encode("utf-8")) > config["scope"]["max_diff_bytes"]:
        raise ReviewError(
            "diff_too_large",
            f"diff is {len(diff_text.encode('utf-8'))} bytes, over max_diff_bytes {config['scope']['max_diff_bytes']}",
        )
    try:
        files = parse_unified_diff(diff_text)
    except Exception as exc:  # noqa: BLE001 - parse failures are fatal
        raise ReviewError("diff_parse_failed", str(exc)) from exc
    if not files and diff_text.strip():
        raise ReviewError("diff_parse_failed", "diff contained no parseable file records")
    if len(files) > config["scope"]["max_files"]:
        raise ReviewError(
            "diff_too_large",
            f"diff touches {len(files)} files, over max_files {config['scope']['max_files']}",
        )
    changed_total = sum(record.get("added_lines", 0) + record.get("removed_lines", 0) for record in files)
    if changed_total > config["scope"]["max_changed_lines"]:
        raise ReviewError(
            "diff_too_large",
            f"diff changes {changed_total} lines, over max_changed_lines {config['scope']['max_changed_lines']}",
        )
    annotate_symbols(repo, files, base_sha, head_sha)
    diff_hash_value = diff_hash(files)

    statuses = _name_status(repo, target, base_sha, head_sha, staged)
    numstat = _numstat(repo, target, base_sha, head_sha, staged)
    submodules = _submodule_paths(repo, target, base_sha, head_sha, staged)
    for record in files:
        path = record.get("path", "")
        status = statuses.get(path, "A" if record.get("is_new") else "D" if record.get("is_deleted") else "M")
        record["status"] = status
        record["classification"] = classify_path(path, status)
        if record.get("similarity") is not None and record["similarity"] < 50:
            record["change_type"] = "modified"
        if path in numstat:
            record["numstat"] = {"added": numstat[path][0], "removed": numstat[path][1]}
        if path in submodules:
            record["submodule"] = True
            record["classification"] = "submodule"
        if any(path.lower().endswith(suffix) for suffix in BINARY_SUFFIXES):
            record["binary"] = True
            record["classification"] = "binary"

    meta = resolved.get("meta") or {}
    commits = _commit_log(repo, base_sha, head_sha)
    if not commits and meta.get("commits"):
        for item in meta["commits"]:
            message = (item.get("messageHeadline") or "") + "\n" + (item.get("messageBody") or "")
            commits.append(
                {
                    "sha": item.get("oid", ""),
                    "subject": item.get("messageHeadline", ""),
                    "body": item.get("messageBody", ""),
                    "issues": _issues_from_text(message),
                }
            )
    issues = sorted(
        {number for commit in commits for number in commit.get("issues", [])}
        | {int(number) for number in (target.get("linked_issues", []) or [])}
        | set(_issues_from_text(meta.get("body", "")))
    )
    changed_paths = [record["path"] for record in files if record.get("path")]
    conventions = discover_conventions(repo, base_sha, changed_paths, config)
    history = _history(repo, base_sha, files)
    suppressions = _inline_suppressions(files, config)
    comments = []
    for comment in meta.get("comments", []) or []:
        comments.append(
            {
                "id": comment.get("id"),
                "path": comment.get("path"),
                "line": comment.get("line"),
                "author": (comment.get("author") or {}).get("login", ""),
                "body": (comment.get("body") or "")[:500],
            }
        )
    for review in meta.get("reviews", []) or []:
        comments.append(
            {
                "id": review.get("id"),
                "path": "",
                "line": 0,
                "author": (review.get("author") or {}).get("login", ""),
                "body": (review.get("body") or "")[:500],
            }
        )
    toolchain = detect_toolchain(repo, changed_paths, config)

    when = now_utc()
    run_id = run_id_for(head_sha, when.replace(":", "-"))
    output_root = Path(output_root) if output_root else repo / config["output"]["dir"]
    run_dir = output_root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    injection_attempts = 0
    for text in (
        [meta.get("title", ""), meta.get("body", ""), diff_text]
        + [commit.get("subject", "") + " " + commit.get("body", "") for commit in commits]
        + [comment.get("body", "") for comment in comments]
    ):
        if detect_injection(text or ""):
            injection_attempts += 1
    if injection_attempts:
        append_jsonl(
            run_dir / "security.log",
            {
                "at": when,
                "injection_attempts": injection_attempts,
                "note": "untrusted text contained instruction-like content; treated as data",
            },
        )

    # Head integrity: a push during gather makes the run unreproducible.
    later_head = _sha(repo, resolved["head_ref"]) if not staged else head_sha
    if later_head and later_head != head_sha:
        raise ReviewError("head_moved", f"head moved from {head_sha} to {later_head} during gather")

    eligibility_value = eligibility(
        repo, resolved, files, meta, config, diff_text, diff_hash_value
    )

    manifest = {
        "run_id": run_id,
        "head_sha": head_sha,
        "base_sha": base_sha,
        "diff_hash": diff_hash_value,
        "skill_version": "0.1.0",
        "check_pack_version": "1.0.0",
        "started_at": when,
        "config_snapshot": config,
        "target": {
            "kind": resolved["kind"],
            "base_ref": resolved["base_ref"],
            "head_ref": resolved["head_ref"],
            "pr": target.get("pr"),
            "mr": target.get("mr"),
            "staged": staged,
        },
        "dirty_tree": bool(git(["status", "--porcelain"], repo).stdout.strip()),
        "changed_files": changed_paths,
        "convention_change": any(
            path in {source["path"] for source in conventions["sources"]} for path in changed_paths
        ),
        "injection_attempts": injection_attempts,
        "security": {"injection_attempts": injection_attempts},
        "eligibility": eligibility_value,
    }

    write_text(run_dir / "diff.patch", diff_text)
    write_json(run_dir / "hunks.json", files)
    write_json(run_dir / "meta.json", meta)
    write_json(run_dir / "commits.json", commits)
    write_json(run_dir / "issues.json", issues)
    write_json(run_dir / "files.json", files)
    write_json(run_dir / "conventions.json", conventions)
    write_json(run_dir / "history.json", history)
    write_json(run_dir / "comments.json", comments)
    write_json(run_dir / "suppressions.json", suppressions)
    write_json(run_dir / "toolchain.json", toolchain)
    write_json(run_dir / "manifest.json", manifest)

    return {
        "repo": str(repo),
        "run_dir": str(run_dir),
        "run_id": run_id,
        "resolved": resolved,
        "manifest": manifest,
        "files": files,
        "meta": meta,
        "commits": commits,
        "issues": issues,
        "conventions": conventions,
        "history": history,
        "comments": comments,
        "suppressions": suppressions,
        "toolchain": toolchain,
        "eligibility": eligibility_value,
        "diff_text": diff_text,
        "started_at": when,
    }

