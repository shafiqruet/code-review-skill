# `.claude/` — local skill discovery

This directory exists only so Claude Code can discover this repository's own
skill while working in this checkout. `.claude/skills/code-review/` is a set of
relative symlinks back to the repository root (`SKILL.md`, `checks/`,
`references/`, `schemas/`, `scripts/`); the root remains the single source of
truth.

- Do not copy `.claude/` into another project. Install the skill with
  `./install.sh` (or copy the repository root into
  `<project>/.claude/skills/code-review`), which excludes `.git/`, `.claude/`,
  `.scratch/`, `.code-review/`, and Python caches.
- `.git/` is never part of the repository contents; git creates it locally on
  clone. Nothing under `.git/` is tracked.
- `.code-review/` and `.scratch/` are ephemeral and git-ignored.
- Symlinks work on Linux and macOS. On Windows, use `./install.sh`, which
  copies real files instead of symlinks.
