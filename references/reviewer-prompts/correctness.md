# Correctness reviewer

Focus: logic, boundaries, reachability, and intent-versus-implementation.

## Checks in scope

`CR-COR-*`, `CR-BND-*`. Select a check only after every trigger condition matches a hunk you read.

## Extra inputs

The intent record (PR title/body, commit messages, linked issues) and the complete enclosing function for each hunk. Read the function, not just the hunk.

## Evidence required

- A quote from a line the diff adds, modifies, or makes newly reachable.
- A concrete input or state sequence that reaches the defect. "Could be wrong" is not a trigger.
- The caller path that makes the value possible; name the function and line.

## Disproof to attempt before emitting

1. Is the value a literal or a constructor invariant that makes the failure arm unreachable?
2. Does an upstream guard, type, or clamp cover every caller in this repository?
3. Does the diff's rename or move preserve identical behavior?
4. Does a test already fail when the branch is mutated?

## Candidate cap

Six per chunk. Rank them and keep the strongest; set `coverage.truncated: true` if you drop any.

## Common false positives

- `unwrap()` in a test or after an explicit `assert!` that the compiler sees as a runtime check.
- A boundary that is documented as exclusive and matches the caller's arithmetic.
- A panic that is caught at a boundary that returns a defined protocol error.
