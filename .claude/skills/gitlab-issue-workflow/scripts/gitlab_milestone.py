#!/usr/bin/env python3
"""List, inspect, draft, preview, create, or edit project milestones through glab."""

from __future__ import annotations

import argparse
import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode

from _gitlab import (
    authenticate,
    fail,
    load_text,
    parse_json_output,
    parse_project_url,
    positive_int,
    preview_repo,
    relay,
    require_approved_preview,
    run_glab,
    verify_project,
    write_preview,
)


SKILL_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = SKILL_ROOT / "assets" / "templates" / "milestone.md"


def inline_code(value: str) -> str:
    return "`" + value.replace("`", "\\`") + "`"


def validate_title(value: str) -> str:
    title = value.strip()
    if not title or "\n" in title or "\r" in title:
        fail("Milestone title must be one non-empty line.")
    return title


def validate_date(value: str | None, label: str) -> str | None:
    if value is None:
        return None
    candidate = value.strip()
    try:
        datetime.fromisoformat(candidate.replace("Z", "+00:00"))
    except ValueError:
        fail(f"{label} must be an ISO 8601 date or timestamp.")
    return candidate


def load_description(path_value: str) -> str:
    _, description = load_text(path_value, "Milestone description file")
    if "<!--" in description or "-->" in description:
        fail("Milestone description still contains instructional HTML comments.")
    if "{{" in description or "}}" in description:
        fail("Milestone description still contains unresolved template fields.")
    placeholders = (
        "[Describe ",
        "[Outcome",
        "[Boundary",
        "[Integrated product",
        "[Observable",
        "[Child issue",
        "[Independent outcome",
        "[None or dependency",
        "[Evidence and pass condition",
        "[Ordering",
        "[Risk",
        "[cross-issue result]",
        "[exact end-to-end method",
        "[combined evidence]",
        "[unambiguous integrated condition]",
    )
    remaining = [value for value in placeholders if value in description]
    if remaining:
        fail("Milestone description still contains placeholders: " + ", ".join(remaining))

    headings = [
        "## Outcome",
        "## Scope",
        "## Milestone definition of done",
        "## Milestone deliverables",
        "## Integrated agent verification",
        "## Proposed child issues",
    ]
    missing = [heading for heading in headings if heading.casefold() not in description.casefold()]
    if missing:
        fail("Milestone description is missing required sections: " + ", ".join(missing))
    verification_match = re.search(
        r"## Integrated agent verification\s+(.*?)(?=\n## |\Z)",
        description,
        re.IGNORECASE | re.DOTALL,
    )
    verification = verification_match.group(1) if verification_match else ""
    if not (
        re.search(r"\bverify\b", verification, re.IGNORECASE)
        and re.search(r"\b(retain|capture|record|save)\b", verification, re.IGNORECASE)
        and re.search(r"\bpass(?:es)?\s+(?:when|if)\b", verification, re.IGNORECASE)
    ):
        fail("Integrated agent verification must name the check, retained evidence, and pass condition.")
    return description


def draft(args: argparse.Namespace) -> int:
    output = Path(args.output).expanduser().resolve()
    if output.exists() and not args.force:
        fail(f"Refusing to overwrite {output}; pass --force to replace this local draft.")
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(TEMPLATE_PATH, output)
    print(output)
    return 0


def load_child_previews(values: list[str]) -> list[tuple[Path, str]]:
    previews: list[tuple[Path, str]] = []
    for value in values:
        path, content = load_text(value, "Child issue preview")
        if "Dry run only:** This issue was not submitted to GitLab" not in content:
            fail(f"Child preview is not a gitlab_issue.py dry run: {path}")
        previews.append((path, content))
    return previews


def create_preview(args: argparse.Namespace) -> str:
    repo = preview_repo(args.repo)
    title = validate_title(args.title)
    description = load_description(args.description_file)
    start_date = validate_date(args.start_date, "start-date") or "Not proposed"
    due_date = validate_date(args.due_date, "due-date") or "Not proposed"
    children = load_child_previews(args.child_issue_preview)
    child_sections = ""
    if children:
        chunks = []
        for index, (path, content) in enumerate(children, start=1):
            chunks.append(f"### Child issue preview {index}: {path.name}\n\n{content}")
        child_sections = "\n\n## Embedded child issue previews\n\n" + "\n\n---\n\n".join(chunks) + "\n"
    return (
        f"# Milestone: {title}\n\n"
        "> **Dry run only:** This milestone and its child issues were not submitted to GitLab.\n\n"
        f"> **Project:** {inline_code(repo)}  \n"
        f"> **Start date:** {inline_code(start_date)}  \n"
        f"> **Due date:** {inline_code(due_date)}\n\n"
        "---\n\n"
        f"{description}\n"
        f"{child_sections}"
    )


