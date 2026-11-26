---
paths:
  - "**/test/**"
  - "**/tests/**"
  - "**/*.test.*"
  - "**/*.spec.*"
  - "**/*Test.*"
  - "**/spec/**"
---

# Testing conventions (any language / framework)

## Purpose

Tests encode **why** behavior matters, not just what it does. A test that cannot fail when the business logic changes is theater.

## Non-negotiables

- **Test intent, not implementation.** Assert on behavior and outcomes, not on internal calls, mocks of everything, or private methods. If the test can only pass by mirroring the code's internals, it verifies nothing.
- **A test must catch regressions.** If the bug it guards reappears, the test must fail. If it can't, rewrite or delete it.
- **Avoid mocking unless unavoidable.** Prefer real collaborators, fakes, and in-memory substitutes. Mock only at true boundaries (network, clock, filesystem, third-party SDKs) where a real call is impossible or nondeterministic.
- **Tests run quietly when they pass.** On failure they emit a short, actionable message naming what broke and the fix — not a wall of output. A failure an agent can't act on is a test bug.
- **Deterministic and fast.** No randomness, no wall-clock dependence, no network in unit tests. Keep the suite runnable in CI and locally with one command (from `AGENTS.md`).
- **One behavior per test.** A focused test names its behavior (`registerUserWithValidEmail`), not its location (`test1`).

## Structure

- Follow the project's Arrange–Act–Assert (Given–When–Then) shape.
- Name tests as behaviors: `testAddsItemToCart`, not `testFunctionality`.
- Group tests by unit/module, mirroring the source layout (`src/UserService` ↔ `tests/UserServiceTest`).

## Coverage

- Unit tests for all new logic: happy path **and** edge/error cases.
- Integration tests for the seams that matter (DB, queue, HTTP API).
- The project's test gate (from `AGENTS.md`) is the pass/fail bar — never declare "tests pass" if any were skipped or marked incomplete.

## Framework mapping (per project)

Each project's real test runner and conventions live in `AGENTS.md` → Commands and this file's project-specific section below. This repo uses Maven with JUnit 5 + Mockito + MockMvc:

```bash
# Spring Boot / Maven (this repo)
./mvnw test
./mvnw -Dtest=SomeTest test   # single class
```

Other stacks, when you encounter them in sibling repos:

```bash
# PHP (Codeception / PHPUnit)
vendor/bin/codecept run
vendor/bin/phpunit

# Python (pytest)
pytest tests/ -x

# Node/JS (jest / vitest)
npm test
npx vitest run

# Ruby (RSpec)
bundle exec rspec
```

## Project-specific conventions

Add per-project rules here (fixture strategy, DB reset, seed data, snapshot testing, e2e stack). Each must encode a real failure or contract, not a style preference.