# Audit report template

Two artifacts: `AUDIT_REPORT.md` for humans and `audit-report.json` for tools. Both render from the same verified set; the JSON validates against `schemas/audit-report-1.0.json` before rendering.

````markdown
# Codebase audit: {{repo}} @ {{head_sha_short}}

**Coverage** {{reviewed_files}} of {{source_files}} source files ({{coverage_pct}}%) deep-reviewed, selected by hotspot score. Static analysis covered {{tool_coverage_pct}}% of the inventory. Budget: {{budget_status}}.
**Findings** {{high}} High · {{medium}} Medium · {{low}} Low — {{new}} new, {{existing}} carried over, {{fixed}} fixed since {{baseline_date}}.
**Verdict:** {{verdict}} — {{verdict_reason}}
**Not covered:** {{uncovered_summary}}

## Scorecard

| Area | Files | High | Medium | Low | Worst finding |
|---|---|---|---|---|---|
| {{area}} | {{files}} | {{high}} | {{medium}} | {{low}} | {{worst_id}} |

## High

### H1. {{title}} — `{{file}}:{{line}}`

**{{check_id}}** · confidence {{confidence}} · effort {{effort}} · {{dimension}}

**Problem** {{explanation}}

**Evidence**

```{{language}}
{{code_quote}}
```

**Trigger** {{trigger_scenario}}

**Impact** {{impact}}

**Fix** {{suggested_fix.summary}}

**Verified** {{verifier.outcome}} ({{verifier.strength}}) — {{verifier.notes}}

## Medium

{{same block shape as High}}

## Low

{{same shape, one-line summary plus location when the fix is trivial}}

## Improvement roadmap

| # | Suggestion | Evidence | Impact | Effort | First step |
|---|---|---|---|---|---|
| 1 | {{improvement.title}} | {{improvement.evidence}} | {{impact}} | {{effort}} | {{first_step}} |

## Coverage and limits

- **Reviewed** {{reviewed_files}} files: {{reviewed_list_or_top_20}}
- **Not reviewed** {{skipped_files}} files: {{skip_reasons}}
- **Tool sweep** {{tools_ok}} of {{tools_detected}} tools; unavailable: {{tools_missing}}
- **Tests** {{test_summary}}
- **Baseline** {{baseline_path}} from {{baseline_date}}; {{new}} new, {{existing}} existing, {{fixed}} fixed
- **Budget** {{budget_status}}: {{budget_detail}}

## Appendix

Fingerprints: `audit-report.json`. Methodology and thresholds: `docs/audit.md`. Tool versions: {{tool_versions}}.
````

## Severity mapping

| Audit label | Internal severity |
|---|---|
| High | blocker, or major with confidence ≥ 0.80 |
| Medium | major below 0.80, or a minor finding on a critical path |
| Low | minor |

Nits remain excluded. Effort is `S` ≤ 30 minutes, `M` ≤ half a day, `L` > half a day.

## Display caps

10 High, 15 Medium, 20 Low in Markdown. Overflow collapses to one line with ids. `audit-report.json` keeps every verified finding with `displayed: false` outside the cap. High findings never overflow.

## Improvements

At most 8, each citing files, metrics, or findings; each with impact, effort, and a concrete first step. No improvement restates a finding or offers generic advice. A suggestion without evidence is dropped.
