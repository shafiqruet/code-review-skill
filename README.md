# Code Review Skill

A code-review skill that runs the repository's own toolchain, reserves the model for intent-versus-implementation reasoning, and reports only findings that survive an adversarial verification pass.

- **Diff-first.** Reviews a GitHub PR, GitLab MR, branch, commit range, or staged work. Full-repository audit is a separate, sampled, non-blocking mode.
- **Tool-aware.** Formatting, lint, type, and test output are context, never findings. The skill never re-reports what CI already shows.
- **Verified.** One verifier per candidate tries to disprove it before anything reaches the report. Unverifiable candidates become one appendix question, not a finding.
- **Convention-aware.** Rules are quoted verbatim from discovered `AGENTS.md`, `CLAUDE.md`, `.claude/rules/*.md`, `CONTRIBUTING.md`, and lint configs, read from the base revision so a diff cannot rewrite the rules that judge it.
- **Bounded.** Findings are ranked, capped, and fingerprinted; every skipped path and unavailable tool is accounted for in the report appendix.
- **Deterministic core.** 25 built-in checks with per-language detectors (Python, Go, TypeScript, Rust), schema-validated artifacts, and byte-stable reports.

## Quick start

1. **Install the skill into your project:**

   ```bash
   git clone https://github.com/shafiqruet/code-review-skill.git /tmp/code-review-skill
   cd /path/to/your-project
   /tmp/code-review-skill/install.sh
   printf '.code-review/\n' >> .gitignore
   python3 .claude/skills/code-review/scripts/pipeline.py --check
   ```

2. **Open your agent in the project** (Claude Code, Pi, or any agent that loads skills from the installed directory).

3. **Ask for a review.** Use a prompt from the table below.

That is all. `install.sh` copies the skill to `.claude/skills/code-review/` in the current project.

## Which prompt should I use?

| You want to… | Say this to the agent | What runs |
|---|---|---|
| Review a GitHub PR | `review this PR` or `review PR #412` | `review --pr 412` |
| Review a GitLab MR | `review this merge request` or `review MR !7` | `review --mr 7` |
| Review your branch against main | `review my branch against origin/main` | `review --base origin/main --head HEAD` |
| Review staged changes | `review my staged changes` | `review --staged` |
| Review a commit range | `review commits a1b2c3d..HEAD` | `review --commit-range a1b2c3d..HEAD` |
| Review the whole codebase | `audit this codebase` | `audit --root .` |
| Review the whole codebase (alternate wording) | `review this codebase` or `full-repo audit` | `audit --root .` |

The skill also accepts `audit this PR` and `what's wrong with this diff` / `is this ready to merge`.

> **Diff review vs. audit:** diff review reports only issues introduced or worsened by the change. Whole-repository audit samples files by hotspot score and reports pre-existing defects too. Audit is opt-in and never gates CI.

## Requirements

- Python 3.10+
- git 2.30+
- `PyYAML` (the only required third-party package; `jsonschema` is optional because the bundle ships a small validator)
- `gh` 2.40+ for GitHub PR targets
- `glab` for GitLab MR targets
- Optional tools (`cargo`, `ruff`, `mypy`, `tsc`, `eslint`, `semgrep`, `gitleaks`) improve coverage when installed; a missing tool lowers coverage, never blocks a review.

## Install

### Project-scoped (recommended)

```bash
git clone https://github.com/shafiqruet/code-review-skill.git /tmp/code-review-skill
cd /path/to/your-project
/tmp/code-review-skill/install.sh
printf '.code-review/\n' >> .gitignore
python3 .claude/skills/code-review/scripts/pipeline.py --check
```

`install.sh` excludes `.git/`, `.claude/`, `.scratch/`, `.code-review/`, and Python caches, so a clone's VCS metadata or local Claude links never leak into the installed skill. It uses real copies (not symlinks), so it also works on Windows.

### Install into a specific project

```bash
./install.sh /path/to/project        # -> <project>/.claude/skills/code-review
```

### Personal skill (all projects)

```bash
./install.sh --personal              # Claude Code: ~/.claude/skills/code-review
./install.sh --pi                    # Pi: ~/.agents/skills/code-review
```

