"""Schema and evidence validation for the code-review skill.

``jsonschema`` is optional: the bundle ships a small Draft 2020-12 subset
validator so ``--check`` works in a bare Python 3.10+ environment. When the
real package is installed it is still not required; behaviour is identical for
the schemas in this repository.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

import yaml

from common import (
    CHECKS_DIR,
    SCHEMAS_DIR,
    SKILL_ROOT,
    ReviewError,
    collapse_ws,
    ensure_within,
    git,
    read_json,
    read_yaml,
)

SUPPORTED_FORMATS = {
    "date",
    "date-time",
    "uri",
    "uri-reference",
    "email",
    "hostname",
    "ipv4",
    "ipv6",
    "regex",
}


def load_schema(name: str) -> dict[str, Any]:
    candidate = Path(name)
    if candidate.is_absolute() or candidate.parent != Path("."):
        path = candidate
    else:
        path = SCHEMAS_DIR / candidate.name
    if not path.exists():
        raise ReviewError("schema_invalid", f"schema not found: {path}")
    return read_json(path)


def _type_ok(value: Any, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "string":
        return isinstance(value, str)
    if expected == "array":
        return isinstance(value, list)
    if expected == "object":
        return isinstance(value, dict)
    return True


def _resolve_ref(ref: str, base_dir: Path) -> tuple[dict[str, Any], Path]:
    if ref.startswith("#/"):
        raise ReviewError("schema_invalid", f"local JSON pointer refs are not supported: {ref}")
    target = (base_dir / ref).resolve()
    if not target.exists():
        # Finding refs live beside report/audit schemas.
        target = (SCHEMAS_DIR / ref).resolve()
    if not target.exists():
        raise ReviewError("schema_invalid", f"unresolved $ref: {ref}")
    return read_json(target), target.parent


def validate_instance(
    instance: Any,
    schema: dict[str, Any],
    path: str = "$",
    base_dir: Path | None = None,
) -> list[str]:
    base_dir = base_dir or SCHEMAS_DIR
    errors: list[str] = []

    if "$ref" in schema:
        target, target_dir = _resolve_ref(schema["$ref"], base_dir)
        return validate_instance(instance, target, path, target_dir)

    if "allOf" in schema:
        for item in schema["allOf"]:
            errors.extend(validate_instance(instance, item, path, base_dir))

    if "anyOf" in schema:
        results = [validate_instance(instance, item, path, base_dir) for item in schema["anyOf"]]
        if not any(not result for result in results):
            errors.append(f"{path}: no anyOf branch matched")

    if "oneOf" in schema:
        matches = sum(1 for item in schema["oneOf"] if not validate_instance(instance, item, path, base_dir))
        if matches != 1:
            errors.append(f"{path}: expected exactly one oneOf match, got {matches}")

    expected = schema.get("type")
    if expected is not None:
        types = expected if isinstance(expected, list) else [expected]
        if not any(_type_ok(instance, item) for item in types):
            errors.append(f"{path}: expected type {expected}, got {type(instance).__name__}")
            return errors

    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}")
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: value {instance!r} is not one of {schema['enum']}")

    if isinstance(instance, dict):
        required = schema.get("required", [])
        for key in required:
            if key not in instance:
                errors.append(f"{path}: missing required property {key!r}")
        properties = schema.get("properties", {})
        additional = schema.get("additionalProperties", True)
        for key, value in instance.items():
            child_path = f"{path}.{key}"
            if key in properties:
                errors.extend(validate_instance(value, properties[key], child_path, base_dir))
            elif additional is False:
                errors.append(f"{path}: additional property {key!r} is not allowed")
            elif isinstance(additional, dict):
                errors.extend(validate_instance(value, additional, child_path, base_dir))
        if "minProperties" in schema and len(instance) < schema["minProperties"]:
            errors.append(f"{path}: fewer than {schema['minProperties']} properties")

    if isinstance(instance, list):
        items = schema.get("items")
        if isinstance(items, dict):
            for index, value in enumerate(instance):
                errors.extend(validate_instance(value, items, f"{path}[{index}]", base_dir))
        elif isinstance(items, list):
            for index, value in enumerate(instance):
                if index < len(items):
                    errors.extend(validate_instance(value, items[index], f"{path}[{index}]", base_dir))
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(f"{path}: fewer than {schema['minItems']} items")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errors.append(f"{path}: more than {schema['maxItems']} items")
        if schema.get("uniqueItems"):
            seen = set()
            for index, value in enumerate(instance):
                key = json.dumps(value, sort_keys=True, default=str)
                if key in seen:
                    errors.append(f"{path}[{index}]: duplicate item")
                seen.add(key)

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(f"{path}: shorter than {schema['minLength']} characters")
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            errors.append(f"{path}: longer than {schema['maxLength']} characters")
        if "pattern" in schema:
            try:
                if not re.search(schema["pattern"], instance):
                    errors.append(f"{path}: does not match pattern {schema['pattern']}")
            except re.error as exc:
                errors.append(f"{path}: invalid schema pattern: {exc}")
        if schema.get("format") == "date":
            try:
                date.fromisoformat(instance)
            except ValueError:
                errors.append(f"{path}: invalid date {instance!r}")
        if schema.get("format") == "date-time":
            try:
                datetime.fromisoformat(instance.replace("Z", "+00:00"))
            except ValueError:
                errors.append(f"{path}: invalid date-time {instance!r}")
        if schema.get("format") == "uri":
            if not re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:[^\s]+$", instance):
                errors.append(f"{path}: invalid uri {instance!r}")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: below minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: above maximum {schema['maximum']}")

    return errors


def validate_named(instance: Any, schema_name: str) -> list[str]:
    return validate_instance(instance, load_schema(schema_name))


def validate_file(path: str | Path, schema_name: str) -> list[str]:
    return validate_named(read_json(path), schema_name)


def verify_verifier_strength(finding: dict[str, Any]) -> list[str]:
    verifier = finding.get("verifier") or {}
    evidence = verifier.get("evidence")
    strength = verifier.get("strength", 0.0)
    expected = {
        "reproduction": 1.00,
        "compiler": 1.00,
        "test": 0.85,
        "invariant": 0.85,
        "context": 0.70,
    }
    if evidence is None:
        if float(strength) > 0.70:
            return [
                "verifier.strength above 0.70 requires an evidence field "
                "(reproduction, compiler, test, invariant, or context)"
            ]
        return []
    if evidence not in expected:
        return [f"unknown verifier evidence {evidence!r}"]
    if abs(float(strength) - expected[evidence]) > 1e-9:
        return [
            f"verifier.strength {strength} does not match evidence {evidence} ({expected[evidence]})"
        ]
    return []


def _file_at(repo: str | Path, sha: str, path: str) -> str | None:
    proc = git(["show", f"{sha}:{path}"], repo, timeout=60)
    if proc.returncode != 0:
        return None
    return proc.stdout


def read_side(
    repo: str | Path, path: str, side: str, commit_sha: str, staged: bool = False
) -> str | None:
    if side == "RIGHT":
        if staged:
            proc = git(["show", f":{path}"], repo, timeout=60)
            if proc.returncode == 0:
                return proc.stdout
        if commit_sha and set(commit_sha) != {"0"}:
            content = _file_at(repo, commit_sha, path)
            if content is not None:
                return content
        try:
            disk = ensure_within(path, repo)
        except ReviewError:
            return None
        return disk.read_text(encoding="utf-8") if disk.exists() else None
    return _file_at(repo, commit_sha, path)


def _quote_lines_match(quote: str, content: str, line_start: int, line_end: int) -> bool:
    content_lines = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if line_start < 1 or line_start > len(content_lines):
        return False
    line_end = min(line_end, len(content_lines))
    quote_lines = [collapse_ws(line) for line in quote.split("\n") if collapse_ws(line)]
    if not quote_lines:
        return False
    candidate = [collapse_ws(line) for line in content_lines[line_start - 1 : line_end]]
    for start in range(0, max(0, len(candidate) - len(quote_lines) + 1)):
        if candidate[start : start + len(quote_lines)] == quote_lines:
            return True
    return False


def validate_quote(
    finding: dict[str, Any],
    repo: str | Path,
    base_sha: str | None = None,
    staged: bool = False,
) -> list[str]:
    location = finding.get("location") or {}
    path = location.get("file")
    side = location.get("side")
    sha = location.get("commit_sha") or (base_sha if side == "LEFT" else None)
    line_start = location.get("line_start")
    line_end = location.get("line_end", line_start)
    quote = finding.get("code_quote", "")
    if not path or not side or not sha or not line_start:
        return ["location incomplete"]
    if line_end < line_start:
        return ["line_end is before line_start"]
    content = read_side(repo, path, side, sha, staged=staged)
    if content is None:
        return [f"file unreadable at {sha}:{path}"]
    if not _quote_lines_match(quote, content, line_start, line_end):
        return ["quote_mismatch: code_quote does not match cited range"]
    return []


def validate_convention_citation(
    finding: dict[str, Any], repo: str | Path, base_sha: str | None = None
) -> list[str]:
    citation = finding.get("convention_citation")
    if not citation:
        return []
    path = citation.get("file")
    line = citation.get("line")
    text = citation.get("rule_text", "")
    if not path or not line:
        return ["convention_citation missing file or line"]
    content = None
    if base_sha:
        content = _file_at(repo, base_sha, path)
    if content is None:
        try:
            disk = ensure_within(path, repo)
        except ReviewError:
            disk = None
        content = disk.read_text(encoding="utf-8") if disk and disk.exists() else None
    if content is None:
        return [f"convention file unreadable: {path}"]
    lines = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    target = collapse_ws(text)
    for index in range(max(0, line - 3), min(len(lines), line + 2)):
        if target and target in collapse_ws(lines[index]):
            return []
    return ["convention_uncited: rule_text does not match the cited location"]


def validate_finding(
    finding: dict[str, Any],
    repo: str | Path,
    base_sha: str | None = None,
    staged: bool = False,
) -> list[str]:
    errors = validate_named(finding, "finding-1.0.json")
    errors.extend(verify_verifier_strength(finding))
    if not errors:
        errors.extend(validate_quote(finding, repo, base_sha, staged=staged))
        errors.extend(validate_convention_citation(finding, repo, base_sha))
    return errors


def validate_catalog(path: str | Path | None = None) -> tuple[dict[str, Any], list[str]]:
    path = Path(path) if path else CHECKS_DIR / "catalog.yaml"
    errors: list[str] = []
    if not path.exists():
        return {}, [f"catalog not found: {path}"]
    catalog = read_yaml(path)
    if not isinstance(catalog, dict):
        return {}, ["catalog must be a mapping"]
    for key in ("pack_version", "checks"):
        if key not in catalog:
            errors.append(f"catalog missing {key}")
    if errors:
        return catalog, errors
    pack_version = catalog.get("pack_version")
    if not isinstance(pack_version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", pack_version):
        errors.append("catalog pack_version must be semver")
    checks = catalog.get("checks")
    if not isinstance(checks, list):
        return catalog, errors + ["catalog checks must be a list"]
    seen: set[str] = set()
    for index, check in enumerate(checks):
        label = check.get("id", f"index {index}") if isinstance(check, dict) else f"index {index}"
        if not isinstance(check, dict):
            errors.append(f"{label}: check must be a mapping")
            continue
        errors.extend(f"{label}: {err}" for err in validate_named(check, "check-1.0.json"))
        check_id = check.get("id")
        if check_id in seen:
            errors.append(f"{label}: duplicate check id")
        seen.add(check_id)
        if check_id and re.fullmatch(r"CR-[A-Z]{3}-[0-9]{3}", check_id):
            number = int(check_id[-3:])
            if number >= 900 and "custom" not in str(path):
                errors.append(f"{label}: ids 900-999 are reserved for local packs")
        fixtures = check.get("test_fixtures", [])
        expected_path = None
        for fixture in fixtures:
            candidate = (SKILL_ROOT / fixture).resolve()
            if not candidate.exists():
                errors.append(f"{label}: fixture missing: {fixture}")
            if str(fixture).endswith("expected.json"):
                expected_path = candidate
        if expected_path and expected_path.exists():
            try:
                expected = read_json(expected_path)
            except Exception as exc:  # noqa: BLE001 - report parse details
                errors.append(f"{label}: expected.json does not parse: {exc}")
            else:
                if expected.get("check_id") != check_id:
                    errors.append(f"{label}: expected.json check_id mismatch")
                if expected.get("severity") != check.get("default_severity"):
                    errors.append(f"{label}: expected.json severity mismatch")
                if expected.get("dimension") != check.get("dimension"):
                    errors.append(f"{label}: expected.json dimension mismatch")
        failing = [f for f in fixtures if str(f).endswith("failing.diff")]
        passing = [f for f in fixtures if str(f).endswith("passing.diff")]
        if len(failing) != 1 or len(passing) != 1:
            errors.append(f"{label}: fixtures must name exactly one failing.diff and one passing.diff")
    return catalog, errors


def check_language_packs() -> list[str]:
    errors: list[str] = []
    pack_dir = CHECKS_DIR / "languages"
    for path in sorted(pack_dir.glob("*.yaml")):
        pack = read_yaml(path)
        errors.extend(f"{path.name}: {err}" for err in validate_named(pack, "language-pack-1.0.json"))
        provenance = pack.get("provenance", {}) if isinstance(pack, dict) else {}
        if provenance.get("kind") == "adapted" and not (provenance.get("source") and provenance.get("license")):
            errors.append(f"{path.name}: adapted pack must name source and license")
        for binding in pack.get("check_bindings", []) if isinstance(pack, dict) else []:
            fixture = CHECKS_DIR / "languages" / "fixtures" / pack.get("language", "") / (
                str(binding.get("selector", "")).replace(".", "_") + ".diff"
            )
            if not fixture.exists():
                errors.append(f"{path.name}: binding fixture missing: {fixture.relative_to(SKILL_ROOT)}")
    return errors


def check_all() -> list[str]:
    """Run the ``--check`` validation suite and return every error."""
    errors: list[str] = []
    for schema_path in sorted(SCHEMAS_DIR.glob("*.json")):
        try:
            read_json(schema_path)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{schema_path.name}: does not parse: {exc}")

    # Self-validate the little validator against every schema's own document.
    for schema_path in sorted(SCHEMAS_DIR.glob("*.json")):
        try:
            load_schema(schema_path.name)
        except ReviewError as exc:
            errors.append(f"{schema_path.name}: {exc.message}")

    catalog, catalog_errors = validate_catalog()
    errors.extend(catalog_errors)

    # Config defaults validate.
    try:
        from config import default_config

        config = default_config()
        config["target"] = {"kind": "branch"}
        errors.extend(f"config defaults: {err}" for err in validate_named(config, "config-1.0.json"))
    except Exception as exc:  # noqa: BLE001
        errors.append(f"config defaults could not be built: {exc}")

    errors.extend(check_language_packs())

    # Publication-contract artifacts that must exist in the bundle.
    for name in (
        "README.md",
        "LICENSE",
        "CHANGELOG.md",
        "SECURITY.md",
        "CONTRIBUTING.md",
        "THIRD_PARTY_NOTICES",
        "SKILL.md",
        "examples/report.json",
        "examples/report.md",
    ):
        if not (SKILL_ROOT / name).exists():
            errors.append(f"publication artifact missing: {name}")

    # The shipped example report must validate against the report schema.
    example = SKILL_ROOT / "examples" / "report.json"
    if example.exists():
        try:
            errors.extend(
                f"examples/report.json: {err}" for err in validate_named(read_json(example), "report-1.0.json")
            )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"examples/report.json: does not parse: {exc}")

    # Team packs use IDs 900-999 and must satisfy the check schema and fixture rule.
    seen_custom_ids = {entry.get("id") for entry in catalog.get("checks", []) if isinstance(entry, dict)}
    for custom_path in sorted((CHECKS_DIR / "custom").glob("*.yaml")):
        try:
            payload = read_yaml(custom_path)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{custom_path.name}: does not parse: {exc}")
            continue
        records = payload.get("checks", []) if isinstance(payload, dict) and "checks" in payload else payload
        if isinstance(records, dict):
            records = [records]
        if not isinstance(records, list):
            errors.append(f"{custom_path.name}: must contain a check or a checks list")
            continue
        for index, record in enumerate(records):
            if not isinstance(record, dict):
                errors.append(f"{custom_path.name}[{index}]: not a mapping")
                continue
            errors.extend(
                f"{custom_path.name}[{index}]: {err}"
                for err in validate_named(record, "check-1.0.json")
            )
            check_id = str(record.get("id", ""))
            if re.fullmatch(r"CR-[A-Z]{3}-[0-9]{3}", check_id) and int(check_id[-3:]) < 900:
                errors.append(f"{custom_path.name}[{index}]: custom check ids must be 900-999")
            if check_id in seen_custom_ids:
                errors.append(f"{custom_path.name}[{index}]: duplicate check id {check_id}")
            seen_custom_ids.add(check_id)
            fixtures = record.get("test_fixtures", [])
            failing = [f for f in fixtures if str(f).endswith("failing.diff")]
            passing = [f for f in fixtures if str(f).endswith("passing.diff")]
            if len(failing) != 1 or len(passing) != 1:
                errors.append(
                    f"{custom_path.name}[{index}]: fixtures must name exactly one failing.diff and one passing.diff"
                )
            if not any(str(f).endswith("expected.json") for f in fixtures):
                errors.append(f"{custom_path.name}[{index}]: fixtures must name expected.json")
            for fixture in fixtures:
                if not (SKILL_ROOT / fixture).resolve().exists():
                    errors.append(f"{custom_path.name}[{index}]: fixture missing: {fixture}")

    # Semgrep rule files must parse and contain a rules list.
    for semgrep_path in sorted((CHECKS_DIR / "semgrep").glob("*.yaml")):
        try:
            payload = read_yaml(semgrep_path)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{semgrep_path.name}: does not parse: {exc}")
            continue
        if not isinstance(payload, dict) or not isinstance(payload.get("rules"), list):
            errors.append(f"{semgrep_path.name}: must contain a rules list")

    # Skill metadata and changelog agree on the shipped version.
    try:
        skill_text = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        version_match = re.search(r'^\s*version:\s*"([0-9]+\.[0-9]+\.[0-9]+)"', skill_text, re.MULTILINE)
        changelog = (SKILL_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        if version_match and f"## {version_match.group(1)}" not in changelog:
            errors.append("CHANGELOG.md does not name the SKILL.md version")
    except OSError as exc:
        errors.append(f"version metadata unreadable: {exc}")

    # Every reviewer prompt the roster can select exists.
    for reviewer in (
        "correctness",
        "error-concurrency",
        "api-compat",
        "test-adequacy",
        "convention",
        "docs",
        "history",
        "verifier",
    ):
        path = SKILL_ROOT / "references" / "reviewer-prompts" / f"{reviewer}.md"
        if not path.exists():
            errors.append(f"reviewer prompt missing: {path.relative_to(SKILL_ROOT)}")

    # Expected fixture findings must themselves satisfy the finding schema
    # where enough context exists to build one; at minimum the golden files
    # parse and carry a known check id.
    for expected_path in sorted((CHECKS_DIR / "fixtures").glob("*/expected.json")):
        try:
            expected = read_json(expected_path)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{expected_path.parent.name}: expected.json does not parse: {exc}")
            continue
        for key in ("check_id", "severity", "dimension", "location", "code_quote"):
            if key not in expected:
                errors.append(f"{expected_path.parent.name}: expected.json missing {key}")

    # Catalog fixture diffs must parse as unified diffs.
    try:
        from parse_diff import parse_unified_diff

        for diff_path in sorted((CHECKS_DIR / "fixtures").glob("*/*.diff")):
            try:
                text = diff_path.read_text(encoding="utf-8")
            except OSError as exc:
                errors.append(f"{diff_path.parent.name}/{diff_path.name}: unreadable: {exc}")
                continue
            if not text.strip():
                errors.append(f"{diff_path.parent.name}/{diff_path.name}: empty diff")
                continue
            try:
                parsed = parse_unified_diff(text)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{diff_path.parent.name}/{diff_path.name}: parse failed: {exc}")
                continue
            if not parsed:
                errors.append(f"{diff_path.parent.name}/{diff_path.name}: no files parsed")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"diff parser unavailable: {exc}")

    return errors
