# Migrating from the checklist skill

The legacy `.claude/skills/code-review/SKILL.md` used a "find 5–10 issues" target and a CRITICAL/HIGH/MEDIUM/LOW ladder. Those rules are deliberately not merged: the target encourages invented findings, and the ladder has no confidence gate or verifier. This skill replaces it.

## What changes

| Old behavior | New behavior |
|---|---|
| Always produce 5–10 findings | An empty report is the expected common outcome |
| Severity by category (security, logic, performance) | Severity by impact if real, with a per-check default floor |
| No confidence | Recomputed confidence from evidence, tool, history, reviewer, verifier |
| Whole diff, whole file | Changed lines and newly reachable code only |
| Style and naming findings | Written, quotable rules only; formatting delegated to the formatter |
| No verification | One adversarial verifier per candidate; refuted and unverifiable candidates dropped |
| Output prose from the model | JSON validated against a schema; Markdown rendered deterministically |
| No posting discipline | Blocker checkpoint; comment ledger; no duplicate posting |

## Migration steps

1. Remove or archive the old skill so the host cannot select it by name. Project-scoped skills override personal ones; confirm `code-review` resolves to this package.
2. Install this package under `.claude/skills/code-review/` or run it from the repository root.
3. Add `.code-review/` to `.gitignore`.
4. Run `--check`, then one real PR in `explain` mode and compare what was dropped with what the old checklist would have reported.
5. Add `.code-review.yaml` only after the first run; the defaults are safe.
6. If the old skill had team-specific rules, move them into `AGENTS.md`, `CLAUDE.md`, or `.claude/rules/*.md` as quotable sentences. A rule that is not written down is not a convention finding.
7. Add allowlist entries with reasons for known false positives, and revisit expired entries rather than extending them silently.

## Differences you will notice

- Fewer comments, each with a trigger, impact, and verification note.
- Tool output appears in the appendix as coverage, not as findings.
- A blocker is withheld until a human approves posting.
- A diff that only changes formatting, docs, or generated files is skipped with a reason.
