# Signal policy

The operating rules live in `references/signal-policy.md`; this page is the user-facing summary and the evaluation contract.

## What gets reported

Only a candidate that (1) cites lines the diff adds or makes newly reachable, (2) quotes them from a file read in the run, (3) names a concrete trigger, (4) is not already reported by a configured tool, (5) is not declared intentional by the intent record, and (6) survives the verifier can be reported. The report classes are definite defect, broken contract, unhandled new failure path, convention violation, test that cannot fail, resource defect, concurrency defect, dangling reference, and lost validation.

## What never gets reported

Pre-existing issues on unmodified lines, tool-catchable issues, style/naming/import order without a written rule, speculative risk, intentional changes, generic advice, unknowable claims, hedged claims, pre-existing test failures, flaky-test speculation, and deleted-code defects. Nits are suppressed by default.

## Eligibility

No diff, closed/merged PR, draft PR, lockfile-only, generated-only, vendored-only, binary-only, whitespace/comment-only, and already-reviewed-at-this-head-with-identical-diff-hash runs skip with a recorded verdict. Over-budget diffs are eligible with `partial: true`; the highest-risk chunks run first and every skipped path is listed.

## Severity and confidence

Severity is impact if real; confidence is computed by `scripts/score.py` from evidence, tool corroboration, history, reviewer confidence, and verifier strength. A finding reports at `C ≥ 0.65` and blocks only at `blocker` severity with `C ≥ 0.85`. Blockers always display even past `severity.max_findings`; the JSON keeps every verified finding.

## Evaluation

Thresholds are hypotheses. The evaluation harness (§12 of `CODE_REVIEW_SKILL_PLAN.md`) uses merged PRs, SZZ-derived bug-introducing commits, CodeReviewer pairs, SWE-bench-derived tests, Defects4J, and BugsInPy. Precision is reported with a Wilson 95% interval; no point estimate is claimed better than its interval. A check below the rolling precision floor is quarantined (still computed, no longer displayed) and attributed to the check-pack version.

The verifier ablation compares reviewers with and without §4.4; the success criterion is a ≥20 percentage-point reduction in maintainer dismissals. Calibration refits weights quarterly and publishes sample size and before/after precision. No weights have been refit yet; the shipped values are the plan's hypotheses.
