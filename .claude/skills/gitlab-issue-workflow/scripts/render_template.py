#!/usr/bin/env python3
"""Render one bundled coordination template from explicit key=value fields."""

from __future__ import annotations

import argparse
import re
from datetime import datetime
from pathlib import Path
from typing import NoReturn


SKILL_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = SKILL_ROOT / "assets" / "templates"
ALLOWED_TEMPLATES = {"claim", "progress", "blocked", "handoff", "completion"}
FIELD_PATTERN = re.compile(r"\{\{([a-zA-Z][a-zA-Z0-9_]*)\}\}")
CLAIM_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


def fail(message: str) -> NoReturn:
    raise SystemExit(message)


def parse_fields(values: list[str]) -> dict[str, str]:
    fields: dict[str, str] = {}
    for value in values:
        if "=" not in value:
            fail(f"Invalid field {value!r}; expected key=value.")
        key, field_value = value.split("=", 1)
        field_value = field_value.strip()
        if not key or key in fields:
            fail(f"Field key is empty or duplicated: {key!r}")
        if not field_value:
            fail(f"Field value is empty: {key!r}")
        if "{{" in field_value or "}}" in field_value:
            fail(f"Field contains an unresolved template marker: {key!r}")
        fields[key] = field_value
    return fields


def utc_timestamp(value: str, label: str) -> datetime:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", value):
        fail(f"{label} must use UTC format YYYY-MM-DDTHH:MM:SSZ.")
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")


def validate_semantics(template_name: str, fields: dict[str, str]) -> None:
    claim_id = fields.get("claim_id")
    if claim_id is not None and not CLAIM_ID_PATTERN.fullmatch(claim_id):
        fail("claim_id must be 1-128 safe identifier characters.")

    if template_name == "claim":
        claimed = utc_timestamp(fields["claimed_at_utc"], "claimed_at_utc")
        expires = utc_timestamp(fields["expires_at_utc"], "expires_at_utc")
        if expires <= claimed:
            fail("expires_at_utc must be later than claimed_at_utc.")
    if template_name == "handoff" and fields["claim_status"] not in {"released", "transferred"}:
        fail("handoff claim_status must be 'released' or 'transferred'.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", required=True, choices=sorted(ALLOWED_TEMPLATES))
    parser.add_argument("--output", required=True, help="Rendered Markdown output path.")
    parser.add_argument("--field", action="append", default=[], help="Template field as key=value; repeat as needed.")
    parser.add_argument("--force", action="store_true", help="Overwrite a local rendered file.")
    args = parser.parse_args()

    template_path = TEMPLATES / f"{args.template}.md"
    template = template_path.read_text(encoding="utf-8")
    required = set(FIELD_PATTERN.findall(template))
    fields = parse_fields(args.field)
    missing = sorted(required - fields.keys())
    extra = sorted(fields.keys() - required)
    if missing:
        fail("Missing template fields: " + ", ".join(missing))
    if extra:
        fail("Unexpected template fields: " + ", ".join(extra))
    validate_semantics(args.template, fields)

    rendered = FIELD_PATTERN.sub(lambda match: fields[match.group(1)], template)
    if FIELD_PATTERN.search(rendered):
        fail("Rendered output still contains unresolved fields.")

    output = Path(args.output).expanduser().resolve()
    if output.exists() and not args.force:
        fail(f"Refusing to overwrite {output}; pass --force to replace this local file.")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(rendered, encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
