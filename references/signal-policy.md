# Signal policy

Signal policy is the product. A finding that fails any rule here is suppressed before scoring, regardless of reviewer confidence.

## Report only these classes

| Class | Required evidence |
|---|---|
| Definite defect | Quoted lines plus a concrete triggering input or sequence |
| Broken contract | Before/after quote plus the exported-symbol or schema diff |
| New failure path unhandled | Call-site quote plus the enclosing error-handling style |
| Convention violation | Rule quote with `file:line` plus the violating hunk |
| Test that cannot fail | Test quote plus the mutation that leaves it green |
| Resource defect | Acquire/release quotes plus the missing branch |
| Concurrency defect | Shared-state declaration, new access, and the existing synchronization pattern |
| Dangling reference | `rg` hit outside the diff plus the removed declaration |
| Lost validation | Removed guard plus the caller or branch that relied on it |

## Never report

- Pre-existing issues on unmodified lines, unless the diff makes them newly reachable.
- Anything a configured formatter, linter, or type checker reports.
- Style, naming, import order, or formatting without a quotable written rule.
- Speculative risk with no concrete trigger, sequence, or caller path.
- Intentional changes described in the PR description, an issue link, or a commit body.
- Generic advice that names no hunk, input, or caller.
- Claims requiring runtime data, production config, or external state the run cannot read.
- Hedged claims: rewrite as a definite claim with a concrete trigger; if the rewrite fails, drop it.
- Deleted-code defects: the deletion removes the defect rather than introducing it.

## Eligibility

Skip, with a recorded verdict: no diff, closed/merged PR, draft PR, lockfile-only, generated-only, vendored-only, binary-only, whitespace/comment-only, or already reviewed at this head with an identical diff hash. Docs-only diffs run only `docs` and `convention`; their findings never block.

## Path scoping

A rule with YAML frontmatter `paths:` applies only to matching changed files. Rules are read from the base revision, so a diff cannot rewrite the rules that judge it.

## Test

For each candidate, rewrite its title as a definite claim with a named trigger. If you cannot, delete the candidate.
