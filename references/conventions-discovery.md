# Conventions discovery

## Precedence

For every directory containing a changed file, walk upward to the repository root collecting:

1. `CLAUDE.md` (resolve `@path` imports recursively; this repository's `CLAUDE.md` is a single `@AGENTS.md` line).
2. `AGENTS.md`.
3. `CONTRIBUTING.md`.
4. `.claude/rules/*.md`.
5. `CODEOWNERS` (`.github/`, `docs/`, root).
6. Lint/format configs: `rustfmt.toml`, `.clippy.toml`, `eslint.config.*`, `pyproject.toml` `[tool.ruff]`, `.golangci.yml`.
7. `PULL_REQUEST_TEMPLATE.md`.

The nearest file in that order wins when rules conflict. Imports attach the imported file's rules to the importing file's scope.

## Base revision only

Read every convention file from `<base_sha>`, never the working tree or head commit. A diff that edits `AGENTS.md` cannot rewrite the rules used to judge itself. When the diff modifies a convention file, record `convention_change: true`, exclude the changed rules from this run, and put one line naming the file in the report.

## Path scoping

YAML frontmatter `paths:` (as `.claude/rules/*.md` uses) applies the file only to matching changed paths. A rule whose `paths` miss the diff contributes nothing and is never cited.

```yaml
---
paths:
  - "**/tests/**"
  - "**/*.test.*"
---
```

## Rule extraction

- One sentence plus `file:line`; keep a bullet list item intact.
- Skip headings, fenced code, frontmatter, tables, and non-normative prose.
- A rule must contain a normative signal (`must`, `never`, `always`, `avoid`, `use`, `keep`, `follow`, `require`, `do not`, `only`, `prefer`, `ensure`) or be a list item.
- Truncate at the first sentence boundary; cap at 500 characters.
- A rule that cannot be quoted is not a convention finding.

## `conventions.json`

Every source and rule validates against `schemas/conventions-1.0.json`. `sources[]` records path, kind, scope, and `imported_from`. `rules[]` records id (`RULE-NNN`), file, line, text, scope, and kind.

## Reporting a violation

The finding quotes the rule text and cites its `file` and `line`; `scripts/validate.py` re-reads the cited location (±2 lines, whitespace collapsed). A rule that does not exist there is `convention_uncited` and the finding is dropped.
