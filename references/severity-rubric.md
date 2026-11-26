# Severity rubric

Severity is impact if the finding is real, independent of confidence. The check's `default_severity` is the floor; the reviewer states one adjustment with a reason and `score.py` clamps it.

| Severity | Definition | Examples |
|---|---|---|
| Blocker | Data loss, corruption, an authz or trust-boundary break, or every consumer of a public contract breaks | Session is cleared after a failed write; `close_tab` gains a required parameter with no migration |
| Major | Wrong behavior on a reachable path, or a resource/performance defect with measurable cost, or a failure path that hides failure | `activate_tab` panics for a closed tab; one request causes 201 queries |
| Minor | Degrades maintainability or test safety without changing current behavior, or breaks a written rule | New branch with no test that fails when mutated; `unwrap()` where the conventions file bans it |
| Nit | Preference with no behavioral cost and no written rule | Import order; local variable naming |

## Adjustment rules, applied in order

1. Data loss, corruption, or authz bypass → at least `major`.
2. Unreachable, test-only, or comment-only code → cap at `minor`.
3. Missing test or stale docstring for changed behavior → cap at `minor`.
4. Supported only by a written rule whose behavior is unchanged → `minor`, unless the rule marks the case blocking.

## Gates

| Condition | Result |
|---|---|
| `C ≥ 0.85` and severity `blocker` | Blocking; human checkpoint before posting |
| `0.65 ≤ C < 0.85` | Reported, non-blocking |
| `C < 0.65` | Dropped, `below_threshold` |
| Any `nit` | Dropped, `nit_suppressed` |
| Verifier `needs_context` | Not a finding; appendix question only |

Nits are never reported by default. `severity.report_at: minor` ships as the default.

## Confidence is computed

```text
C_raw = 0.35·E + 0.30·T + 0.10·H + 0.25·L
C     = clamp01(ρ · C_raw)
```

`E` sums quote match 0.40, trigger 0.25, enclosing context 0.15, mechanism 0.20. `T` is tool corroboration (1.00 same line, 0.60 context, 0.00 none). `H` is history (1.00 recent fix, 0.50 older fix, 0.00 none). `L` is reviewer confidence capped by the dimension ceiling and 0.60 in degraded mode. `ρ` is verifier strength. The model never sets the reported number.

## Dimensions and ceilings

Correctness 0.90, error handling 0.90, concurrency 0.80, resources 0.85, performance 0.60, API 0.85, tests 0.85, maintainability 0.60, documentation 0.60, convention 0.95, security smell 0.75.
