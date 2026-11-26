# Issue type adaptations

Use one canonical issue structure. Add only the type-specific information that improves implementation or verification.

## Feature

Capture:

- Primary user or stakeholder and value.
- Current and desired user flow.
- UI or design decisions that materially affect behavior.
- Rollout, migration, analytics, permissions, and compatibility needs.

Ask when missing:

- Who will use this first?
- What is the smallest complete flow?
- What existing experience should it match?
- What is explicitly outside this iteration?

## Bug

Capture:

- Observed and expected behavior.
- Exact reproduction steps.
- Environment, version, frequency, and impact.
- Logs, screenshots, failing requests, or sample data.
- Regression protection.

Prefer an agent-verifiable criterion where the failure reproduces before the fix and no longer reproduces afterward. Require a regression test when practical.

## Chore

Capture:

- Why the maintenance matters now.
- Current and target state.
- Compatibility and operational constraints.
- Migration, rollout, and backout needs.
- Evidence that obsolete configuration or code is no longer used.

Do not disguise a large product change as a chore.

## Research

Capture:

- The decision the research must unlock.
- Research questions or hypotheses.
- Required sources, experiments, or comparison method.
- The inspectable deliverable.
- Stop condition and recommendation format.

Treat a research issue as done when the named artifact answers the questions with evidence and recommends a decision, not when code is shipped.
