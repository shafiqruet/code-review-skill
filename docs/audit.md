# Audit mode

`audit` is an explicit second mode for "review this codebase". It is sampled by risk, verified like a diff finding, reported as High/Medium/Low with fixes and an improvement roadmap, and never gates CI.

```bash
python3 scripts/pipeline.py audit --root . --budget-files 120 --time 90m --format markdown

# Score candidate findings, filter by severity, and write the baseline after approval
python3 scripts/pipeline.py audit --root . --candidates candidates/ --min-severity minor --write-baseline
```

## Candidates

`audit` does not call a model itself. The agent loads `SKILL.md`, reviews the hotspot files, and writes verified candidates to a directory; pass that directory with `--candidates`. Without `--candidates`, the audit reports zero findings. Each candidate uses the finding contract with `scope: "repo"`, `location.side: "RIGHT"`, `location.commit_sha` set to `HEAD`, a byte-matching `code_quote`, and a confirmed `verifier`. Citations are validated against the repository, and mismatched quotes are dropped. Audit mode reports every verified finding above `--min-severity`; the diff-mode confidence floor is not applied, so verified findings without tool corroboration or history still appear.

## Contract

- **Opt-in only.** A PR review never expands into an audit.
- **Sampled, and says so.** Coverage is computed from the inventory: `reviewed_files ÷ source_files`, excluding generated, vendored, binary, and lockfile paths.
- **Same evidence bar.** Every finding passes verification and cites `file:line` with code read in the run. Pre-existing defects are in scope because the repository is the subject; the diff-scope rule is the only §3.2 rule that is relaxed.
- **Non-blocking.** Exit 0 on completion, 2 on failure. Audit findings never fail a build.
- **Baseline-aware.** A second audit reports new, existing, and fixed findings against `.code-review/audit-baseline.json`. The baseline is written only after a human approves the report (`--write-baseline`); CI reads it, never writes it.
- **No diff required.** The target is a commit, a branch tip, or a working tree; every finding carries `scope: repo`.

## Pipeline

1. **Inventory** — enumerate files, detect language by manifest/extension/shebang, exclude generated, vendored, binary, lockfile, and `node_modules`; measure LOC and approximate complexity.
2. **Tool sweep** — run detected linters, type checkers, and tests once under the execution policy; normalize diagnostics.
3. **Hotspot ranking** — deterministic: `0.30·churn + 0.25·complexity + 0.20·fan_in + 0.15·test_gap + 0.10·bug_history`, each normalized to `[0,1]` by the 95th percentile. Take the top `budget.max_audit_files`.
4. **Deep review** — reviewers run over whole files, not hunks; the trigger condition is "present in the file" rather than "introduced by the diff"; same catalog and caps.
5. **Verify** — the diff-scope step is replaced by "the defect exists at `head_sha` and its trigger is reachable from an entry point".
6. **Report** — group into High/Medium/Low, render `AUDIT_REPORT.md` and `audit-report.json`, update the baseline.
7. **Improve** — at most 8 suggestions, each tied to evidence, with impact, effort, and a first step.

## Hotspot example

A service file with churn 0.80, complexity 0.60, fan-in 0.40, test gap 1.00, and bug history 0.50 scores `0.24 + 0.15 + 0.08 + 0.15 + 0.05 = 0.67` and lands in the top decile.

## Severity and effort

High = blocker or major (confidence ≥ 0.80); Medium = major below that, or minor on a critical path; Low = minor. Nits excluded. Effort is `S` ≤ 30 minutes, `M` ≤ half a day, `L` > half a day.

## Display caps

10 High, 15 Medium, 20 Low in Markdown; overflow collapses to one line with ids. `audit-report.json` keeps every verified finding with `displayed: false` outside the cap. High findings never overflow. Improvement suggestions are capped at 8 and appear only in the roadmap, never in `findings[]`, so they cannot affect the verdict.

## Limits

Not a security audit, not exhaustive, not a rewrite plan, not a CI gate, and not a substitute for diff review. Absence of a finding is not evidence of absence.