Installed skills run the pipeline by absolute path from the reviewed repository root. In `SKILL.md`, `SKILL_DIR` is the directory containing the skill; do not assume `scripts/pipeline.py` exists in the reviewed project.

### Move a folder manually

```bash
/tmp/code-review-skill/install.sh --package
# creates ./code-review/ — move it to <project>/.claude/skills/code-review
```

### CLI wrapper

```bash
pipx install -e ./cli
code-review review --base origin/main --format markdown
```

The wrapper locates the checkout through `CODE_REVIEW_HOME` or the source tree. For a non-editable install, set `CODE_REVIEW_HOME=/path/to/code-review-skill`.

### What is in this repository

- `.git/` is created locally by git on clone and is never tracked content.
- `.claude/` only holds relative symlinks for Claude Code to discover this repo's own skill while working here; it is excluded from installs.
- `.code-review/` and `.scratch/` are ephemeral and git-ignored.
- No secrets or credentials are tracked; `.env*` files are git-ignored.

## How it works

### Diff review workflow

When you ask the agent to review a PR, branch, commit range, or staged diff:

1. **Gather** — the skill runs `review` and writes `prompts/`, `triage.json`, `hunks.json`, `meta.json`, `conventions.json`, `history.json`, `toolchain.json`, `detected.json`, and `manifest.json` under `.code-review/runs/<run_id>/`.
2. **Run prompts** — the host model executes each prompt in `prompts/` and saves the JSON response under `candidates/`.
3. **Finish** — `finish --run <run_id>` validates citations, scores candidates, merges detector findings, applies allowlist/inline suppression, and renders the report.
4. **Post** — dry-run by default; `--live` posts to the PR/MR.

You can also run the pipeline yourself:

```bash
python3 scripts/pipeline.py --check
python3 scripts/pipeline.py review --base origin/main --head HEAD
python3 scripts/pipeline.py finish --run <run_id>
```

`finish` reads `candidates/` inside the run directory by default, so `--candidates` is optional. With existing candidate JSON:

```bash
python3 scripts/pipeline.py review --staged --candidates candidates/
```

### Audit workflow (whole repository)

Ask the agent **"audit this codebase"** (or **"full-repo audit"**), or run the pipeline directly:

```bash
python3 scripts/pipeline.py audit --root . --budget-files 120 --time 90m --format markdown
```

Audit samples the repository by hotspot score, runs the same evidence/verification bar, and renders `AUDIT_REPORT.md` and `audit-report.json` under `.code-review/runs/<run_id>/`. It never gates CI (exit 0 on completion, 2 on failure).

Audit does not call a model itself. The agent reviews the hotspot files, writes verified candidates to a directory, and passes it with `--candidates`:

```bash
python3 scripts/pipeline.py audit --root . --candidates candidates/ --min-severity minor --format markdown
```

Without `--candidates`, the audit reports zero findings. Useful flags:

- `--budget-files N` — maximum files to review (default 120).
- `--time 90m` — wall-clock budget (`30s`, `90m`, `2h`).
- `--min-severity minor` — filter candidate findings by severity.
- `--candidates <dir>` — score candidate findings for the audit.
- `--write-baseline` — write `.code-review/audit-baseline.json` after a human-approved audit; subsequent audits report new/existing/fixed findings. CI reads the baseline, never writes it.

See `docs/audit.md`.

## Usage

### Targets

| Target | Command |
|---|---|
| Branch diff | `review --base origin/main --head HEAD` |
| Commit range | `review --commit-range a1b2c3d..HEAD` |
| Staged changes | `review --staged` |
| GitHub PR | `review --pr 412` or `review --target 412` or `review --target https://github.com/acme/widgets/pull/412` |
| GitLab MR | `review --mr 7` or `review --target https://gitlab.com/acme/widgets/-/merge_requests/7` |
| Config default | set `target.kind` in `.code-review.yaml` |

`--target` also accepts a branch name (treated as `base`) or an `a..b` range. `--repo` and `--config` select a different checkout or config file.

A `branch` target requires a clean working tree; pass `--allow-dirty` to review the dirty tree and record `dirty_tree: true`. A `staged` target inverts that requirement: the index is the only delta.

