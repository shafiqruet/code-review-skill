---
description: Fix a bug, error, or failed test in this Spring Boot repo following the project's conventions.
---

Investigate and fix the issue described in the prompt. Follow the repo's load-bearing rules in `AGENTS.md`, especially:

1. **Debug first, fix second.** Use `systematic-debugging` before proposing a fix. Reproduce the failure, read the relevant code, and name the root cause before touching code. Start from the controller → service → repository → entity layers in `com.khansoft.adminusers`.
2. **Match the layering.** Controllers (`controllers/`) handle HTTP/REST only; business logic lives in `services/` (+ `services/impl/`); persistence is Spring Data JPA in `repositories/`; JPA entities in `entities/`. Do not put HTTP concerns in services or SQL in controllers. Follow existing `ResponseBuilder`/`RestApiError` response patterns.
3. **Keep functions small and focused.** Preserve the existing style (constructor/setter injection, `@Service`/`@Repository`, `@RestController`). Prefer existing utility classes (`util/`) and constants (`util/constraint/`) over new ones where they already apply.
4. **Never hardcode secrets or config.** Config values come from the environment (`.env*` is ignored; only `.example` files are tracked). Derive names from `getenv`/`getEnv` call sites; never paste credential values.
5. **Respect the quality gate.** There is no separate lint gate in this repo — the gate is that the build and tests pass. Run `./mvnw test` and keep existing tests green; add tests covering new or changed behavior.

When you have a fix:

- Write or update a JUnit 5 test (Mockito + MockMvc as used in `src/test/java`) that reproduces the bug and would fail if the bug regressed. Test behavior/outcomes, not implementation details.
- Run the test gate: `./mvnw test` (or `./mvnw -Dtest=YourTest test` for a single class). Do not claim "tests pass" if any were skipped or fail.
- Report: root cause, the fix, the test, and the gate result. If any test fails or is skipped, say so explicitly.