# Issue coordination protocol

Use comments as the portable, auditable agent-claim mechanism. Treat assignees and existing workflow labels as optional project conventions, not as universal requirements.

## Read-only inspection

When the user supplies an issue snapshot or forbids GitLab access, inspect the supplied state and respond inline. Do not authenticate, render files, or post comments unless requested and authorized.

## Claim

Before claiming:

1. Refresh the exact issue, assignees, recent comments, and linked work.
2. Find `agent-claim` markers and determine whether an active claim already exists.
3. Treat the GitLab note ID and `created_at` as authoritative ordering. Do not use agent-supplied timestamps to win a race.
4. A claim is active until its `expires_at` time, a matching release or transfer marker, or completion. A merely stale-looking update is not proof of release.
5. Do not claim when another active claim exists. Ask for or wait for a release when ownership is ambiguous.
6. Render `assets/templates/claim.md`, preview the exact target and body, then post it.
7. Re-read comments immediately. The earliest still-active valid claim wins; a later claimant must post a release and stop.

If agents share one GitLab account, assignment does not distinguish them. The claim ID and GitLab note ordering do. Assign the current user only when the project convention or explicit task requires it.

## Labels and assignment

- Never create or redesign labels.
- Apply or transition an existing workflow label only when the project already uses it and the authorized task includes that issue metadata change.
- Never use labels for agent identity.
- Never remove another owner's assignment.
- A claim comment alone is valid when assignment or labels would require broader access.

## Progress

Post only after a meaningful checkpoint, not after every command. Include completed work, retained evidence, and the next observable checkpoint. Keep the claim marker active.

## Blocker

Name the blocker, evidence, attempts, exact decision or access needed, and required owner. Retain the claim unless handing off. Do not report difficult, slow, or uncertain work as blocked while meaningful progress remains possible.

## Handoff or release

Explain current state, completed work, remaining work, work links, verification evidence, and whether the claim is transferred or released. Post the matching terminal marker. Never remove another owner's assignment.

## Completion

Map every acceptance criterion to evidence. Include the relevant artifact, merge request, commit, report, or other work link when one exists; do not require code links for research, operational, or documentation issues. When a merge request exists, link it to the issue (e.g. `Relates to #<iid>` in the MR description, not just a URL pasted in a comment) so GitLab shows the cross-reference from both sides. Include tests or quality checks, residual risks, and follow-up.

Completion evidence does not itself authorize closing the issue or merging work.

## Subagents and writes

The parent agent owns claim decisions and all GitLab writes. Subagents may perform independent read-only scouting or verification, but must not post competing claims or status comments.

## Deterministic render, preview, and post

Render a bundled status template:

```bash
python3 scripts/render_template.py \
  --template <claim|progress|blocked|handoff|completion> \
  --output <comment-body.md> \
  --field key=value
```

Create a no-write preview bound to the exact project and issue:

```bash
python3 scripts/gitlab_comment.py preview \
  --repo <full-project-url> \
  --issue <iid> \
  --body-file <comment-body.md> \
  --output <comment-preview.md>
```

Within an explicitly authorized issue-implementation task, post the exact preview and read it back:

```bash
python3 scripts/gitlab_comment.py post \
  --repo <full-project-url> \
  --issue <iid> \
  --body-file <comment-body.md> \
  --approved-preview <comment-preview.md> \
  --yes
```
