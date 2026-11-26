# Agent-verifiable criteria

Separate the desired outcome from the evidence that proves it. `Tests pass` alone is not enough.

## Frontend

- Name the route, viewport or device class when relevant, starting state, and user flow.
- Capture a screenshot of the required final state.
- Check the browser console for new errors and the relevant network requests for failures.
- Define the exact visible pass condition.

Example: Open `/imports/42`, complete the mapped-field flow at desktop width, capture the success state, and retain console logs. Pass when the success summary shows the expected counts and no new console errors occur during the flow.

## API or integration

- Name the request, fixture or input, environment, expected status, and response shape.
- Verify the persisted or downstream effect rather than only the HTTP response.
- Retain a redacted request/response or command output.

Example: Submit the sample payload to the staging endpoint, then query the imported record through the API. Pass when the response schema matches, the mapped values are persisted, and no duplicate record is created.

## Import or migration

- Define expected counts or representative records.
- Cover invalid data behavior.
- Verify idempotence or document why reruns are not allowed.
- Retain the command output and a post-run query or report.

## Bug fix

- Reproduce the defect before the fix.
- Add a regression test that fails before and passes after.
- Repeat the user-visible or API reproduction after the fix.

## Backend or CLI

- Name the exact command and fixture.
- Define exit code, stdout or structured output, and resulting state.
- Cover one meaningful failure path.

## Documentation or research

- Name the artifact and required questions or sections.
- Run link, lint, render, or example checks when available.
- Require cited evidence and an explicit recommendation for research work.

## Milestone or multi-issue outcome

- Verify each child issue independently against its own criteria.
- Add at least one integrated check that crosses issue boundaries.
- Name the environment, representative flow or data, evidence to retain, and overall pass condition.
- Do not treat every child issue being closed as proof that the combined outcome works.

## Human-only fallback

Use only when automation cannot reasonably observe the result. State:

- Why agent verification is not possible.
- Who must verify it.
- The exact steps and expected result.
- What evidence records the approval.
