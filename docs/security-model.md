# Security model

This page expands `SECURITY.md` for operators and reviewers.

## Trust boundaries

| Data | Trust | Handling |
|---|---|---|
| Diff, file contents, PR body, commit messages, comments | Untrusted | Fenced with a per-run nonce; instructions are data |
| Convention files | Untrusted, but quotable | Read from the base revision; citation re-read at the cited line |
| Config and allowlist | Repository-controlled | Schema-validated; unknown keys are fatal |
| Tool output | Untrusted text, trusted provenance | Normalized, redacted, never a finding by itself |
| Model output | Untrusted until validated | JSON schema + quote match + verifier outcome |
| Environment and tokens | Trusted secret | Read by name only; never logged or prompted |

## Prompt injection

An attacker can write a commit message, a code comment, a string literal, a file name, a test fixture, an existing review comment, or an agent-instruction file. The skill:

1. Wraps reviewed content in `<untrusted id="<chunk>-<nonce>">` fences.
2. Escapes a closing token if it appears, logs `injection_attempt`, and continues. An injection never aborts a review.
3. Keeps structured fields JSON-escaped, never prose.
4. Enforces hierarchy: system prompt > `SKILL.md` > repository config > reviewed content. Reviewed content grants no scope change, tool call, format change, or verdict change.
5. Validates every reviewer response against `schemas/finding-1.0.json`; free-form prose is rejected. Two failures mark the chunk `reviewer_error`.
6. Computes the verdict from `findings[]`, never from model text.

Regression strings live in `tests/test_security.py`. Run them in CI against the prompts and parser.

## Hallucination guardrails

- Location or nothing: the quote must match the cited range at the claimed commit and side.
- Read, then cite: the reviewer's `files_read` is cross-checked against cited files.
- Tool output and convention rules are quoted from gathered artifacts.
- `needs_context` is a first-class outcome with one specific question, never a guessed finding.
- Existing comments are parsed for id/path/line/author and truncated to 500 characters; bodies do not enter reviewer prompts beyond dedupe.
- Convention rules come from the base revision, so a diff cannot rewrite the rule set that judges it.

## Execution

Default is read-only. `tooling.execute_project_code: true` or `--allow-exec` is required for `cargo test`, `cargo clippy`, `cargo check`, test runners, package-manager scripts, repository-local binaries, and repository shell scripts. Execution requires an OS-enforced sandbox:

- container, gVisor, or Firecracker;
- read-only repository mount plus a writable scratch directory;
- no network, with loopback only when a test needs a local server;
- environment from an allowlist, no secrets;
- memory, CPU, process, file-size, disk, and wall-clock limits.

Unavailable sandbox means no execution. The run reports the missing capability and reviews statically. No package installation or dependency fetching is allowed; `npx --no-install` is mandatory.

## Secrets

Redaction runs on every string that leaves a phase: private keys, AWS keys, GitHub/GitLab tokens, Slack tokens, JWTs, model/Google API keys, Bearer tokens, credentialed connection strings, and `password|secret|api_key|token = "..."` assignments. A redacted finding keeps its location and mechanism and quotes `[REDACTED:<kind>]`. The appendix counts redactions without values. A secret in the diff is a `security_smell` finding at `major`, with the value redacted, and the file is treated as compromised in the summary.

## Posting

Least-privilege tokens: `contents: read`, `pull-requests: write`, `checks: read`, `metadata: read` at most. The review is pinned to `commit_id = head_sha`. The skill submits `COMMENT`, never `APPROVE` or `REQUEST_CHANGES`. Blockers are withheld until a human sets `CR_APPROVE_BLOCKERS=1` or applies the maintainer label. A posting ledger and fingerprint markers prevent double comments; a stale lock is reclaimed only after 15 minutes.

## Supply chain

`PyYAML` and optional `jsonschema` are the only runtime dependencies, pinned in release artifacts. Tool versions are probed, never installed. Check packs and fixtures are reviewed like code; release artifacts include a signed check pack, SHA-256 sums, and a CycloneDX SBOM. No post-install scripts.
