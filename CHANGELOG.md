# Changelog

Skill and check-pack versions are tracked separately. Semver applies to each.

## Unreleased

- **Deep-review hardening.** Allowlist globs now use the same `**`-aware matcher
  as path filters (a single `*` no longer crosses directories), and non-list
  allowlist entries are rejected. Staged diffs annotate symbols from the index,
  TypeScript class methods get stable anchors, posted suggestion blocks exclude
  unified-diff headers, and `AGENTS.md`/`CLAUDE.md` command discovery only reads
  fenced command blocks. History evidence is fenced into reviewer prompts.
  Audit hotspot history now uses two batched git calls instead of two per file,
  and audit findings are returned in ranked order. Removed unused imports and
  variables across the scripts and tests.
- **Audit hotspot and inventory fixes.** Audit inventory now skips ephemeral and
  local-only directories (`.scratch`, `.claude`, `.agents`, `.pytest_cache`,
  `.venv`, `node_modules`, caches, and build output) instead of counting them as
  source. Hotspot `test_gap` now recognizes `test_<stem>`, `<stem>_test`, and
  `*_<stem>` test files, so covered files no longer receive a false test-gap
  penalty.
- **Installed-skill path handling.** `SKILL.md` now documents `SKILL_DIR` and
  invokes the pipeline by absolute path from the reviewed repository root, so a
  skill installed under `.claude/skills/code-review` or `~/.agents/skills` works
  in another project. Review output and `PENDING.md` print the resolved pipeline
  path and `--repo` argument.
- **Pi global install.** `install.sh --pi` installs to
  `~/.agents/skills/code-review`; `--personal` remains Claude Code's
  `~/.claude/skills/code-review`.
- **Convention imports and diff identity.** `@import` paths now preserve leading
  dots (`.claude/...`) and resolve `./`/`../` relative to the importing file
  instead of stripping every leading dot. `diff_hash` now includes removed and
  context lines, paths, and change type, so diffs that differ only in removed
  lines no longer share an identity.
- **Skill contract consistency.** `SKILL.md` now uses the report schema's
  `approve-ready` verdict name and permits the absolute-path Python invocation
  used by installed skills.
- **Toolchain and schema validation.** `AGENTS.md`/`CLAUDE.md` command parsing
  now recognizes Python/JS/Go linters and typecheckers (`ruff`, `mypy`, `tsc`,
  `eslint`, `gofmt`, `golangci-lint`, `python -m pytest/unittest`), and a present
  `gofmt` binary is treated as available even though `gofmt -h` exits nonzero.
  The dependency-free schema validator now enforces `format: uri`.
- **Install hygiene.** `install.sh` excludes `.agents`, `.mypy_cache`,
  `.ruff_cache`, `.tox`, `.venv`, `venv`, `node_modules`, coverage output, and
  frontend caches in addition to VCS and local Claude state.
- **Posting ledger integrity.** GitHub and GitLab posting no longer overwrite an
  existing summary comment id or an already-posted finding's comment id when a
  later run adds only new findings. `AGENTS.md`/`CLAUDE.md` command discovery now
  stops at the next heading instead of scanning later sections.
- **Redaction coverage.** Report/prompt redaction now also catches model API keys
  (`sk-...`), Google API keys, Bearer tokens, and credentialed database/AMQP
  connection strings; GitHub token matching accepts lengths above 36.

- Added repository hygiene tests that fail on high-confidence secrets in tracked
  files or commit messages (cloud keys, GitHub/GitLab/Slack/model tokens, JWTs,
  private keys, credentialed connection strings, Bearer tokens), with an
  allowlist for the deliberate redaction-test fixtures.

- `install.sh` now defaults to the current project (`.claude/skills/code-review`),
  supports `--personal`, and `--package` to create a ready-to-move `code-review/`
  folder. It refuses to install into the skill repository itself.

- **Repository hygiene and install.** Removed unrelated `.claude/` skills,
  rules, commands, specs, and reviews that belonged to another project; `.claude/`
  now only self-links this skill for local Claude Code discovery. Added
  `install.sh` to copy the skill into a target project's
  `.claude/skills/code-review` while excluding `.git/`, `.claude/`, `.scratch/`,
  `.code-review/`, and Python caches. `.gitignore` now covers `.env*` and local
  Claude settings. No secrets were found in tracked files.

