# Implement work from an issue

Use the issue as the work contract, not as a loose suggestion.

## 1. Refresh and check readiness

Read the current issue description, acceptance criteria, assignees, active claims, recent comments, linked work, dependencies, blockers, project instructions, and current upstream state.

Before implementation, confirm:

- The outcome and scope are actionable.
- No conflicting active claim exists.
- Blocking decisions are resolved.
- Verification criteria are feasible in the available environment.
- Required access, fixtures, services, and data exist.

If implementation would require changing the issue contract, explain the evidence and request the decision. Do not expand scope silently.

## 2. Claim and plan

Follow `references/coordination.md`. Keep the plan small and tied to acceptance criteria. Name the first observable checkpoint and branch or worktree when created.

## 3. Implement against evidence

- Inspect established patterns before choosing an approach.
- Keep changes scoped to the issue.
- Add or update the tests named by the issue.
- Preserve evidence as work progresses instead of reconstructing it at the end.
- Post only meaningful checkpoints.

## 4. Verify the definition of done

Map each acceptance criterion to evidence using `references/verification-patterns.md`.

Verify, as applicable:

- Targeted and regression tests.
- Lint, typecheck, build, migration, or API checks.
- Frontend route, screenshot, console, and network state.
- Persisted or downstream integration effects.
- Required documentation, operational result, or research artifact.

Do not report completion when only code or prose was produced. If the verification environment is unavailable, report the exact evidence gap instead of claiming success.

## 5. Complete or hand off

Follow `references/coordination.md` and use the matching deterministic template. Include exact evidence, relevant work links, residual risks, and follow-up. If the work produced a merge request, link it to the issue (e.g. `Relates to #<iid>` in the MR description) before reporting completion, and report the MR URL as a work link. Do not close the issue or merge the work unless separately authorized.
