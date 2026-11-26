#!/usr/bin/env python3
"""Draft, validate, preview, create, or milestone-assign a GitLab issue through glab."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

from _gitlab import (
    authenticate,
    fail,
    load_text,
    parse_json_output,
    parse_project_url,
    positive_int,
    preview_repo,
    read_issue,
    relay,
    require_approved_preview,
    run_glab,
    verify_project,
    write_preview,
)


SKILL_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = SKILL_ROOT / "assets" / "templates" / "issue.md"
HEADER_PATTERN = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.MULTILINE)
CHECKBOX_PATTERN = re.compile(r"^\s*[-*]\s+\[[ xX]\]\s+(.+)$", re.MULTILINE)


def draft(args: argparse.Namespace) -> int:
    output = Path(args.output).expanduser().resolve()
    if output.exists() and not args.force:
        fail(f"Refusing to overwrite {output}; pass --force to replace this local draft.")
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(TEMPLATE_PATH, output)
    print(output)
    return 0


def normalize_heading(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


def sections(body: str) -> dict[str, str]:
    matches = list(HEADER_PATTERN.finditer(body))
    result: dict[str, str] = {}
    for index, match in enumerate(matches):
        start = match.end()
        level = len(match.group(1))
        end = len(body)
        for later in matches[index + 1 :]:
            if len(later.group(1)) <= level:
                end = later.start()
                break
        result[normalize_heading(match.group(2))] = body[start:end].strip()
    return result


def find_section(all_sections: dict[str, str], aliases: tuple[str, ...]) -> str | None:
    for heading, content in all_sections.items():
        if any(alias in heading for alias in aliases):
            return content
    return None


def require_checklist(section: str, label: str) -> list[str]:
    items = [item.strip() for item in CHECKBOX_PATTERN.findall(section)]
    if not items:
        fail(f"{label} must contain at least one completed checklist criterion.")
    return items


def validate_body(body: str) -> None:
    if "<!--" in body or "-->" in body:
        fail("Issue body still contains instructional HTML comments; complete and remove them first.")
    if "{{" in body or "}}" in body:
        fail("Issue body still contains unresolved template fields.")

    placeholder_starts = (
        "[Describe ",
        "[What ",
        "[Who ",
        "[Relevant ",
        "[Observable ",
        "[Dependency",
        "[Outcome",
        "[Name who benefits",
        "[Concrete code",
        "[Unit",
        "[user, team, or system]",
        "[capability or change]",
        "[value or outcome]",
    )
    remaining = [value for value in placeholder_starts if value in body]
    if remaining:
        fail("Issue body still contains placeholders: " + ", ".join(remaining))

    all_sections = sections(body)
    required = {
        "Outcome": ("outcome", "summary", "user story"),
        "User / stakeholder / affected system": ("user stakeholder affected system", "stakeholder", "affected system"),
        "Scope": ("scope",),
        "Deliverables": ("deliverables",),
        "Acceptance criteria / definition of done": ("acceptance criteria", "definition of done"),
        "Agent verification": ("agent verification",),
        "Tests": ("tests", "test plan", "quality checks"),
    }
    found: dict[str, str] = {}
    for label, aliases in required.items():
        content = find_section(all_sections, aliases)
        if not content:
            fail(f"Issue body is missing a non-empty {label!r} section.")
        found[label] = content

    if not re.search(r"^\s*[-*]\s+\S", found["Scope"], re.MULTILINE):
        fail("Scope must contain at least one concrete bullet.")
    if not re.search(r"^\s*[-*]\s+\S", found["Deliverables"], re.MULTILINE):
        fail("Deliverables must contain at least one concrete bullet.")
    require_checklist(found["Acceptance criteria / definition of done"], "Acceptance criteria")
    verification_items = require_checklist(found["Agent verification"], "Agent verification")
    require_checklist(found["Tests"], "Tests")

    good_verification = any(
        re.search(r"\bverify\b", item, re.IGNORECASE)
        and re.search(r"\b(retain|capture|record|save)\b", item, re.IGNORECASE)
        and re.search(r"\bpass(?:es)?\s+(?:when|if)\b", item, re.IGNORECASE)
        for item in verification_items
    )
    if not good_verification:
        fail(
            "At least one agent-verification criterion must name what to verify, "
            "evidence to retain, and an explicit 'Pass when' condition."
        )


def load_body(path_value: str) -> tuple[Path, str]:
    path, body = load_text(path_value, "Issue body file")
    validate_body(body)
    return path, body


def validate_title(value: str) -> str:
    title = value.strip()
    if not title:
        fail("Issue title is empty.")
    if "\n" in title or "\r" in title:
        fail("Issue title must be one line.")
    return title


def validate_metadata(value: str, label: str) -> str:
    normalized = value.strip()
    if not normalized or "\n" in normalized or "\r" in normalized:
        fail(f"{label} must be one non-empty line.")
    return normalized


def inline_code(value: str) -> str:
    return "`" + value.replace("`", "\\`") + "`"


def render_issue_preview(args: argparse.Namespace) -> str:
    _, body = load_body(args.body_file)
    title = validate_title(args.title)
    repo = preview_repo(args.repo)
    if repo == "not selected" and args.label:
        fail("Omit labels when the project is not selected; existing labels cannot be verified offline.")
    normalized_labels = [validate_metadata(item, "Label") for item in args.label]
    normalized_assignees = [validate_metadata(item, "Assignee") for item in args.assignee]
    normalized_milestone = validate_metadata(args.milestone, "Milestone") if args.milestone else None
    labels = ", ".join(inline_code(item) for item in normalized_labels) or "None selected"
    assignees = ", ".join(inline_code(item) for item in normalized_assignees) or "None selected"
    milestone = inline_code(normalized_milestone) if normalized_milestone else "None proposed"
    confidentiality = "Confidential" if args.confidential else "Not confidential"
    return (
        f"# {title}\n\n"
        "> **Dry run only:** This issue was not submitted to GitLab.\n\n"
        f"> **Project:** {inline_code(repo)}  \n"
        f"> **Labels:** {labels}  \n"
        f"> **Assignees:** {assignees}  \n"
        f"> **Milestone:** {milestone}  \n"
        f"> **Confidentiality:** {confidentiality}\n\n"
        "---\n\n"
        f"{body}\n"
    )


def dry_run(args: argparse.Namespace) -> int:
    preview = render_issue_preview(args)
    write_preview(args.output, preview, args.force)
    return 0


def issue_iid_from_output(output: str) -> int | None:
    match = re.search(r"https://[^\s]+/-/(?:issues|work_items)/(\d+)", output)
    return int(match.group(1)) if match else None


def create(args: argparse.Namespace) -> int:
    target = parse_project_url(args.repo)
    _, body = load_body(args.body_file)
    title = validate_title(args.title)
    labels = [validate_metadata(item, "Label") for item in args.label]
    assignees = [validate_metadata(item, "Assignee") for item in args.assignee]
    milestone = validate_metadata(args.milestone, "Milestone") if args.milestone else None
    expected = render_issue_preview(args)
    require_approved_preview(args.approved_preview, expected)
    if not args.yes:
        fail("Refusing live issue creation without --yes after exact-preview approval.")

    authenticate(target)
    verify_project(target)
    command = [
        "glab",
        "issue",
        "create",
        "--repo",
        target.url,
        "--title",
        title,
        "--description",
        body,
    ]
    for label in labels:
        command.extend(["--label", label])
    for assignee in assignees:
        command.extend(["--assignee", assignee])
    if milestone:
        command.extend(["--milestone", milestone])
    if args.confidential:
        command.append("--confidential")
    command.append("--yes")

    completed = run_glab(command)
    relay(completed)
    issue_iid = issue_iid_from_output(completed.stdout + "\n" + completed.stderr)
    if issue_iid is None:
        print(
            "Issue creation succeeded, but the wrapper could not identify its IID for readback.",
            file=sys.stderr,
        )
        return 0
    data = read_issue(target, issue_iid)
    summary = {
        "iid": data.get("iid"),
        "state": data.get("state"),
        "web_url": data.get("web_url"),
        "verified": True,
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


def assignment_preview(args: argparse.Namespace) -> str:
    repo = parse_project_url(args.repo).url
    iid = positive_int(args.issue, "Issue IID")
    milestone = validate_metadata(args.milestone, "Milestone")
    return (
        "# GitLab milestone assignment preview\n\n"
        "> **Dry run only:** This issue was not changed.\n\n"
        f"> **Project:** {inline_code(repo)}  \n"
        f"> **Issue:** {inline_code(str(iid))}  \n"
        f"> **Assign milestone:** {inline_code(milestone)}\n"
    )


def preview_milestone_assignment(args: argparse.Namespace) -> int:
    write_preview(args.output, assignment_preview(args), args.force)
    return 0


def exact_active_milestone(target_url: str, title: str) -> dict[str, object]:
    completed = run_glab(
        [
            "glab",
            "milestone",
            "list",
            "--repo",
            target_url,
            "--state",
            "active",
            "--title",
            title,
            "--per-page",
            "100",
            "--output",
            "json",
        ]
    )
    data = parse_json_output(completed, "Milestone lookup")
    if not isinstance(data, list):
        fail("Milestone lookup did not return a JSON list.")
    exact = [item for item in data if isinstance(item, dict) and item.get("title") == title]
    if len(exact) != 1:
        fail(f"Expected exactly one active milestone titled {title!r}; found {len(exact)}.")
    return exact[0]


def assign_milestone(args: argparse.Namespace) -> int:
    target = parse_project_url(args.repo)
    iid = positive_int(args.issue, "Issue IID")
    milestone = validate_metadata(args.milestone, "Milestone")
    expected = assignment_preview(args)
    require_approved_preview(args.approved_preview, expected)
    if not args.yes:
        fail("Refusing milestone assignment without --yes after exact-preview approval.")

    authenticate(target)
    verify_project(target)
    issue = read_issue(target, iid)
    if issue.get("state") not in {None, "open", "opened"}:
        fail(f"Issue {iid} is not open; refusing milestone assignment.")
    exact_active_milestone(target.url, milestone)
    completed = run_glab(
        [
            "glab",
            "issue",
            "update",
            str(iid),
            "--repo",
            target.url,
            "--milestone",
            milestone,
        ]
    )
    relay(completed)
    readback = read_issue(target, iid)
    actual = readback.get("milestone")
    actual_title = actual.get("title") if isinstance(actual, dict) else None
    if actual_title != milestone:
        fail(f"Milestone assignment readback mismatch: expected {milestone!r}, got {actual_title!r}.")
    print(
        json.dumps(
            {
                "project": target.path,
                "issue": iid,
                "milestone": actual_title,
                "verified": True,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


def add_issue_metadata(parser: argparse.ArgumentParser, *, repo_required: bool) -> None:
    parser.add_argument(
        "--repo",
        required=repo_required,
        default="not selected",
        help="Full HTTPS project URL, or 'not selected' for a portable dry run.",
    )
    parser.add_argument("--title", required=True, help="Outcome-focused issue title.")
    parser.add_argument("--body-file", required=True, help="Completed Markdown issue body.")
    parser.add_argument("--label", action="append", default=[], help="Exact existing label; repeat as needed.")
    parser.add_argument("--assignee", action="append", default=[], help="Exact username; repeat as needed.")
    parser.add_argument("--milestone", help="Exact existing or proposed milestone title.")
    parser.add_argument("--confidential", action="store_true", help="Mark the preview or issue confidential.")


def add_assignment_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--repo", required=True, help="Full HTTPS project URL.")
    parser.add_argument("--issue", required=True, help="Positive issue IID.")
    parser.add_argument("--milestone", required=True, help="Exact active milestone title.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    draft_parser = subparsers.add_parser("draft", help="Copy the bundled Markdown issue template.")
    draft_parser.add_argument("--output", required=True, help="Destination Markdown file.")
    draft_parser.add_argument("--force", action="store_true", help="Overwrite a local draft.")
    draft_parser.set_defaults(handler=draft)

    dry_parser = subparsers.add_parser("dry-run", help="Write a self-contained Markdown issue preview.")
    add_issue_metadata(dry_parser, repo_required=False)
    dry_parser.add_argument("--output", required=True, help="Markdown preview output path.")
    dry_parser.add_argument("--force", action="store_true", help="Overwrite a local preview.")
    dry_parser.set_defaults(handler=dry_run)

    create_parser = subparsers.add_parser("create", help="Create an issue through glab after validation.")
    add_issue_metadata(create_parser, repo_required=True)
    create_parser.add_argument("--approved-preview", required=True, help="Exact approved dry-run Markdown file.")
    create_parser.add_argument("--yes", action="store_true", help="Confirm the approved live write.")
    create_parser.set_defaults(handler=create)

    assignment_preview_parser = subparsers.add_parser(
        "preview-milestone-assignment", help="Preview one bounded issue milestone assignment."
    )
    add_assignment_arguments(assignment_preview_parser)
    assignment_preview_parser.add_argument("--output", required=True, help="Markdown preview output path.")
    assignment_preview_parser.add_argument("--force", action="store_true", help="Overwrite a local preview.")
    assignment_preview_parser.set_defaults(handler=preview_milestone_assignment)

    assignment_parser = subparsers.add_parser(
        "assign-milestone", help="Assign one existing issue to one active milestone."
    )
    add_assignment_arguments(assignment_parser)
    assignment_parser.add_argument("--approved-preview", required=True, help="Exact approved assignment preview.")
    assignment_parser.add_argument("--yes", action="store_true", help="Confirm the approved live write.")
    assignment_parser.set_defaults(handler=assign_milestone)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