def dry_run(args: argparse.Namespace) -> int:
    write_preview(args.output, create_preview(args), args.force)
    return 0


def milestones_endpoint(target: Any) -> str:
    return f"projects/{quote(target.path, safe='')}/milestones"


def milestone_endpoint(target: Any, milestone_id: int) -> str:
    return f"{milestones_endpoint(target)}/{milestone_id}"


def list_page(target_url: str, args: argparse.Namespace, page: int) -> list[dict[str, Any]]:
    target = parse_project_url(target_url)
    query: dict[str, str] = {"page": str(page), "per_page": "100"}
    if args.state:
        query["state"] = args.state
    if args.search:
        query["search"] = args.search
    if getattr(args, "title", None):
        query["title"] = args.title
    command = [
        "glab",
        "api",
        f"{milestones_endpoint(target)}?{urlencode(query)}",
        "--hostname",
        target.hostname,
    ]
    completed = run_glab(command)
    data = parse_json_output(completed, "Milestone list")
    if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
        fail("Milestone list was not a JSON array of objects.")
    return data


def all_milestones(target_url: str, args: argparse.Namespace) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    page = 1
    while True:
        current = list_page(target_url, args, page)
        items.extend(current)
        if len(current) < 100:
            return items
        page += 1


def list_milestones(args: argparse.Namespace) -> int:
    target = parse_project_url(args.repo)
    authenticate(target)
    verify_project(target)
    print(json.dumps(all_milestones(target.url, args), indent=2, ensure_ascii=False))
    return 0


def get_milestone(args: argparse.Namespace) -> int:
    target = parse_project_url(args.repo)
    milestone_id = positive_int(args.id, "Milestone ID")
    authenticate(target)
    verify_project(target)
    completed = run_glab(
        [
            "glab",
            "api",
            milestone_endpoint(target, milestone_id),
            "--hostname",
            target.hostname,
        ]
    )
    relay(completed)
    return 0


