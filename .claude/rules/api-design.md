---
paths:
  - "**/controllers/**"
  - "**/routes/**"
  - "**/api/**"
  - "**/src/**/*Controller.*"
  - "**/app/api/**"
  - "**/*Api.*"
  - "**/http/**"
---

# API design conventions (any language / framework)

## Purpose

Endpoints are contracts. Consumers — other teams, agents, mobile apps, third parties — depend on shape, status codes, and error semantics. Consistency beats cleverness.

## Non-negotiables

- **REST for resource APIs.** Nouns, not verbs: `POST /users`, `PATCH /users/{id}`. Use HTTP methods for intent; only fall back to custom actions for non-CRUD operations.
- **Resource naming.** Plural nouns, kebab-case paths, no trailing slashes, no verbs in URLs. IDs live in the path, not the query string.
- **Status codes say the outcome.** `2xx` success, `400` malformed input, `401` unauthenticated, `403` unauthorized, `404` missing, `409` conflict, `422` validation, `429` rate-limited, `5xx` server fault. Never return `200` with an error body.
- **One consistent error shape.** Every error returns the same envelope, e.g. `{ "error": { "code": "...", "message": "...", "details": [...] } }`. No leaking stack traces, SQL, or secrets.
- **Versioning strategy is explicit.** Path-version (`/v1/`) unless the project has an established header/date strategy. Pick one and record it here.
- **Input validation at the boundary.** Validate request bodies against a schema (DTO/validation rules); reject unknown or malformed fields with `422` and field-level details.
- **Pagination for collections.** Default size, max size, and cursor/page semantics documented in `AGENTS.md` or this file.
- **No breaking changes without notice.** Renaming fields, changing types, or removing endpoints is a version bump or a documented migration, never a silent edit.

## Response shape

- JSON by default; wrap collections in an envelope (`{ "data": [...], "meta": { "total": ... } }`) or use bare arrays per project convention — pick one, state it here.
- Use camelCase or snake_case consistently (match the project's frontend/backend convention).
- Timestamps as ISO 8601 UTC.
- Idempotency keys for state-changing writes where retries are likely (payments, queue pushes).

## Framework mapping (this repo)

```java
// Spring Boot (this repo)
@RestController
@RequestMapping("/v1/users")
```

This repo's controllers live in `controllers/`, expose endpoints via `@GetMapping`/`@PostMapping`/etc., and use path constants from `util/constraint/UrlConstraint.java`. Response envelopes come from `response/ResponseBuilder` / `RestApiError`. See `AGENTS.md` → Architecture and the `controllers/` package for a working example.

## Security

- Auth on every endpoint unless explicitly public; define how (JWT, session, OAuth) per project.
- Authorization checked per resource, not just per route.
- Rate limiting on public endpoints; consistent `429` shape.
- Never log request bodies that may contain secrets.

## Project-specific conventions

- **Auth:** JWT via `config/security/` (`JwtTokenAdminProvider`, `WebSecurity`); public endpoints are explicitly whitelisted. Two-factor auth uses TOTP (`TwoFactorAuthService`).
- **Response envelope:** use `response/ResponseBuilder` and `RestApiError` from this repo — every controller returns through these, giving a consistent `data`/`meta`/`error` shape. Follow existing controller examples rather than inventing a new envelope.
- **Endpoints:** REST controllers under `controllers/`, path constants in `util/constraint/UrlConstraint.java`. Cross-cutting filter behavior comes from `common_service` (`GenericFilterService`).
- **Validation:** request bodies are DTOs in `entities/request/`; establish the validation approach by mirroring existing controllers.