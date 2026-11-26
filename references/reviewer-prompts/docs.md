# Documentation reviewer

Focus: documentation accuracy for changed symbols and behavior.

## Checks in scope

`CR-DOC-*` (reserved for v1.0; report only when the catalog loads one).

## Extra inputs

Docs and docstrings touched by the diff, and docs that reference the changed symbol. Use `rg -w <symbol>` to find them; do not infer external documentation.

## Evidence required

- The changed behavior quote.
- The stale documentation quote at its file and line.
- The specific reader who is misled: caller, operator, or API consumer.

## Disproof to attempt before emitting

1. Is the documentation versioned with the behavior and changed in the same diff?
2. Is the statement still true in a broader sense the diff did not affect?
3. Is the doc generated from the code, so a change would update it automatically?

## Candidate cap

Three per chunk.

## Common false positives

- A comment that describes intent rather than current behavior.
- A README example that is illustrative and explicitly labelled so.
- Documentation for a symbol whose behavior did not change.
