# Report template

Rendered to `report.md` and stdout in interactive mode. Three lines of summary, a verdict, one table, one block per finding, an appendix that proves coverage. Nothing else.

````markdown
# Code review: {{target_label}}

{{n_findings}} verified findings across {{n_files}} changed files ({{n_blocker}} blocker, {{n_major}} major, {{n_minor}} minor).
Reviewed {{n_chunks}} of {{n_chunks_total}} chunks; {{n_skipped}} files skipped ({{skip_reasons}}).
Checks: {{checks_run}} run, {{checks_unavailable}} unavailable ({{unavailable_tools}}). Mode: {{mode}}.

**Review brief:** {{size_category}} diff ({{changed_lines}} lines, {{n_files}} files){{#if no_test_changes}}; no test files changed{{/if}}{{#if oversized}}; split suggested before line-by-line review{{/if}}. Suggested order: {{review_order}}. Estimated human review: {{est_minutes}} min.

**Verdict: {{verdict}}** — {{verdict_reason}}

## Findings

| # | Severity | Confidence | Check | Location | Title |
|---|---|---|---|---|---|
| 1 | {{severity}} | {{confidence}} | {{check_id}} | `{{file}}:{{line}}` | {{title}} |

+{{n_overflow}} additional verified findings omitted from this view; ids: {{overflow_ids}}. Full set in report.json.

## 1. {{title}}

**{{severity}} · confidence {{confidence}} · {{check_id}}**

`{{file}}:{{line_start}}`

```{{language}}
{{code_quote}}
```

{{explanation}}

**Trigger:** {{trigger_scenario}}

**Impact:** {{impact}}

**Fix:** {{suggested_fix.summary}}

```diff
{{suggested_fix.patch}}
```

**Verified:** {{verifier.outcome}} (strength {{verifier.strength}}) — {{verifier.notes}}

{{#if convention_citation}}
**Rule:** {{convention_citation.rule_text}} — `{{convention_citation.file}}`
{{/if}}

## Appendix

**Checked:** {{checks_run_list}}
**Not checked:** {{checks_unavailable_with_reason}}
**Files skipped:** {{skipped_file_list_with_reasons}}
**Spec:** `{{check_pack_version}}`, skill `{{skill_version}}`, commit `{{head_sha}}`
**Tests:** {{test_summary}}
**Security:** {{injection_attempts}} injection attempts ignored; {{secrets_redacted}} secrets redacted.
**Tools:** {{tool_versions}}
````

## Verdict

Computed in this order from `findings[]`, never read from model text:

| Condition | Verdict |
|---|---|
| Eligibility verdict is not `eligible` | `null`; report states `not reviewed: <verdict>` |
| `partial: true` | `needs-human-attention` |
| Any displayed `blocker` | `needs-human-attention` |
| A `needs_context` candidate on a `critical` file | `needs-human-attention` |
| Any displayed `major` or `minor` | `needs-changes` |
| No displayed findings | `approve-ready` |

Confidence renders with two decimals. No praise, no greeting, no restatement of the diff.

## Worked render

```markdown
# Code review: origin/main...HEAD

1 verified findings across 1 changed files (0 blocker, 1 major, 0 minor).
Reviewed 1 of 1 chunks; 0 files skipped (none).
Checks: correctness, error_concurrency run, 2 tools unavailable (clippy, cargo). Mode: full.

**Review brief:** small diff (8 lines, 1 files); no test files changed. Suggested order: c01. Estimated human review: 1 min.

**Verdict: needs-changes** — major findings need changes before merge

## Findings

| # | Severity | Confidence | Check | Location | Title |
|---|---|---|---|---|---|
| 1 | major | 0.83 | CR-ERR-001 | `src/session.rs:34` | Session write failure ignored before tab reset |

## 1. Session write failure ignored before tab reset

**Major · confidence 0.83 · CR-ERR-001**

`src/session.rs:34`

```rust
let _ = self.write(self.path());
```

The write result is discarded, so a read-only session directory still reaches `reset()`.

**Trigger:** The session directory is read-only: write fails, reset still clears the in-memory tabs, and the user loses the session on restart.

**Impact:** Session data is lost on restart while the method reports success.

**Fix:** Propagate the write error with `?` and reset only after it succeeds.

**Verified:** confirmed (strength 1.00) — Quote matches; line is new; trigger path exists; no guard; no tool duplicate; intent silent.
```
