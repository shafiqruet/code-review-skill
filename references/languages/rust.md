# Rust language pack notes

Loaded when `Cargo.toml` or a `**/*.rs` file matches the diff. The bindings live in `checks/languages/rust.yaml`; this page holds the idiom notes a reviewer reads before applying them.

## Toolchain

- `cargo fmt --all -- --check` decides formatting. Never report formatting.
- `cargo clippy --all-targets --message-format=json` decides lint findings. Never re-report clippy output.
- `cargo check --all-targets` and `cargo test --no-fail-fast` require the execution sandbox; without it, record the coverage loss.

## Idioms that change the guard

- `unwrap()` in `#[cfg(test)]` modules and `tests/` is usually acceptable; the check targets library and request paths.
- `expect("...")` after a constructor invariant is not automatically a defect; quote the invariant.
- `?` in a function returning `Result` already propagates; a swallowed error is `let _ =`, `.ok()`, or an explicit `unwrap_or_default()` that hides failure.
- `Rc<Cell<_>>` in a GTK callback is often confined to the single-threaded main loop; confirm the callback is not moved to another thread before reporting a race.
- `Command::spawn()` is not a leak when the `Child` is stored in a supervisor or waited on shutdown.
- A clone in a spawned task or an `Arc` clone for a callback is often justified; require a named allocation cost.
- `#[serde(rename = "...")]`, `alias`, and `default` are the compatibility tools for persisted state; check the release history before claiming a break.
- Pre-1.0 crates may document that breaking changes land in minors; quote the document rather than assuming semver.

## Verification

- Prefer a deterministic trace or a reproduction over reasoning from style.
- `cargo public-api` output, when installed, is tool evidence for `CR-API-001`; it does not become a finding by itself.
- A compiler error is strength 1.00 for a compile-time break, but only if the diff itself introduces it.

## Fixtures

Every binding has a selector fixture under `checks/languages/fixtures/rust/`. `--check` fails when a selector has no fixture or when the fixture does not parse.
