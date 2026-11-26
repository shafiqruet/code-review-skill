# Documentation map

Every place this project writes things down, and what each one is for. If you don't know where a topic lives, start here.

The shape is deliberate: [`AGENTS.md`](../AGENTS.md) (imported by [`CLAUDE.md`](../CLAUDE.md)) is the **map** and stays short; the surfaces below are the **system of record** and hold the detail. Detail moves outward into the owning doc, never back into the map.

## The surfaces

| Surface | What it is | Reach for it when |
| --- | --- | --- |
| [`../AGENTS.md`](../AGENTS.md) | Orientation: architecture, glossary, commands, load-bearing rules. Always loaded. | Every task. It is the entry point, not a reference manual. |
| [`../CLAUDE.md`](../CLAUDE.md) | Thin import of `AGENTS.md` so Claude Code loads the same instructions. | Nothing directly; edit `AGENTS.md` instead. |
| [`rules/`](rules/) | Conventions scoped by file glob, loaded only when relevant: [`docs.md`](rules/docs.md) (agent docs + `docs/`), [`clean-code.md`](rules/clean-code.md), [`testing.md`](rules/testing.md) (test files), [`api-design.md`](rules/api-design.md) (controllers/routes/api). | Automatically. Add a file here when a convention applies to a file type rather than a directory. |
| [`skills/`](skills/) | Task playbooks (Superpowers set + project skills): [`brainstorming`](skills/brainstorming/SKILL.md), [`code-review`](skills/code-review/SKILL.md), [`code-quality`](skills/code-quality/SKILL.md), [`security-audit`](skills/security-audit/SKILL.md), [`systematic-debugging`](skills/systematic-debugging/SKILL.md), [`tdd`](skills/tdd/SKILL.md), [`gitlab-issue-workflow`](skills/gitlab-issue-workflow/SKILL.md), and more. | Creative work, debugging, reviews, security checks, or turning notes into GitLab issues/milestones. |
| [`commands/`](commands/) | Reusable slash-command prompts: [`fix-issue.md`](commands/fix-issue.md). | A repeatable interaction you want to invoke by name rather than re-type. |
| [`../docs/plans/`](../docs/plans/) | Point-in-time design notes and backups, dated. Historical reasoning, not current rules. | Understanding why something was built this way, or recovering earlier versions of agent docs. |
| [`reviews/`](reviews/) | Review artifacts and their structure, **git-ignored** (except `README.md`). | Storing or reading code/security/docs review output. |
| [`../memory/`](../memory/) | Local daily logs (`YYYY-MM-DD.md`), **git-ignored**, for session continuity. | Start of session (read today + yesterday). End of session (write summary). |
| [`../MEMORY.md`](../MEMORY.md) | Curated long-term insights, **git-ignored**, reviewed monthly. | Start of session for high-level context. |
| Quality gate | Local gate is `./mvnw test`; CI builds with `mvn clean install -DskipTests` (see `AGENTS.md` → Commands). | Before committing/pushing from this repo. There is no `.githooks/` set here. |

## Where new documentation goes

- Explains **how the code works** → a dedicated markdown guide under `.claude/` (create it if useful), with a row added to this table.
- A convention for a **file type** → `rules/<topic>.md` with a `paths:` glob, plus a row in the table above.
- A repeatable **procedure** → `skills/<name>/SKILL.md`, plus a row above.
- A repeatable **interaction** → `commands/<name>.md`, plus a row above.
- A **decision made at a point in time** → `docs/plans/`, dated, and left alone afterwards.
- Generated analysis or output → generated agent artifacts live under `docs/plans/` or `.claude/reviews/`; user-facing docs for **admin-users** go in `docs/` (Sphinx RST). Never mix agent working notes into the Sphinx RST tree or the repo root.

Anything added here gets indexed in the same change. A doc nothing links to is a doc nobody finds.