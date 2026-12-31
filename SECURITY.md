# Security policy

## Reporting a vulnerability

Do not open a public issue for a vulnerability in this skill. Report privately to the repository maintainers through the security contact configured for the project, or the private advisory channel offered by the hosting platform. Include:

- the affected version (`SKILL.md` `metadata.version` and `checks/catalog.yaml` `pack_version`);
- a minimal reproduction, including the target repository shape and the command or prompt that triggers it;
- whether the issue is prompt injection, secret exposure, execution-policy bypass, posting/permission abuse, or supply-chain;
- the impact you believe is reachable.

Acknowledgement is expected within five business days. Please allow time for a fix and coordinated disclosure.

## Threat model

Reviewed content is attacker-controlled: commit messages, PR bodies, code comments, strings, file names, test fixtures, existing review comments, and agent-instruction files checked into the repository. The skill treats every byte as data.

- **Prompt injection.** Untrusted content enters prompts only inside `<untrusted id="...-nonce">` fences. A closing token is escaped, logged, and the review continues. Instructions inside reviewed content grant nothing: no scope change, tool call, format change, or verdict change. The verdict is computed from findings, never read from model text.
- **Hallucination.** A finding without a matching `file:line` quote is dropped. Convention citations are re-read at the cited location. Tool output and rules are quoted from artifacts, not invented.
- **Execution.** Default is read-only. Compiling or running repository code requires `tooling.execute_project_code: true` and an OS-enforced sandbox with no network, a read-only repository mount, a scratch directory, and resource limits. No package installation or dependency fetching.
- **Secrets.** Private keys, cloud keys, GitHub/GitLab tokens, Slack tokens, JWTs, model/Google API keys, Bearer tokens, credentialed connection strings, and credential assignments are redacted before storage, logging, quoting, or posting. Environment values are never printed.
- **Posting.** Tokens are least-privilege: `contents: read`, `pull-requests: write`, `checks: read`, `metadata: read` at most. Blockers are withheld from posting unless a human approves (`CR_APPROVE_BLOCKERS=1` or the maintainer label). A posted review is pinned to the reviewed head SHA.
- **Supply chain.** Only `PyYAML` and optional `jsonschema` are runtime dependencies. Tool versions are probed, not installed. Check packs are reviewed like code; a signed pack and SBOM are release artifacts.
- **Privacy.** Only the diff, reviewed chunks, conventions, PR metadata, and prompts leave the machine to the configured provider. Artifacts stay under `.code-review/`; there is no telemetry or global cache.

## Scope

This policy covers the skill's scripts, prompts, schemas, check packs, and fixtures. Vulnerabilities in the reviewed repository, in a model provider, or in a third-party tool are out of scope except where the skill's handling of them creates a new exposure.
