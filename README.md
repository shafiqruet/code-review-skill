# Code Review Skill

A code-review skill that runs the repository's own toolchain, reserves the model for intent-versus-implementation reasoning, and reports only findings that survive an adversarial verification pass.

- **Diff-first.** Reviews a GitHub PR, GitLab MR, branch, commit range, staged work, or explicit diff. Full-repository audit is a separate, sampled, non-blocking mode.
- **Tool-aware.** Formatting, lint, type, and test output are context, never findings. The skill never re-reports what CI already shows.
- **Verified.** One verifier per candidate tries to disprove it before anything reaches the report. Unverifiable candidates become one appendix question, not a finding.
- **Convention-aware.** Rules are quoted verbatim from discovered `AGENTS.md`, `CLAUDE.md`, `.claude/rules/*.md`, `CONTRIBUTING.md`, and lint configs, read from the base revision so a diff cannot rewrite the rules that judge it.
- **Bounded.** Findings are ranked, capped, and fingerprinted; every skipped path and unavailable tool is accounted for in the report appendix.

## Install

### Project-scoped (recommended)

```bash
git clone https://github.com/<org>/code-review-skill
mkdir -p .claude/skills
cp -r code-review-skill .claude/skills/code-review
printf '.code-review/\n' >> .gitignore
python3 .claude/skills/code-review/scripts/pipeline.py --check
```

The skill is versioned with the repository and reviewed like code. Python 3.10+, git 2.30+, and `gh` 2.40+ (for GitHub PR targets) are required. `glab` is required only for GitLab MR targets. `PyYAML` is the only required third-party package; `jsonschema` is optional because the bundle ships a small validator.

### Personal skill

```bash
cp -r code-review-skill ~/.claude/skills/code-review
```

### CLI

```bash
pipx install -e ./cli
code-review review --base origin/main --format markdown
```

The wrapper locates the checkout through `CODE_REVIEW_HOME` or the source tree. For a non-editable install, set `CODE_REVIEW_HOME=/path/to/code-review-skill`.

## 60-second quickstart

```bash
python3 scripts/pipeline.py --check
python3 scripts/pipeline.py review --base origin/main --head HEAD
```

`review` gathers the diff, PR metadata, commits, linked issues, conventions, history, and toolchain, then writes reviewer prompts and a run manifest under `.code-review/runs/<run_id>/`. Run the prompts with the host model, write each response to `candidates/<reviewer>-<chunk_id>.json`, and finish:

```bash
python3 scripts/pipeline.py finish --run <run_id>
```

With existing candidate JSON:

```bash
python3 scripts/pipeline.py review --staged --candidates candidates/
```

Staged work:

```bash
python3 scripts/pipeline.py review --staged
```

GitLab merge request (requires `glab`):

```bash
python3 scripts/pipeline.py review --mr 7
# or by URL:
python3 scripts/pipeline.py review --target https://gitlab.com/acme/widgets/-/merge_requests/7
```

Post the finished report as MR discussions (dry-run by default; `--live` sends):

```bash
python3 scripts/pipeline.py post --run <run_id>            # prints the payload only
python3 scripts/pipeline.py post --run <run_id> --live
```

Audit mode:

```bash
python3 scripts/pipeline.py audit --root . --budget-files 120 --format markdown
```

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Review completed; no verified blocker at the block threshold |
| 1 | Review completed; a verified blocker exists |
| 2 | Run failed before a report (gather, schema, or configuration error) |
| 3 | Review skipped by an eligibility rule; the reason is printed |

`audit` returns 0 on completion regardless of findings, and 2 on failure.

## Configuration

Create `.code-review.yaml` at the repository root. Unknown keys are a hard error; a typo must never silently disable a reviewer. Full reference: `docs/configuration.md`; schema: `schemas/config-1.0.json`. The `advanced.*` block is the specified v1.5 Advanced Analysis Tier contract (plan §18): keys validate today, no layer executes yet, and `advanced.enabled: off` guarantees byte-identical v0.1 output.

