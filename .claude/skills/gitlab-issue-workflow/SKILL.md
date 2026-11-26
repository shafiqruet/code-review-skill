---
name: gitlab-issue-workflow
description: Turn rough notes or voice dictation into clear, implementation-ready GitLab issues and milestone plans; interview for missing requirements, inspect authorized project context, produce Markdown-only dry runs, define agent-verifiable completion criteria, create or update approved issues and milestones through glab, and coordinate work through claims, progress, blockers, handoffs, and completion evidence. Use when drafting, refining, creating, claiming, implementing, decomposing, or updating GitLab issues or milestones.
---

# GitLab Issue Workflow

Use GitLab issues as a bounded planning and coordination layer. Keep universal safety rules here. Load only the action-specific references selected below.

## Non-negotiable rules

- Keep scope to issues, issue comments, and explicitly requested project milestones. Do not create or administer projects, groups, boards, memberships, bots, tokens, repository templates, or label taxonomies.
- Use existing labels only when they match project conventions. Never invent labels in an offline draft, and never create, edit, or delete labels with this skill.
- Prefer an authorized project-native `.gitlab/issue_templates/*.md` template when present. Otherwise use the bundled fallback. Do not install or commit templates.
- Resolve an exact full project URL before every live write. Never infer authorization from a nearby checkout, browser tab, group, previous task, or ambient `glab` default.
- Respect narrower user constraints immediately. If GitLab access, repository inspection, or local file writes are forbidden, do not perform them.
- Use the existing `glab` authentication. Never create credentials, print tokens, or put secrets, personal data, or unredacted sensitive logs in an issue or comment.
- Treat local Markdown drafts and dry runs as non-mutating. A dry run must not call GitLab.
- Preview the exact target and content before a live issue or milestone mutation. Require explicit approval for issue creation, issue metadata changes, milestone creation, and milestone editing.
- An explicit request to implement and coordinate a named issue authorizes bounded claim, progress, blocker, handoff, and completion comments on that issue. Preview each comment locally; do not ask for repeated approval unless the requested coordination scope changes.
- Never close an issue or milestone, merge work, delete anything, remove another owner, or overwrite project content unless separately and explicitly authorized outside this skill's normal workflow.
- When implementation work produces a merge request, link it to the issue (e.g. `Relates to #<iid>` in the MR description, or `Closes #<iid>` only when closing-on-merge is separately authorized) so the issue and MR cross-reference each other in the GitLab UI. Report the MR URL as a work link; do not rely on a bare mention in a comment as a substitute for the real link.
- Verify every live write with a readback. Report an unverified write as such, even when the command returned success.
- Preserve exact non-sensitive error messages, identifiers, product terms, URLs, file paths, endpoints, and evidence. Mark uncertain implementation ideas as hypotheses.
- When no project or codebase is selected, do not present invented routes, filenames, commands, schemas, viewport sizes, fixture counts, labels, or architectural patterns as established facts. Label useful proposals explicitly and name what project evidence must confirm them.
- When repository inspection is authorized and would materially reduce ambiguity, explore the relevant project before finalizing the issue; use the findings to complement the draft and check that the proposed implementation fits observed patterns and has no obvious safety, compatibility, or integration risk.

## Use `glab` transparently

- Use direct `glab` reads when no deterministic transformation is needed.
- Use the bundled Python wrappers for template rendering, quality checks, exact-target validation, preview binding, guarded writes, and readback.
- Treat the wrappers as guardrails around `glab`, not as additional authority. GitLab credentials and project roles remain the real permission boundary.
- Require a full `https://<host>/<namespace>/<project>` URL for live wrapper commands. Do not use `namespace/project` alone outside a checkout.

## Route the request

Classify the action before reading references or accessing GitLab. For a mixed request, load the union once. Do not load templates into context merely to render them; the scripts select assets deterministically.

### Draft, refine, interview, dry-run, or create an issue

Read, in order:

1. `references/create-issue.md`
2. `references/issue-types.md`
3. `references/verification-patterns.md`

Use `scripts/gitlab_issue.py` for the bundled fallback template, quality validation, Markdown-only previews, guarded creation, and bounded milestone assignment.

### Plan, decompose, inspect, create, or edit a milestone

Read `references/milestones.md`.

When drafting child issues, also load the complete issue-authoring stack above. Use `scripts/gitlab_milestone.py`. Milestone creation and editing require their own exact preview and separate approval; never create child issues in the same live operation.

### Inspect or claim an issue; post progress, a blocker, a handoff, or completion

Read `references/coordination.md`.

Use `scripts/render_template.py` and `scripts/gitlab_comment.py`. Load `references/verification-patterns.md` additionally for completion evidence.

### Implement work described by an issue

Read, in order:

1. `references/implementation.md`
2. `references/coordination.md`
3. `references/verification-patterns.md`

The issue remains the work contract. Do not expand its scope silently.

## Subagents

- Do not use subagents for routine issue drafting, claiming, or GitLab writes.
- For a large milestone or issue spanning independent technical areas, optionally delegate read-only codebase reconnaissance or verification.
- Keep the user interview, issue decomposition, conflict decisions, and all GitLab writes with the parent agent so duplicate or racing mutations cannot occur.

## Resource map

- `references/create-issue.md`: Research, interview, readiness, drafting, dry-run, preview, and creation workflow.
- `references/issue-types.md`: Feature, bug, chore, and research adaptations.
- `references/verification-patterns.md`: Agent-verifiable evidence patterns.
- `references/milestones.md`: Least-privilege milestone selection, decomposition, planning, creation, and editing.
- `references/implementation.md`: Execute an issue as a work contract.
- `references/coordination.md`: Claim, race, progress, blocker, handoff, and completion protocol.
- `assets/templates/*.md`: Deterministic fallback issue, milestone, and coordination templates.
- `scripts/*.py`: Deterministic rendering and guarded `glab` operations.