- **Posting and toolchain fixes.** Live GitHub PR posting no longer raises a
  `NameError` (`is_gitlab_remote` was never imported and received the repo path
  instead of the remote URL). GitLab posting now records each finding's own
  discussion id in `posted.json` instead of reusing the last response id.
  `tooling.detect: explicit` commands now carry the `tool` key and run when
  execution is allowed; test-runner counts parse the numeric totals instead of
  counting matches. `audit --format` now controls which report artifacts are
  written, and audit findings respect the allowlist.
- **Custom check packs.** `checks.custom_paths` directories are now loaded by
  the catalog loader (skipping `catalog.yaml`), duplicate check ids are
  rejected, and `--check` enforces the fixture rule on custom packs.
- `post` validates the report schema before posting and returns exit 2 for a
  missing or invalid report.

- **Advanced-tier contract (plan §18, v1.5 preview).** Config accepts the
  `advanced.*` block: tier gate plus per-layer `off | auto | on` with the
  §18.11 budgets (`impact.max_hops/max_nodes/lsp_warmup_seconds`,
  `mutation.max_mutants/max_minutes`, `ensemble.k/near_block_band`,
  `architecture.max_new_transitive/allowed_licenses`, `intent.max_promises`).
  `check-1.0` admits the advanced areas `CR-IMP/TNT/MUT/UNS/INT/ARC-*` and the
  additive `advanced: true` catalog flag; `finding-1.0` gains the optional
  `analysis` object whose `tool` rejects `"missing"`, enforcing
  probe-and-degrade mechanically (§18.13). No layer executes yet and no
  default behavior changes; `advanced.enabled: off` is a byte-exact undo.
  Suite: `tests/test_advanced_tier.py` (13 tests).

- **GitLab MR targets (§13.2 two-platform parity).** `review --mr <iid|url>` resolves
  the MR through `glab api` (project and host parsed from the `origin` remote URL),
  fetches the head read-only when missing, and diffs locally from the API's `diff_refs`
  SHAs, mirroring the GitHub PR path. `post` builds MR discussions — one summary plus
  one positioned comment per in-diff finding, file-level comments otherwise — with the
  same dry-run default, blocker checkpoint, and `posted.json` fingerprint ledger as the
  GitHub path. `--target <url>` now recognizes `/merge_requests/<n>` URLs. Failure code
  is `mr_metadata_unavailable` when the remote is not GitLab or `glab` is unavailable.
  Suite: `tests/test_gitlab.py` (13 tests).

- `CR-PRF-001` now detects per-iteration queries in Go, Rust, and TypeScript as
  well as Python. Brace languages locate a loop header in the full file and bound
  its body with brace counting before treating a query call as N+1; in-memory
  lookups such as TypeScript `Array.find` and Python `dict.get` stay out. Each
  declared language ships a base/head binding plus a clean binding, so the
  `UNPORTED` ledger in `tests/test_language_coverage.py` is now empty.
- `CR-PRF-001` no longer treats `dict.get()` / `os.environ.get()` inside a loop as an
  N+1 query: only relation methods and `Model.objects.get()` fire. `CR-API-001` now
  skips signature changes in test modules. A live review of this repository dropped
  from 8 findings to 1 after the fix.
- Progressive-disclosure notes for Python, Go, and TypeScript ship under
  `references/languages/`, so reviewers have idiom and toolchain guidance beyond Rust.
- The verdict reason now names the cause the run recorded (missing reviewer
  coverage) instead of blaming a budget cap for every partial run.
- The chunk line reports measured reviewer coverage from finish rather than
  inferring it; `triage.json` records calls expected, returned, and chunks
  reviewed, and `manifest.json` records the redaction count.
- The security line prints the redactions the render actually performed.
- The detector corpus (25 checks, failing and passing fixtures) is now part of
  the unit suite, so a detector that stops firing fails CI; committed scratch
  gitlinks are untracked and `.scratch/` is ignored, with hygiene tests for both.

- `SKILL.md` rewritten as a tighter agent contract: North Star principles, an explicit
  evidence/scenario/impact finding template, verdict meanings, confidence bands, and a
  "when not to use" section. Frontmatter now declares the tool allowlist.
- Reviewer/verifier prompts (`scripts/prompts.py`) rebuilt: intent and diff are now fenced
  as separate untrusted blocks, detector candidates and tool evidence are passed in, and
  the reviewer is walked through a draft-then-disprove-then-rank procedure with
  calibration bands. Adds `build_verifier_prompt` for adversarial re-checks.
