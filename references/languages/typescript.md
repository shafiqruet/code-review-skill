# TypeScript language notes

Loaded when a `**/*.ts`, `**/*.tsx`, `**/*.js`, or `**/*.jsx` file matches the
diff. The deterministic detectors use the per-language tables in
`scripts/detect.py`; this page holds the idiom notes a reviewer reads before
applying a check.

## Toolchain

- `eslint` decides lint findings and `prettier` decides formatting. Never
  re-report them.
- `tsc --noEmit` decides type findings. Its output is evidence, not a finding.
- `vitest` / `jest` run tests and require the execution sandbox; without it,
  record the coverage loss.

## Idioms that change the guard

- `void promise` and an empty `.catch(() => {})` discard a rejection; `await` in a
  `try`/`catch` or a `.catch` that handles the error is the safe form.
- `fs.readFileSync`, `child_process.execSync`, and synchronous crypto block the
  event loop inside an `async` function; use `fs/promises`, `await`, and the
  async process APIs.
- A floating promise (a call that is neither awaited nor returned) is an
  unhandled rejection on a new path.
- An unbounded array push or event-emitter listener on a request path grows
  without limit; require a bound or a teardown.
- `any` and a non-null assertion (`!`) widen or assert away a type; report only
  when the diff adds them on a value that can actually be null.
- An exported function, type, or serialized field is the API surface. Renaming a
  wire field without an alias breaks persisted data.
- `dangerouslySetInnerHTML`, a template string interpolated into SQL, and
  `eval` are security smells worth a second look.

## Verification

- Prefer a focused test that fails when the branch is inverted, or a `tsc`
  diagnostic, over reasoning from style.
- A `// eslint-disable-next-line` with a reason is a documented exception; read
  the reason before reporting the underlying construct.

## Fixtures

Per-language bindings live under `checks/fixtures/<check_id>/typescript/`. A
check that declares typescript must have a binding or a ledger entry in
`tests/test_language_coverage.py`.
