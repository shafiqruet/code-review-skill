---
name: code-quality
description: >
  Enforce coding standards, best practices, and maintainability guidelines across the codebase.
tools: Read, Grep, Glob, Bash
---

# Code Quality Skill

Ensure code meets quality standards before merging. Run these checks in order.

## 1. Static Analysis (Automated)

Run the project's automated quality gates. The exact commands live in **`AGENTS.md` → Commands** — read them there, do not guess. If CI exists, run the same gates CI runs, locally.

```bash
# Example (PHP project) — your real commands come from AGENTS.md
composer run coding-style:check      # Coding style lint
composer run code-quality:check      # Complexity limits
```

```bash
# Example (Node/TS project)
npm run lint
npm run typecheck
```

## 2. Complexity Limits

Enforce the project's configured maximums (from AGENTS.md / its lint config). Common defaults:
- **Function length:** 50 code lines max (comments don't count)
- **Cyclomatic complexity:** 8 max
- **Nesting depth:** 4 max
- **Parameters:** 4 max (use objects/arrays for more)

## 3. Code Structure Checks

### Single Responsibility Principle
- [ ] Each class has ONE clear purpose
- [ ] Each function does ONE thing
- [ ] Functions are named as verbs (actions)
- [ ] Classes are named as nouns (entities)

### DRY (Don't Repeat Yourself)
- [ ] No duplicate code blocks
- [ ] Common logic extracted to functions/classes
- [ ] Constants defined once (not magic numbers)

### SOLID Principles
- **S**ingle Responsibility: One class, one job
- **O**pen/Closed: Open for extension, closed for modification
- **L**iskov Substitution: Subtypes must be substitutable
- **I**nterface Segregation: Small, focused interfaces
- **D**ependency Inversion: Depend on abstractions, not concretions

## 4. Readability Standards

### Naming
- [ ] Variables: `camelCase` or `snake_case` (match project style)
- [ ] Functions: `verbNoun()` (e.g., `calculateTotal()`)
- [ ] Classes: `PascalCase` (e.g., `UserService`)
- [ ] Constants: `UPPER_SNAKE_CASE`
- [ ] Booleans: Prefix with `is`, `has`, `can`, `should`
- [ ] Avoid abbreviations (unless widely known like `id`, `db`)

### Comments
- [ ] Code should be self-documenting first
- [ ] Comments explain WHY, not WHAT
- [ ] TODO comments include issue/task reference
- [ ] No commented-out code (delete it)

### Formatting
- [ ] Consistent indentation (spaces vs tabs)
- [ ] Consistent brace style
- [ ] Line length < 120 characters
- [ ] Related code grouped together

## 5. Testing Standards

### Coverage
- [ ] Unit tests for all new functionality
- [ ] Tests cover happy path AND edge cases
- [ ] Tests are fast (< 100ms each)
- [ ] Tests are deterministic (no randomness)

### Quality
- [ ] Tests follow Arrange-Act-Assert pattern
- [ ] Each test has one assertion
- [ ] Test names describe behavior (`testAddsItemToCart` not `test1`)
- [ ] No production code in test files

## 6. Performance Considerations

- [ ] No N+1 queries (use eager loading)
- [ ] No queries in loops
- [ ] Cache expensive operations
- [ ] Use efficient data structures
- [ ] Avoid premature optimization

## 7. Error Handling

- [ ] All errors are caught and handled
- [ ] Error messages are user-friendly (not technical)
- [ ] Errors are logged with context
- [ ] Failures don't leak sensitive information
- [ ] Retry logic for transient errors

## 8. Documentation

- [ ] Functions > 10 lines have docblocks
- [ ] Public APIs are documented
- [ ] Complex algorithms have inline comments
- [ ] Breaking changes documented in CHANGELOG

## Automated Checks Script

Create a `check-quality.sh` script in the project, wired to the gates from `AGENTS.md`:

```bash
#!/bin/bash
set -e

echo "Running code quality checks..."

# 1. Coding style  (name/command from AGENTS.md)
echo "\n=== Coding Style ==="
npm run lint || exit 1

# 2. Code quality (complexity / typecheck)
echo "\n=== Code Quality Metrics ==="
npm run typecheck || exit 1

# 3. Find long functions (example; adapt to the language)
echo "\n=== Long Functions (>50 lines) ==="
grep -r "function " --include="*.{php,ts,js,py,rb,java}" . | \
  while read line; do
    file=$(echo $line | cut -d: -f1)
    func=$(echo $line | grep -oP 'function \w+')
    lines=$(sed -n "/$func/,/^}/p" $file | wc -l)
    [ $lines -gt 55 ] && echo "$file: $func ($lines lines)"
  done || true

echo "\n✅ All quality checks passed!"
```

## Quality Gate Summary

| Check | Command (from AGENTS.md) | Max Allowed |
|-------|---------|--------------|
| Coding Style | project lint gate | 0 warnings |
| Code Quality | project quality gate | 0 violations |
| Function Length | manual/automated | per project config |
| Complexity | per project tooling | per project config |
| Nesting Depth | per project tooling | per project config |
| Test Coverage | project test runner | project target |
