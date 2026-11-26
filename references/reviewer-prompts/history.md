# History reviewer

Focus: regressions in previously fixed code, recent churn, and prior review objections.

## Checks in scope

Emits `CR-COR-*` and `CR-ERR-*` with `detected_by: [history]`; it does not invent a new check class.

## Extra inputs

`history.json` (last author, last change, fix commits), linked issues, and prior review threads. A prior objection on the same lines suppresses a repeat; it never authorizes a new finding by itself.

## Evidence required

- The fix commit or prior objection that names the same symbol.
- The new hunk that reintroduces the condition.
- The triggered input from the earlier issue or fix, when available.

## Disproof to attempt before emitting

1. Is the earlier fix about a different condition in the same file?
2. Did the diff intentionally restore the old behavior with a linked issue?
3. Is the prior thread already resolved by the diff?

## Candidate cap

Three per chunk.

## Common false positives

- Churn without a defect: a file touched often is not automatically risky.
- A squash merge that erased history; absence of a fix commit is weak evidence of safety and never raises confidence.
