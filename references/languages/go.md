# Go language notes

Loaded when a `**/*.go` file matches the diff. The deterministic detectors use
the per-language tables in `scripts/detect.py`; this page holds the idiom notes
a reviewer reads before applying a check.

## Toolchain

- `gofmt -l` decides formatting. Never report formatting.
- `go vet` and `staticcheck` / `golangci-lint` decide lint findings. Never
  re-report them.
- `go build ./...` and `go test ./...` require the execution sandbox; without it,
  record the coverage loss.

## Idioms that change the guard

- `_ = call()` discards an error; `if err != nil { return err }` is the handled
  form. A deliberately ignored error needs a comment naming why.
- A goroutine started with `go func()` that blocks forever on an unbuffered
  channel is a leak; require a `context` or a close path.
- `time.Sleep` and synchronous filesystem or network calls in an HTTP handler
  stall that request; use `context` deadlines or move the work off the handler.
- An unbounded channel or slice append on a producer path grows without limit;
  require a bound and a backpressure policy.
- Pre-1.22, a `go func()` closure that captures the loop variable sees the final
  value; confirm the module's `go` directive before reporting it.
- A shared `map` mutated from several goroutines without a `sync.Mutex` is a
  data race; `go test -race` is the evidence.
- Exported identifiers are capitalised. A change to an exported function's
  parameters or return values is a compile-time break for every caller.

## Verification

- Prefer `go test -race` or a focused `go test` over reasoning from style.
- A `defer resp.Body.Close()` / `defer f.Close()` is the reaping path; its absence
  on a new path is a resource finding only when the handle is not otherwise
  closed.

## Fixtures

Per-language bindings live under `checks/fixtures/<check_id>/go/`. A check that
declares go must have a binding or a ledger entry in
`tests/test_language_coverage.py`.
