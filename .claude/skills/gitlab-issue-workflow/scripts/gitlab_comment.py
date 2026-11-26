#!/usr/bin/env python3
"""Preview or post one exact GitLab issue comment through glab."""

from __future__ import annotations

import argparse
import json
from typing import Any

from _gitlab import (
    authenticate,
    fail,
    load_text,
    parse_project_url,
    positive_int,
    read_issue,
    relay,
    require_approved_preview,
    run_glab,
    verify_project,
    write_preview,
)


def inline_code(value: str) -> str:
    return "`" + value.replace("`", "\\`") + "`"


def load_body(path_value: str) -> str:
    _, body = load_text(path_value, "Comment body file")
    if "{{" in body or "}}" in body:
        fail("Comment body still contains unresolved template fields.")
    return body


def render_preview(args: argparse.Namespace) -> str:
    target = parse_project_url(args.repo)
    iid = positive_int(args.issue, "Issue IID")
    body = load_body(args.body_file)
    return (
        "# GitLab issue comment preview\n\n"
        "> **Dry run only:** This comment was not posted to GitLab.\n\n"
        f"> **Project:** {inline_code(target.url)}  \n"
        f"> **Issue:** {inline_code(str(iid))}\n\n"
        "---\n\n"
        f"{body}\n"
    )


def preview(args: argparse.Namespace) -> int:
    write_preview(args.output, render_preview(args), args.force)
    return 0


def contains_exact_string(value: Any, expected: str) -> bool:
    if isinstance(value, str):
        return value.strip() == expected.strip()
    if isinstance(value, dict):
        return any(contains_exact_string(item, expected) for item in value.values())
    if isinstance(value, list):
        return any(contains_exact_string(item, expected) for item in value)
    return False


def post(args: argparse.Namespace) -> int:
    target = parse_project_url(args.repo)
    iid = positive_int(args.issue, "Issue IID")
    body = load_body(args.body_file)
    expected = render_preview(args)
    require_approved_preview(args.approved_preview, expected)
    if not args.yes:
        fail("Refusing live comment creation without --yes after exact-preview approval.")

    authenticate(target)
    verify_project(target)
    issue = read_issue(target, iid)
    if issue.get("state") not in {None, "open", "opened"}:
        fail(f"Issue {iid} is not open; refusing to post the comment.")

    completed = run_glab(
        [
            "glab",
            "issue",
            "note",
            str(iid),
            "--repo",
            target.url,
            "--message",
            body,
        ]
    )
    relay(completed)

    readback = read_issue(target, iid, comments=True)
    if not contains_exact_string(readback, body):
        fail("Comment command succeeded, but exact-body readback verification failed.")
    print(
        json.dumps(
            {
                "project": target.path,
                "issue": iid,
                "comment_verified": True,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


def add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--repo", required=True, help="Full HTTPS project URL.")
    parser.add_argument("--issue", required=True, help="Positive issue IID.")
    parser.add_argument("--body-file", required=True, help="Completed Markdown comment body.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    preview_parser = subparsers.add_parser("preview", help="Create a no-write comment preview.")
    add_common(preview_parser)
    preview_parser.add_argument("--output", required=True, help="Markdown preview output path.")
    preview_parser.add_argument("--force", action="store_true", help="Overwrite a local preview.")
    preview_parser.set_defaults(handler=preview)

    post_parser = subparsers.add_parser("post", help="Post the exact approved comment through glab.")
    add_common(post_parser)
    post_parser.add_argument("--approved-preview", required=True, help="Exact approved comment preview.")
    post_parser.add_argument("--yes", action="store_true", help="Confirm the authorized live write.")
    post_parser.set_defaults(handler=post)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