### Useful review flags

- `--auto-verify` — run the structural verifier for candidates whose verifier is still `pending`: confirms a candidate only when its quote matches the cited side and the line is in the changed ranges; otherwise refutes it. It does not execute code or reproduce triggers.
- `--explain` — write `dropped.jsonl` with every dropped/suppressed candidate and print counts to stderr.
- `--format json,markdown,sarif` — choose rendered outputs (default from config: `json,markdown`).
- `--output-dir <dir>` — override the run root (default `.code-review/runs`).
- `--allow-exec` — allow executing project code/tests, only when `tooling.execute_project_code: true` and `CODE_REVIEW_SANDBOX=1` are also set.
- `--dry-run` — write artifacts and print the posting payload without sending it.

### Posting

```bash
python3 scripts/pipeline.py post --run <run_id>            # prints the payload only
python3 scripts/pipeline.py post --run <run_id> --live     # sends to GitHub/GitLab
python3 scripts/pipeline.py post --run <run_id> --live --approve-blockers
```

Posting is dry-run by default. Blockers are withheld until a human approves them with `--approve-blockers` or `CR_APPROVE_BLOCKERS=1`. The skill submits `COMMENT` only; it never approves or requests changes. A fingerprint ledger prevents duplicate comments on re-runs.

### Dismissals

```bash
python3 scripts/pipeline.py dismiss <finding_id> --reason "Intentional: GTK callbacks cannot propagate Result"
```

Records a reasoned dismissal in `.code-review/state.json` so the fingerprint is remembered across runs. The reason is required.

### Suppression and allowlists

- **Inline marker** on the line or the line above: `// code-review: ignore CR-CMP-001 reason: GTK callback cannot propagate Result`.
- **Allowlist** `.code-review-allowlist.yaml` (same directory as config). Every entry needs a `reason`; an optional `expires` date makes suppressions decay. Expired or reason-less entries are invalid and record `suppression_invalid`. Over 200 entries fails the run. Suppression hides a finding from posting, never from `report.json`; blockers are never hidden.

```yaml
version: 1
entries:
  - fingerprint: "sha256:..."
    reason: "Test fixture intentionally embeds a private key; replaced in v2."
    expires: 2026-06-30
  - check_id: CR-CMP-001
    path_glob: "src/desktop/*.rs"
    reason: "GTK callbacks cannot propagate Result; unwrap is the module convention."
```

### Custom checks and team rules

- **Custom check packs** — drop a YAML file in `checks/custom/` (or any `checks.custom_paths` directory) using IDs `CR-<AREA>-9XX`. A local check obeys the same schema and fixture rule as a built-in check: `--check` refuses to load it without `failing.diff`, `passing.diff`, and `expected.json`. See `checks/custom/README.md`.
- **Semgrep rules** — team-specific patterns live in `checks/semgrep/`. A hit sets tool corroboration `T = 0.50`; it is never a finding by itself. Run with `semgrep --config checks/semgrep/ --json --metrics=off --error --quiet`. See `checks/semgrep/README.md`.
- **Language packs** — `checks/languages/rust.yaml` binds selectors to checks; detectors cover Python, Go, TypeScript, and Rust. Progressive-disclosure notes live under `references/languages/`.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Review completed; no verified blocker at the block threshold |
| 1 | Review completed; a verified blocker exists |
| 2 | Run failed before a report (gather, schema, or configuration error) |
| 3 | Review skipped by an eligibility rule; the reason is printed |

`audit` returns 0 on completion regardless of findings, and 2 on failure.

## Configuration

Create `.code-review.yaml` at the repository root. Unknown keys are a hard error; a typo must never silently disable a reviewer. Full reference: `docs/configuration.md`; schema: `schemas/config-1.0.json`.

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
  formats: [json, markdown]   # add sarif for code scanning

