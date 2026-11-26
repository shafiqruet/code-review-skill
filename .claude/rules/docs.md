---
paths:
  - ".claude/**/*.md"
  - "AGENTS.md"
  - "CLAUDE.md"
  - "docs/**"
  - "README.md"
---

# Documentation conventions (this repo)

- **Cite the code:** every behavioral claim carries a `file:line` reference that was actually read, not inferred. Line numbers shift — re-verify citations when the cited file changed.
- **Index it in the same change.** A doc nothing links to is a doc nobody finds: a new `skills/*` or `rules/*.md` needs a row in [`.claude/README.md`](../README.md). That file is the map of all documentation surfaces and answers "where does this go?".
- **Detail flows outward, never back into `AGENTS.md`.** `AGENTS.md` is the map and stays short; the owning doc is the system of record. When `AGENTS.md` needs to say more, add the detail to the owning doc and leave a link behind.
- **Secrets:** never reproduce credential values — `***REDACTED — see <file:line>***`. Never read `.env*` files; only `.example` property files are tracked (see `bootstrap.properties.example`).
- **`docs/` is Sphinx RST** (`docs/source/*.rst`, Python `Pipfile`) — user/operator documentation for admin-users. Update along with the feature where relevant. Project agent docs (AGENTS.md / CLAUDE.md / .claude/) are separate from user docs and are authored in Markdown.
- **Public REST APIs** follow `controllers/` classes and `util/constraint/UrlConstraint.java` for paths; note request/response shapes (often via `ResponseBuilder`).