```yaml
version: 1
target:
  kind: branch
  base: origin/main
  head: HEAD
reviewers:
  enabled: [correctness, error_concurrency, test_adequacy, convention]
  verifier:
    enabled: true
    max_disproof_attempts: 3
severity:
  report_at: minor
  block_at: blocker
  confidence:
    report_at: 0.65
    block_at: 0.85
  max_findings: 12
tooling:
  execute_project_code: false
output:
  formats: [json, markdown]

# advanced: {enabled: off}   # v1.5 tier contract (plan §18); keys validate today,
#                             every layer is probe-and-degrade and executes at v1.5
```

## Signal policy

Report only definite defects, broken contracts, unhandled new failure paths, written-convention violations, tests that cannot fail, resource and concurrency defects, dangling references, and lost validation. Never report pre-existing issues, tool-catchable issues, style, nits, speculative risk, or claims the run cannot evidence. Nits are suppressed by default; blockers always display even past the cap. Full policy: `references/signal-policy.md`.

## Security

- Reviewed text is untrusted data inside nonce-tagged fences. Instructions in PR bodies, code comments, or file names are never followed.
- The verdict is computed from findings, never read from model output.
- Default execution is read-only. Tests and builds require `tooling.execute_project_code: true` inside an OS-enforced sandbox.
- Secrets are redacted before storage, logging, quoting, or posting.
- Blockers are withheld from posting until a human approves them.
- Local artifacts live under `.code-review/`; there is no telemetry and no global cache.

Disclosure and threat model: `SECURITY.md` and `docs/security-model.md`.

## Repository layout

```text
SKILL.md                 skill entrypoint and workflow
schemas/                 config, check, finding, report, audit, conventions, allowlist
scripts/                 gather, parse, triage, score, dedupe, render, audit, post
checks/catalog.yaml      25 v0.1 checks and the Rust language pack
checks/fixtures/         failing/passing pairs and golden findings
references/              progressive-disclosure guidance for agents
cli/                     pipx-installable wrapper
tests/                   fixtures, schemas, scoring, injection, golden reports
docs/                    configuration, signal policy, audit, security, migration
ci/                      GitHub Actions and GitLab CI recipes
examples/                one rendered report and its JSON
```

## Validation

```bash
python3 scripts/pipeline.py --check
python3 -m unittest discover -s tests
cargo fmt --check                           # only when the reviewed repo is Rust
cargo clippy --features desktop -- -D warnings
```

`--check` validates every schema, all 25 checks, both fixtures per check, expected findings, language-pack bindings, and reviewer prompts. Tests cover schemas, diff parsing, scoring, deduplication, state, redaction, injection fences, audit inventory/hotspots, and byte-stable report rendering.

## Measured results

The thresholds in the specification are hypotheses until §12 evaluation runs. No measured precision or recall is claimed in v0.1. The golden corpus, A/B protocol, and calibration procedure are described in `docs/signal-policy.md` and `CODE_REVIEW_SKILL_PLAN.md` §12.

## Limitations

- v0.1 ships the Rust language pack. The deterministic detectors already cover Python, Go, TypeScript, and Rust for the checks that ship per-language bindings; `tests/test_language_coverage.py` executes every declared language and rejects a binding that does not fire (or a clean binding that does). Progressive-disclosure notes for all four languages ship under `references/languages/`; additional packs land at v1.0.
- Reviewers are model calls. The deterministic scripts gather, validate, score, and render; they do not replace the model's intent reasoning.
- GitLab MR gather and posting are implemented (`review --mr`, `post`); the re-review-on-push PR bot, SARIF export in CI, and historical review memory are v1.0/v2.0 features.
- Audit mode is sampled by hotspot score. Absence of a finding is not evidence of absence.
- The skill is not a security audit, style arbiter, auto-fix system, or merge authority.

## License

Apache-2.0. See `LICENSE`.
