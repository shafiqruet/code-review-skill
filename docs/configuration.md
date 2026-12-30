# Configuration reference

The config is `.code-review.yaml` at the repository root, or a path passed with `--config`. Discovery order: `--config` → `.code-review.yaml` → built-in defaults. Unknown keys are a hard error. Schema: `schemas/config-1.0.json`.

```yaml
version: 1

target:
  kind: branch            # branch | commit_range | staged | pr | mr
  base: origin/main
  head: HEAD
  commit_range: a1b2c3d..HEAD
  pr: 412
  mr: 87
  path_filters: ["src/", "!src/generated/"]
  linked_issues: [123]

reviewers:
  enabled: [correctness, error_concurrency, test_adequacy, convention]
  verifier:
    enabled: true
    max_disproof_attempts: 3

risk:
  use_codeowners: true
  overrides:
    - path_glob: "src/desktop/**"
      tier: high

checks:
  disabled: [CR-PRF-001]
  custom_paths: ["checks/"]

state:
  path: .code-review/state.json
  reuse_existing: true

budget:
  max_reviewer_calls: 60
  max_total_input_tokens: 600000
  max_wall_clock_seconds: 1800
  max_audit_files: 120
  max_audit_minutes: 90

severity:
  report_at: minor        # blocker | major | minor | nit
  block_at: blocker       # blocker | major
  confidence:
    report_at: 0.65
    block_at: 0.85
  max_findings: 12

scope:
  max_files: 200
  max_changed_lines: 5000
  max_diff_bytes: 1500000
  skip_generated: true
  skip_vendored: true
  skip_lockfiles: true

tooling:
  detect: auto
  commands:
    format_check: null
    lint: null
    typecheck: null
    test: null
  timeout_seconds: 900
  execute_project_code: false

advanced:                    # v1.5 Advanced Analysis Tier (plan §18); contract only today
  enabled: auto              # off = byte-identical to the v0.1 pipeline
  max_total_input_tokens: 1500000
  impact: {mode: auto, max_hops: 2, max_nodes: 200, lsp_warmup_seconds: 20}
  dataflow: {mode: auto}
  mutation: {mode: auto, max_mutants: 150, max_minutes: 20}
  unsafe: {mode: auto, safety_min_chars: 40}
  api_surface: {mode: auto}
  architecture: {mode: auto, max_new_transitive: 25,
                 allowed_licenses: [Apache-2.0, MIT, BSD-2-Clause, BSD-3-Clause, ISC, MPL-2.0]}
  intent: {mode: auto, max_promises: 8}
  ensemble: {mode: auto, k: 3, near_block_band: 0.05}
  re_review: {mode: auto}
  context: {mode: auto, call_site_window_lines: 12}

conventions:
  files: [CLAUDE.md, AGENTS.md, CONTRIBUTING.md, ".claude/rules/*.md"]
  precedence: [CLAUDE.md, AGENTS.md, CONTRIBUTING.md, ".claude/rules/*.md"]
  codeowners: [CODEOWNERS, .github/CODEOWNERS, docs/CODEOWNERS]
  quote_rule: true

suppression:
  inline_marker: "code-review: ignore"
  allowlist_file: .code-review-allowlist.yaml
  max_allowlist_entries: 200

focus: []                 # narrows reviewers; never widens scope

output:
  formats: [json, markdown]  # add sarif for code scanning
  dir: .code-review/runs
  post_comment: false
```

## Advanced tier (v1.5, specified)

The `advanced` block is the config contract for the Advanced Analysis Tier
(plan §18): blast-radius impact analysis, Semgrep taint review, diff-scoped
mutation gaps, `unsafe`/lock-order auditing, public API surface diffing,
dependency and layering impact, intent traceability, ensemble verification of
near-blocker candidates, push-aware re-review, and context engineering. Keys
validate today; **no layer executes until v1.5 ships**, and every layer is
probe-and-degrade: a missing tool lowers stated coverage and never blocks a
review. A layer accepts a bare mode (`off | auto | on`) or a mapping of
`mode` plus its knobs. `mutation` additionally requires
`tooling.execute_project_code` and an OS sandbox; without both it is off,
never degraded. Set `advanced.enabled: off` to guarantee byte-identical v0.1
output.

## Target forms

| CLI | Config |
|---|---|
| `review --pr 412`, `review --target 412`, or a PR URL | `target.kind: pr`, `target.pr` |
| `review --base origin/main --head HEAD` | `target.kind: branch` |
| `review --commit-range a1b2c3d..HEAD` or `review --target a1b2c3d..HEAD` | `target.kind: commit_range` |
| `review --staged` | `target.kind: staged` |
| `review --mr 87` or an MR URL | `target.kind: mr`, `target.mr` |

A `branch` target requires a clean working tree; pass `--allow-dirty` to review the dirty tree and record `dirty_tree: true`. A `staged` target inverts the requirement: the index is the only delta.

## Allowlist

`.code-review-allowlist.yaml`, same directory as the config. Every entry needs a `reason`; an optional `expires` date makes suppressions decay. A missing reason or an expired date invalidates the entry and records `suppression_invalid`. Over 200 entries fails the run. A suppression hides a finding from posting, never from `report.json`; blockers are never hidden.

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

Inline suppression uses the marker on the line or the line above: `// code-review: ignore CR-CMP-001 reason: GTK callback cannot propagate Result`.

## Modes

`full` (default), `explain` (full run plus `dropped.jsonl`), and `audit`. `--dry-run` writes artifacts and prints the posting payload without sending it. `--auto-verify` runs the structural verifier for pending candidates without executing code.

## State and artifacts

All writes stay under `output.dir` (default `.code-review/`). `state.json` maps fingerprint to the last outcome (`confirmed`, `fixed`, `dismissed`) and records completed runs; deleting `.code-review/` is a safe reset. Runs are pruned after 30 days when `state.reuse_existing` is on. Concurrent runs serialize on an advisory lock over `state.path`; a second run waits 10 seconds, then exits 2 naming the holding PID and run id.
