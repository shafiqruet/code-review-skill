# Contributing

## Before you start

- Read `CODE_REVIEW_SKILL_PLAN.md` for the contract; this repository implements v0.1 of that specification.
- Run `python3 scripts/pipeline.py --check` and `python3 -m unittest discover -s tests`. Both must pass.
- Keep `SKILL.md` under roughly 5k tokens. Depth belongs in `references/`; deterministic behavior belongs in `scripts/`.

## Adding or changing a check

1. Add a record to `checks/catalog.yaml` that validates against `schemas/check-1.0.json`. Required fields include `id`, `version`, `name`, `dimension`, `default_severity`, `languages`, `description`, `trigger_conditions`, `evidence_required`, `false_positive_guards`, `remediation_template`, `references`, `test_fixtures`, and `tags`.
2. Use a built-in ID (`CR-<AREA>-NNN`) or a local pack ID of 900–999. Duplicate IDs and IDs below 900 outside the built-in pack are rejected.
3. Create `checks/fixtures/<id>/failing.diff`, `passing.diff`, `expected.json`, and `PROVENANCE.md`. The failing/passing pair must differ only in the construct under test. `expected.json` names the check, severity, dimension, location, quote, trigger, verifier outcome/strength, minimum confidence, and `allowed_additional`.
4. Run `--check`. It verifies the schema, both diffs parse, expected.json matches the catalog metadata, and every fixture path exists. `--check` never runs a detector, so it cannot tell you a check works.
5. Run `tests/test_language_coverage.py`. For every language a check declares, it builds a real repository from `checks/fixtures/<id>/<lang>/{base,head}`, runs the actual detector, and requires the check to fire. A `<lang>-clean` directory is the mirror image: correct code that must not be reported. A check may keep a declared language only while it has a binding or an entry in that file's `UNPORTED` ledger, so a Rust-shaped regex cannot claim Python.
6. To support another language, put the syntax in the tables at the top of `scripts/detect.py` (`PUBLIC_FN`, `ANY_FN`, `BRANCH_COND`, `BLOCKING_CALLS`, `ASYNC_MARKER`, `OFF_BY_ONE`, `BOUND_GUARDS`), add the binding directory, and delete the pair from `UNPORTED`. Never write `if path.endswith(".rs")` inside a detector.
7. For a language-specific selector, add a binding to `checks/languages/<lang>.yaml` and a fixture under `checks/languages/fixtures/<lang>/`. Every selector needs a fixture. Adapted packs must name a source and license. These packs are metadata for reviewers today; the detector behaviour that reaches users is what step 5 proves.

## Deprecation

Removing or changing a check's semantics requires `deprecated: true` plus `replaced_by`, a `CHANGELOG.md` entry naming the check, fixture retention for two minor releases, and removal in the third. A semantic change is a minor bump; changing `id` or `dimension` is a major bump. Fingerprints exclude check versions so tuning a check does not orphan prior findings.

## Changing scripts or schemas

- Pure logic goes in a script with a unit test. One behavior per test; test names describe behavior.
- No new runtime dependency beyond `PyYAML` and optional `jsonschema`.
- No shell execution of reviewed content. Read-only tool invocations stay in `scripts/run_tools.py`; anything that compiles or runs project code must go through the execution-policy check.
- A breaking change to a schema, the config contract, or exit codes requires a minor bump pre-1.0 and a major bump after.
- Golden reports are byte-stable. Changing `examples/report.md` is an explicit, reviewed diff.

## Commit messages

Use conventional commits: `feat(checks):`, `fix(pipeline):`, `test:`, `docs:`, `chore:`.

## Review gate

`python3 scripts/pipeline.py --check`, the unit suite, and a reviewed `examples/report.md` diff are required. Do not commit `.code-review/` artifacts or session data.