- Fixed a real false-negative in `CR-ERR-001` (`_det_err_001`): the catalog declares
  rust/python/typescript/go but the detector only matched Rust's `let _ =`. It now also
  detects Python's `_ = expr` and bare `except ...: pass`, Go's `_ = expr`,
  and TypeScript's `void f()` / empty `.catch(() => {})`. Patch suggestion
  is now gated to the Rust-shaped case so non-Rust hits don't get a no-op suggested fix.
- Added `tests/test_detectors.py`: runs the real detector over synthetic git diffs per
  language to prove a declared-language check actually fires (closing the gap that
  `--check` validates fixture metadata but never exercises detectors against non-primary
  language hunks).
- **Detector language coverage.** Six checks claimed languages their detectors could
  not read, so a non-Rust diff reported clean without ever being searched:
  `CR-ERR-001`, `CR-API-001`, `CR-TST-001`, `CR-MNT-001`, `CR-BND-001`, and `CR-CON-003`.
  Each is now ported. Per-language syntax moved into tables at the top of
  `scripts/detect.py` (`PUBLIC_FN`, `ANY_FN`, `BRANCH_COND`, `BLOCKING_CALLS`,
  `ASYNC_MARKER`, `OFF_BY_ONE`, `BOUND_GUARDS`) instead of Rust regexes inlined in
  detectors, and `CR-BND-001` now respects the language's own semantics: Rust ranges and
  Go slices panic past the end, while Python/TypeScript clamp a slice, so the defect
  there is the index form, not the slice form.
- `CR-MNT-001` also stopped reporting false positives: it compared the new branch
  condition as a substring against every earlier line, so `if b:` looked "already handled"
  by the signature `def f(a, b):`. It now compares conditions between branch statements.
- Test-path detection is one function (`common.is_test_path`). Four files carried near
  copies, none of which matched Python's `test_*.py` prefix, so pytest suites were
  invisible: `CR-TST-001` called them production code and `CR-TST-003` never fired.
- Fingerprints now anchor on the enclosing declaration in Python, Go, and TypeScript too;
  they previously fell back to `file-root`, so an unrelated inserted import changed a
  finding's identity and reopened a dismissed one.
- Suggested-fix patches are language-gated and never no-ops: a fixer that cannot express
  the change for the language at hand returns nothing rather than emitting Rust syntax.
- Added `tests/test_language_coverage.py`: 24 per-language bindings and 5 anti-bindings
  under `checks/fixtures/<id>/<lang>/{base,head}` are built into real repos and run
  through the actual detector. A check may keep a declared language only while it has a
  binding or a `UNPORTED` ledger entry, so claiming a language without porting it now
  fails CI. `CONTRIBUTING.md` and `AGENTS.md` rule 9 document the workflow.
- `CONTRIBUTING.md` corrected: step 5 previously promised a fixture regression that
  proves a failing fixture yields a finding. No such test existed; `--check` does not run
  detectors. The coverage suite above is what that promise now rests on.

- v1.0: TypeScript/Python/Go packs, GitLab MR targets, PR bot, pre-commit mode, 60+ checks, signed pack.
- v2.0: history reviewer, verified auto-fix, learned thresholds.

## 0.1.0 — 2026-11-20

Reference implementation (v0.1).

- Initial `SKILL.md` pipeline: gather, eligibility, triage, review, verify, score/report, with explain and audit modes.
- Schemas for config, checks, findings, reports, conventions, allowlists, language packs, and audit reports.
- Deterministic scripts: diff parsing, symbol anchors, conventions discovery, toolchain detection, tool normalization, fusion scoring, fingerprints, dedupe, report/SARIF rendering, GitHub posting, and audit hotspot ranking.
- 25 checks (`CR-COR`, `CR-BND`, `CR-CON`, `CR-RES`, `CR-ERR`, `CR-PRF`, `CR-API`, `CR-TST`, `CR-CMP`, `CR-MNT`) with failing/passing fixtures and golden findings.
- Rust language pack (`checks/languages/rust.yaml`, pack 1.0.0) with selector fixtures.
- Four v0.1 reviewers (`correctness`, `error_concurrency`, `test_adequacy`, `convention`) plus the verifier; `api_compat`, `docs`, and `history` prompts ship for v1.0 adoption.
- JSON, Markdown, and SARIF output; byte-stable golden report; exit codes 0–3.
- Injection fences, secret redaction, blocker posting checkpoint, and a read-only default execution policy.
- `--check` harness covering schemas, checks, fixtures, language packs, and prompts.

Check pack 1.0.0: 25 checks. No calibration has been run; every threshold remains a hypothesis until §12 evaluation.