# advanced: {enabled: off}    # v1.5 tier contract (plan §18); keys validate today,
#                             # every layer is probe-and-degrade and executes at v1.5
```

The `advanced.*` block is the specified v1.5 Advanced Analysis Tier contract (plan §18): keys validate today, no layer executes yet, and `advanced.enabled: off` guarantees byte-identical v0.1 output.

## Signal policy

Report only definite defects, broken contracts, unhandled new failure paths, written-convention violations, tests that cannot fail, resource and concurrency defects, dangling references, and lost validation. Never report pre-existing issues, tool-catchable issues, style, nits, speculative risk, or claims the run cannot evidence. Nits are suppressed by default; blockers always display even past the cap. Full policy: `references/signal-policy.md`.

## Security

- Reviewed text is untrusted data inside nonce-tagged fences. Instructions in PR bodies, code comments, or file names are never followed.
- The verdict is computed from findings, never read from model output.
- Default execution is read-only. Tests and builds require `tooling.execute_project_code: true` inside an OS-enforced sandbox (`CODE_REVIEW_SANDBOX=1`).
- Secrets are redacted before storage, logging, quoting, or posting.
- Blockers are withheld from posting until a human approves them.
- Local artifacts live under `.code-review/`; there is no telemetry and no global cache.

Disclosure and threat model: `SECURITY.md` and `docs/security-model.md`.

## Troubleshooting

- **The agent does not recognize the skill.** Confirm the skill directory exists at `.claude/skills/code-review/` (or `~/.claude/skills/code-review` for personal installs) and restart the agent.
- **`--check` fails.** Run it from the reviewed project root and confirm `PyYAML` is installed: `python3 -m pip install PyYAML`.
- **PR review fails.** Confirm `gh auth status` (GitHub) or `glab auth status` (GitLab) succeeds.
- **Audit reports zero findings.** Pass `--candidates <dir>` with verified candidate JSON; audit does not call a model itself.
- **A finding is wrong.** Dismiss it with a reason (`dismiss <finding_id> --reason "..."`) or add an inline suppression/allowlist entry.

## Repository layout

```text
SKILL.md                 skill entrypoint and workflow
schemas/                 config, check, finding, report, audit, conventions, allowlist
scripts/                 gather, parse, triage, score, dedupe, render, audit, post
checks/catalog.yaml      25 built-in checks
checks/languages/        language packs and selector bindings
checks/fixtures/         failing/passing pairs and golden findings
checks/custom/           team check packs (CR-*-9XX)
checks/semgrep/          team semgrep patterns
references/              progressive-disclosure guidance for agents
cli/                     pipx-installable wrapper
install.sh               copy the skill into a project's .claude/skills/code-review
tests/                   fixtures, schemas, scoring, injection, golden reports
docs/                    configuration, signal policy, audit, security, migration
ci/                      GitHub Actions and GitLab CI recipes
examples/                one rendered report and its JSON
```

## Validation

```bash
python3 scripts/pipeline.py --check
python3 -m unittest discover -s tests
```

`--check` validates every schema, all 25 checks, both fixtures per check, expected findings, language-pack bindings, and reviewer prompts. The unit suite covers schemas, diff parsing, scoring, deduplication, state, redaction, injection fences, audit inventory/hotspots, detector corpus, language coverage, and byte-stable report rendering.

## Measured results

The thresholds in the specification are hypotheses until §12 evaluation runs. No measured precision or recall is claimed in v0.1. The golden corpus, A/B protocol, and calibration procedure are described in `docs/signal-policy.md` and `CODE_REVIEW_SKILL_PLAN.md` §12.

## Limitations

- v0.1 ships the Rust language pack; deterministic detectors cover Python, Go, TypeScript, and Rust for the checks that ship per-language bindings. `tests/test_language_coverage.py` executes every declared language and rejects a binding that does not fire (or a clean binding that does). Progressive-disclosure notes for all four languages ship under `references/languages/`; additional packs land at v1.0.
- Reviewers are model calls. The deterministic scripts gather, validate, score, and render; they do not replace the model's intent reasoning.
- GitLab MR gather and posting are implemented (`review --mr`, `post`). SARIF export is implemented (`--format sarif`), but wiring it into CI code scanning, the re-review-on-push PR bot, and historical review memory are v1.0/v2.0 features.
- Audit mode is sampled by hotspot score. Absence of a finding is not evidence of absence.
- The skill is not a security audit, style arbiter, auto-fix system, or merge authority.

## License

Apache-2.0. See `LICENSE`.
