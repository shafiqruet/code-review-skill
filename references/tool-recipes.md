# Tool recipes

## Policy first

- Default is read-only. Gather, parse, and review read files and git objects. No project code runs.
- `tooling.execute_project_code: true` (or `--allow-exec`) is required for tests, builds, clippy, and any project script.
- Execution runs only inside an OS-enforced sandbox: container, gVisor, or Firecracker; read-only repo mount; writable scratch; no network except loopback when required; a non-secret environment; memory/CPU/process/file-size/disk/wall-clock limits.
- Unavailable sandbox means no execution. Report the missing capability and review statically.
- No package installation and no dependency fetching. `npx --no-install` is mandatory; bare `npx` downloads.
- Repository-local binaries (`node_modules/.bin/*`, vendored `bin/`) and repository shell scripts are project code.

## Commands

| Tool | Detection | Command | Normalization |
|---|---|---|---|
| git diff | always | `git diff --find-renames --find-copies --unified=0 --no-color <base>...<head>` | hunks with both sides |
| git files | always | `git diff --name-status --find-renames <base>...<head>` | classify paths |
| git log | always | `git log --format='%H%x00%s%x00%b%x00' <base>..<head>` | commits and issues |
| git blame | always | `git blame --line-porcelain -L <s>,<e> <base> -- <path>` | history per hunk |
| gh | `gh --version` | `gh pr view <n> --json ...`; `gh pr diff <n>` | meta + diff; abort with local fallback |
| rustfmt | `rustfmt --version` | `cargo fmt --all -- --check` | formatting deltas are suppressed as findings |
| clippy | `cargo clippy --version` | `cargo clippy --all-targets --message-format=json` | parse compiler-message JSON |
| cargo check | `cargo --version` | `cargo check --all-targets --message-format=json` | typecheck corroboration |
| cargo test | `cargo --version` | `cargo test --no-fail-fast` | test result lines |
| ruff | `ruff --version` | `ruff check --output-format=json --no-fix <changed files>` | JSON records |
| mypy | `mypy --version` | `mypy --no-error-summary <changed files>` | line records |
| tsc | `npx --no-install tsc --version` | `npx --no-install tsc --noEmit --pretty false` | `path(line,col): error TSxxxx` |
| eslint | `npx --no-install eslint --version` | `npx --no-install eslint --format json <changed files>` | JSON messages |
| golangci-lint | `golangci-lint --version` | `golangci-lint run --out-format json ./...` | JSON records |
| semgrep | `semgrep --version` | `semgrep --config checks/semgrep/ --json --metrics=off --error --quiet` | records; a hit sets T=0.50 until corroborated |
| gitleaks | `gitleaks version` | `gitleaks detect --diff-args <patch> --no-git --redact` | redacted secret records |

## Failure classes

| Class | Meaning | Behavior |
|---|---|---|
| `not_installed` | Binary absent | Skip, record coverage loss |
| `timeout` | Exceeded `tooling.timeout_seconds` | Skip, record error |
| `findings` | Parseable diagnostics | Normalize; never re-report |
| `infrastructure` | Nonzero with no parseable diagnostics | Error, no corroboration |
| `parse_error` | Output shape changed | Error, retain raw output |

## Affected tests

Map each changed source path to its test targets: Rust crate from the nearest `Cargo.toml` and `tests/<name>.rs`; Python `tests/<module>_test.py`; TypeScript `**/<module>.test.ts`; Go package path. Run only those. If no target exists but source changed, run the manifest root's suite and record the widening.

## Corroboration

`T = 1.00` when a tool implicates the same line or symbol; `0.60` for context only (type, export, call site); `0.00` otherwise. Tools never produce findings directly (§3.2).