def create(args: argparse.Namespace) -> int:
    target = parse_project_url(args.repo)
    title = validate_title(args.title)
    description = load_description(args.description_file)
    start_date = validate_date(args.start_date, "start-date")
    due_date = validate_date(args.due_date, "due-date")
    expected = create_preview(args)
    require_approved_preview(args.approved_preview, expected)
    if not args.yes:
        fail("Refusing milestone creation without --yes after separate exact-preview approval.")

    authenticate(target)
    verify_project(target)
    lookup_args = argparse.Namespace(state=None, search=None, title=title)
    existing = [item for item in all_milestones(target.url, lookup_args) if item.get("title") == title]
    if existing:
        fail(f"A milestone titled {title!r} already exists; reuse or explicitly edit it instead.")

    command = ["glab", "api", milestones_endpoint(target), "--hostname", target.hostname, "--method", "POST", "-f", f"title={title}", "-f", f"description={description}"]
    if start_date:
        command.extend(["-f", f"start_date={start_date}"])
    if due_date:
        command.extend(["-f", f"due_date={due_date}"])
    completed = run_glab(command)
    relay(completed)

    created = [item for item in all_milestones(target.url, lookup_args) if item.get("title") == title]
    if len(created) != 1:
        fail(f"Milestone command succeeded, but exact-title readback found {len(created)} matches.")
    print(
        json.dumps(
            {
                "id": created[0].get("id"),
                "title": created[0].get("title"),
                "state": created[0].get("state"),
                "verified": True,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


def edit_changes(args: argparse.Namespace) -> dict[str, str]:
    changes: dict[str, str] = {}
    if args.title is not None:
        changes["title"] = validate_title(args.title)
    if args.description_file is not None:
        changes["description"] = load_description(args.description_file)
    if args.start_date is not None:
        changes["start_date"] = validate_date(args.start_date, "start-date") or ""
    if args.due_date is not None:
        changes["due_date"] = validate_date(args.due_date, "due-date") or ""
    if not changes:
        fail("Milestone edit requires at least one changed field.")
    return changes


def edit_preview(args: argparse.Namespace) -> str:
    target = parse_project_url(args.repo)
    milestone_id = positive_int(args.id, "Milestone ID")
    changes = edit_changes(args)
    rows = "\n".join(
        f"- **{key.replace('_', ' ').title()}:** {value}" for key, value in changes.items()
    )
    return (
        "# GitLab milestone edit preview\n\n"
        "> **Dry run only:** This milestone was not changed.\n\n"
        f"> **Project:** {inline_code(target.url)}  \n"
        f"> **Milestone ID:** {inline_code(str(milestone_id))}\n\n"
        "## Proposed changes\n\n"
        f"{rows}\n"
    )


def write_edit_preview(args: argparse.Namespace) -> int:
    write_preview(args.output, edit_preview(args), args.force)
    return 0


def edit(args: argparse.Namespace) -> int:
    target = parse_project_url(args.repo)
    milestone_id = positive_int(args.id, "Milestone ID")
    changes = edit_changes(args)
    expected = edit_preview(args)
    require_approved_preview(args.approved_preview, expected)
    if not args.yes:
        fail("Refusing milestone edit without --yes after separate exact-preview approval.")

    authenticate(target)
    verify_project(target)
    run_glab(["glab", "api", milestone_endpoint(target, milestone_id), "--hostname", target.hostname])
    command = ["glab", "api", milestone_endpoint(target, milestone_id), "--hostname", target.hostname, "--method", "PUT"]
    for key, value in changes.items():
        command.extend(["-f", f"{key}={value}"])
    completed = run_glab(command)
    relay(completed)
    readback = run_glab(
        [
            "glab",
            "api",
            milestone_endpoint(target, milestone_id),
            "--hostname",
            target.hostname,
        ]
    )
    data = parse_json_output(readback, "Milestone edit readback")
    if isinstance(data, dict):
        if "title" in changes and data.get("title") != changes["title"]:
            fail("Milestone title readback did not match the approved edit.")
        if "description" in changes and data.get("description") != changes["description"]:
            fail("Milestone description readback did not match the approved edit.")
    print(
        json.dumps(
            {
                "id": data.get("id") if isinstance(data, dict) else milestone_id,
                "title": data.get("title") if isinstance(data, dict) else None,
                "state": data.get("state") if isinstance(data, dict) else None,
                "verified": True,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


def add_create_fields(parser: argparse.ArgumentParser, *, repo_required: bool) -> None:
    parser.add_argument(
        "--repo",
        required=repo_required,
        default="not selected",
        help="Full HTTPS project URL, or 'not selected' for a portable dry run.",
    )
    parser.add_argument("--title", required=True, help="Milestone title.")
    parser.add_argument("--description-file", required=True, help="Completed milestone Markdown.")
    parser.add_argument("--start-date", help="ISO 8601 start date or timestamp.")
    parser.add_argument("--due-date", help="ISO 8601 due date or timestamp.")
    parser.add_argument(
        "--child-issue-preview",
        action="append",
        default=[],
        help="Standalone child issue dry run to embed; repeat as needed.",
    )


def add_edit_fields(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--repo", required=True, help="Full HTTPS project URL.")
    parser.add_argument("--id", required=True, help="Positive milestone ID.")
    parser.add_argument("--title", help="New title.")
    parser.add_argument("--description-file", help="New completed milestone Markdown.")
    parser.add_argument("--start-date", help="New ISO 8601 start date or timestamp.")
    parser.add_argument("--due-date", help="New ISO 8601 due date or timestamp.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    draft_parser = subparsers.add_parser("draft", help="Copy the bundled milestone template.")
    draft_parser.add_argument("--output", required=True)
    draft_parser.add_argument("--force", action="store_true")
    draft_parser.set_defaults(handler=draft)

    dry_parser = subparsers.add_parser("dry-run", help="Write a GitLab-free milestone plan.")
    add_create_fields(dry_parser, repo_required=False)
    dry_parser.add_argument("--output", required=True)
    dry_parser.add_argument("--force", action="store_true")
    dry_parser.set_defaults(handler=dry_run)

    list_parser = subparsers.add_parser("list", help="List project milestones through glab.")
    list_parser.add_argument("--repo", required=True, help="Full HTTPS project URL.")
    list_parser.add_argument("--state", choices=["active", "closed"])
    list_parser.add_argument("--search")
    list_parser.add_argument("--title")
    list_parser.set_defaults(handler=list_milestones)

    get_parser = subparsers.add_parser("get", help="Read one project milestone through glab.")
    get_parser.add_argument("--repo", required=True, help="Full HTTPS project URL.")
    get_parser.add_argument("--id", required=True, help="Positive milestone ID.")
    get_parser.set_defaults(handler=get_milestone)

    create_parser = subparsers.add_parser("create", help="Create one approved project milestone.")
    add_create_fields(create_parser, repo_required=True)
    create_parser.add_argument("--approved-preview", required=True)
    create_parser.add_argument("--yes", action="store_true")
    create_parser.set_defaults(handler=create)

    edit_preview_parser = subparsers.add_parser("edit-preview", help="Preview an exact milestone edit.")
    add_edit_fields(edit_preview_parser)
    edit_preview_parser.add_argument("--output", required=True)
    edit_preview_parser.add_argument("--force", action="store_true")
    edit_preview_parser.set_defaults(handler=write_edit_preview)

    edit_parser = subparsers.add_parser("edit", help="Apply one approved milestone edit.")
    add_edit_fields(edit_parser)
    edit_parser.add_argument("--approved-preview", required=True)
    edit_parser.add_argument("--yes", action="store_true")
    edit_parser.set_defaults(handler=edit)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
