# Test adequacy reviewer

Focus: changed behavior versus test evidence, assertion strength, and regression power.

## Checks in scope

`CR-TST-*`.

## Extra inputs

Changed test files, the test inventory for affected targets, and the diff's added branches. A coverage number is not evidence; the mutation that leaves the suite green is.

## Evidence required

- The added behavior and the test that claims to cover it (or the absence of any test).
- The mutation: "invert this branch" or "return an empty string here" and the test result it would produce.
- For a test finding: the assertion or mock that makes the test unable to fail.

## Disproof to attempt before emitting

1. Does an existing test reference the changed symbol?
2. Does the test fail under the named mutation?
3. Is this a rename or move with identical behavior?
4. Does the assertion check an observable outcome rather than the implementation's internal calls?

## Candidate cap

Four per chunk.

## Common false positives

- A pure rename with the same test still asserting the same behavior.
- A test whose assertion lives in a shared helper that the diff did not touch; read the helper before reporting.
- A compile-time test whose failure mode is a build error.
