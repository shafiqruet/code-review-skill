# Milestones and issue decomposition

Use a milestone when one outcome requires several independently deliverable or independently claimable issues. Do not turn a single feature into a milestone merely because it is large.

## Decide whether a milestone fits

Prefer a milestone when at least two of these are true:

- Multiple user-visible or technical slices can be completed independently.
- Work spans different components, owners, or verification surfaces.
- Dependencies or sequencing must remain visible.
- The overall outcome has a shared date, release, migration, or acceptance event.

Keep one issue when the work has one coherent outcome, one primary verification path, and splitting it would create handoff overhead without independent value.

## Interview and research

Establish:

- Overall user or business outcome.
- Why multiple issues are needed.
- Target date or release context, if any.
- Milestone scope and explicit exclusions.
- Integrated definition of done and end-to-end evidence.
- Child issue boundaries, dependencies, owners, and independent verification.

Inspect relevant code and existing project milestones only when authorized. List active project milestones before recommending a new one:

```bash
python3 scripts/gitlab_milestone.py list \
  --repo <full-project-url> \
  --state active
```

Reuse an existing milestone when its outcome and time boundary match. Do not create a near-duplicate because its wording differs.

## Decompose into child issues

- Give each child issue one observable outcome and its own definition of done.
- Prefer vertical slices that can be verified independently.
- Make dependencies explicit and avoid circular ordering.
- Keep integration or rollout work visible rather than assuming it happens automatically.
- Give the milestone at least one integrated agent-verifiable criterion in addition to child-issue completion.
- Use project-native parent/child work-item relationships only when the project already supports and uses them. Otherwise group the issues by milestone and record relationships in their bodies.
- In a portable dry run, treat exact verifier commands, file paths, fixtures, counts, viewport sizes, APIs, schemas, and job boundaries as proposals unless the user supplied them. Label them as hypotheses and require codebase confirmation before live issue creation.

## Offline planning

Copy and complete the bundled milestone template:

```bash
python3 scripts/gitlab_milestone.py draft \
  --output <milestone-description.md>
```

Create each child issue as a separate `gitlab_issue.py dry-run`. Then create a standalone milestone preview without contacting GitLab:

```bash
python3 scripts/gitlab_milestone.py dry-run \
  --repo <full-project-url-or-not-selected> \
  --title "<milestone title>" \
  --description-file <milestone-description.md> \
  --start-date <iso-8601> \
  --due-date <iso-8601> \
  --child-issue-preview <issue-preview.md> \
  --output <milestone-preview.md>
```

The milestone preview may refer to proposed child issues. It must not create them.

## Live milestone creation or editing

Milestone creation and editing are exceptional project-level writes within this issue workflow. They require a separate exact preview and explicit approval. The wrapper deliberately exposes no group, delete, close, project, board, or label operations.

Create from an approved preview:

```bash
python3 scripts/gitlab_milestone.py create \
  --repo <full-project-url> \
  --title "<milestone title>" \
  --description-file <milestone-description.md> \
  --start-date <iso-8601> \
  --due-date <iso-8601> \
  --approved-preview <milestone-preview.md> \
  --yes
```

For an edit, first render `edit-preview` with the exact proposed fields, obtain separate approval, then call `edit` with the same fields and `--approved-preview`.

Never create child issues in the milestone create/edit invocation. Preview and approve each issue separately.

## Assign an issue to a milestone

For a new issue, include the exact existing milestone in both the dry run and approved create command.

For an existing issue, preview and approve only the bounded milestone assignment:

```bash
python3 scripts/gitlab_issue.py preview-milestone-assignment \
  --repo <full-project-url> \
  --issue <iid> \
  --milestone "<exact active milestone>" \
  --output <assignment-preview.md>

python3 scripts/gitlab_issue.py assign-milestone \
  --repo <full-project-url> \
  --issue <iid> \
  --milestone "<exact active milestone>" \
  --approved-preview <assignment-preview.md> \
  --yes
```

The bounded command cannot clear a milestone or change unrelated issue metadata.
