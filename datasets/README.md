# Datasets

Evaluation data is not shipped in v0.1. This directory records provenance and the label format when the §12 harness runs.

## Sources

| Source | Construction | Strength | Known weakness |
|---|---|---|---|
| Team merged PRs | 200–400 merged PRs with review threads; a thread is a true positive when the author pushed a fix or confirmed the defect | Real code, conventions, and review culture | Survivorship; polite dismissals are label noise |
| SZZ-derived | Apply SZZ over 12 months; the introducing commit is the diff under test | Real defects with later fixes | SZZ variants disagree; require a test in the fix and hand-adjudicate 10% |
| CodeReviewer | Public PR-comment pairs naming a file and defect class | Volume, multilingual | Style-heavy, weakly labeled |
| SWE-bench-derived | Issue + gold patch converted to (diff, failing-before/passing-after test) | Objective oracle | Python-only, issue-driven |
| Defects4J / BugsInPy | Curated Java/Python defects with tests | Objective oracle | Older code, corpus bias |

## Label format

`datasets/labeled/*.jsonl`:

```json
{"finding_id": "F-...", "check_id": "CR-COR-001", "diff_ref": "repo@sha", "label": "accept", "labeler": "eng-1", "adjudicated": false, "notes": "fix pushed"}
```

Labels are `accept`, `reject`, or `abstain`. Disagreements are adjudicated by a third engineer and the adjudication is the gold label. The labeler sees the finding and the code, never the confidence score or the check id.

## Misses

`datasets/misses.jsonl` records false negatives from evaluation runs:

```json
{"run_id": "...", "check_id": "CR-COR-001", "file": "src/state.rs", "escaped_defect_ref": "issue#42", "detected_at": "2026-01-01T00:00:00Z", "notes": "human caught the panic first"}
```

Miss records are the only feedback path that increases recall. They are written by the evaluation harness, not by an interactive run.

## Privacy

Labeled data is redacted: no credentials, customer names, ticket text, or proprietary code. `PROVENANCE.md` in each fixture directory records `synthetic`, `derived`, or `upstream`; a derived fixture names its license.
