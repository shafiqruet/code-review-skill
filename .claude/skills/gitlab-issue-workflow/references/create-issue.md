# Create or refine an issue

Use this workflow for voice notes, rough requests, issue refinement, Markdown dry runs, and approved live creation.

## 1. Select the source template

Inspect `.gitlab/issue_templates/*.md` only when repository inspection is authorized.

- Prefer a relevant project-native template and retain its required sections.
- Add outcome, scope, definition of done, agent verification, and tests when the native template lacks them.
- Fall back to the bundled issue asset through `gitlab_issue.py draft` when no suitable native template exists or no checkout is available.
- Never install, edit, commit, or push a project template as part of this workflow.

## 2. Extract known facts

Capture from the user's words and authorized context:

- Issue type: feature, bug, chore, or research.
- User, stakeholder, or affected system.
- Current problem or opportunity.
- Desired outcome and value.
- In-scope and out-of-scope boundaries.
- Constraints, dependencies, risks, and open decisions.
- Acceptance criteria and definition of done.
- Tests and agent-verifiable evidence.

Improve language and structure without changing intent. Do not ask the user to repeat known facts. Do not force user-story wording when it would make a bug, chore, or research issue less clear.

## 3. Research before technical questions

Inspect only relevant, authorized context:

- `AGENTS.md`, README, contribution rules, and native issue templates.
- Relevant routes, UI components, APIs, schemas, migrations, tests, feature flags, and design-system patterns.
- Recent related changes when they clarify expected behavior.
- Existing issues, labels, and milestones only when the user authorized GitLab reads for the exact project.

Search likely duplicates before live creation:

```bash
glab issue list -R <full-project-url> --search "<distinctive terms>"
```

Put stable evidence such as file paths, endpoints, and related issues under `Implementation context`. When no project is selected, keep exact routes, commands, schemas, viewport sizes, fixture names, counts, and architectural mechanisms out of acceptance criteria unless the user supplied them. Mark useful technical proposals as hypotheses and name the evidence needed to confirm them.

## 4. Interview for material gaps

Ask only questions whose answers can change scope, behavior, verification, or delivery. Ask one to three at a time.

- Inspect the codebase first when it can answer the question.
- Ask in plain language suitable for non-technical users.
- Offer two or three concrete options with short tradeoffs for design or technical choices.
- Recommend an option only when the evidence supports it.
- Do not turn issue creation into a questionnaire.

Useful questions:

- Who experiences this, and what are they trying to accomplish?
- What happens today, and what should happen instead?
- What would make you confidently call this finished?
- What must this issue deliberately not include?
- Is there an existing screen, API, workflow, or example it should match?
- Are there rollout, migration, compatibility, privacy, or operational constraints?
- Is this one independently deliverable issue, or does it need milestone decomposition?

## 5. Pass the definition-of-ready gate

Require every applicable item:

- The full project URL is unambiguous for a live operation.
- The problem or outcome is clear.
- The intended user, stakeholder, or affected system is known when relevant.
- Scope and meaningful exclusions are explicit.
- Concrete deliverables are named.
- The definition of done is observable.
- At least one agent-verifiable criterion exists whenever possible.
- Tests or another appropriate quality check are named.
- No unresolved decision would substantially change the work.

For a Markdown-only dry run, allow the project to remain `not selected`. Mark that state clearly.

## 6. Draft the issue

- Write an outcome-focused title.
- Keep the body concise and scannable.
- Remove instructional comments, unused headings, and empty placeholders.
- Describe acceptance criteria as observable outcomes, not implementation tasks.
- Keep tests separate from agent verification.
- Include out-of-scope boundaries when they prevent likely scope creep.
- Separate deliverables from acceptance criteria: deliverables name what must exist; criteria name how success is observed.
- Keep offline verification exact about the observable result, evidence, and pass condition, while marking any proposed project-specific command or fixture as provisional.

For every agent-verifiable criterion specify:

1. What must be observable.
2. The exact method, command, route, query, or interaction.
3. The evidence to retain.
4. The unambiguous pass condition.

Use a human-only fallback only when an agent truly cannot observe the result. Name the reviewer, steps, evidence, and pass condition.

## 7. Choose dry run or live creation

### Markdown-only dry run

Copy the bundled template if needed, complete it, then render a self-contained preview without contacting GitLab:

```bash
python3 scripts/gitlab_issue.py draft \
  --output <issue-body.md>

python3 scripts/gitlab_issue.py dry-run \
  --repo <full-project-url-or-not-selected> \
  --title "<title>" \
  --body-file <issue-body.md> \
  --label <exact-existing-label> \
  --milestone <existing-or-proposed-milestone> \
  --output <issue-preview.md>
```

The preview is standalone Markdown, explicitly says it was not submitted, and is suitable for approval or demonstration without GitLab access.

### Live creation

Use the same exact inputs and bind the write to the approved preview:

```bash
python3 scripts/gitlab_issue.py create \
  --repo <full-project-url> \
  --title "<title>" \
  --body-file <issue-body.md> \
  --label <existing-label> \
  --milestone <exact-existing-milestone> \
  --approved-preview <issue-preview.md> \
  --yes
```

- Use only labels already available to the project. Do not propose labels when the project is not selected. Use an existing milestone unless a separately approved milestone-creation operation is completed first.
- Do not assign an issue automatically unless the user requested an assignee.
- Do not claim the issue automatically unless the user also asked to start work.
- Return the confirmed URL and IID. If automatic readback fails, report the write as created but unverified and perform a manual readback before claiming completion.

## 8. Refine an existing issue

Draft a proposed replacement or comment first. Do not silently rewrite an issue description. Require an exact preview and explicit approval before changing its title, body, labels, assignees, or milestone.
