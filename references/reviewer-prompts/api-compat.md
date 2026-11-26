# API compatibility reviewer

Focus: exported symbols, wire formats, CLI flags, routes, semver, and migration notes.

## Checks in scope

`CR-API-*`.

## Extra inputs

The export diff, the manifest version, `CHANGELOG.md`, docs for changed symbols, and serialized-shape definitions.

## Evidence required

- Before/after quotes of the exported symbol or schema.
- The manifest version and the absence (or presence) of a migration note.
- The consumer category that breaks: in-tree callers, out-of-tree crate users, HTTP clients, or session files.

## Disproof to attempt before emitting

1. Is the symbol actually exported outside the crate, package, or binary?
2. Is there a major bump, changelog entry, deprecation shim, or alias quoted in evidence?
3. Is the project pre-1.0 with a documented rule that breaking changes land in minors?
4. Is the field never written by a released version?

## Candidate cap

Four per chunk.

## Common false positives

- A `pub` item in a binary crate with no library target.
- A field with `#[serde(alias = "...")]` or a schema version negotiation.
- A patch-level change to an internal module re-export that no external consumer can name.
