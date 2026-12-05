# Python language notes

Loaded when a `**/*.py` file matches the diff. The deterministic detectors use
the per-language tables in `scripts/detect.py`; this page holds the idiom notes
a reviewer reads before applying a check.

## Toolchain

- `ruff check` / `flake8` decide lint findings. Never re-report them.
- `mypy` / `pyright` decide type findings. Treat their output as evidence, not a
  finding.
- `pytest` runs tests and requires the execution sandbox; without it, record the
  coverage loss rather than guessing.
- `bandit` and `pip-audit` cover security smells and dependency risk; a hit is
  tool evidence, not automatically a finding.

## Idioms that change the guard

- `_ = call()` and `try: ... except Exception: pass` swallow a failure. A bare
  `except` that re-raises or logs and returns is not a swallowed failure.
- `dict.get()` and `os.environ.get()` are lookups, not queries. Only an ORM
  manager such as `Model.objects.get()` is a per-iteration query.
- `requests`, `time.sleep`, `open`, and `subprocess` block the event loop inside
  `async def`; the async equivalents are `httpx.AsyncClient`,
  `asyncio.to_thread`, `aiofiles`, and `asyncio.create_subprocess_*`.
- An `asyncio.Lock` held across an `await` can deadlock other tasks; prefer
  awaiting first, then taking the lock.
- A mutable default argument (`def f(x=[])`) is shared across calls; report only
  when the diff adds or relies on it.
- `threading.Lock` read-then-write across two acquisitions loses updates; hold
  one lock across the whole read-modify-write.
- `__all__`, a module-level public name, or a package `__init__` marks the
  supported API surface. A change there is a contract change.

## Verification

- Prefer a focused `pytest` case or a REPL trace over reasoning from style.
- `except Exception` that only logs and continues is best-effort by design; quote
  the log line before reporting it as a swallowed failure.
- A `# noqa` with a reason is a documented exception; read the reason.

## Fixtures

Per-language bindings live under `checks/fixtures/<check_id>/python/`. A check
that declares python must have a binding or a ledger entry in
`tests/test_language_coverage.py`.
