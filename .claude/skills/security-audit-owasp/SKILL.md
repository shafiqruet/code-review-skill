---
name: security-audit-owasp
description: >
  Comprehensive security audit for codebases, identifying vulnerabilities, risks, and compliance issues.
tools: Read, Grep, Glob, Bash
---

# Security Audit Skill

Perform a thorough security audit following OWASP Top 10 and best practices.

## Audit Scope

### 1. Authentication & Session Management
- [ ] Are passwords hashed with bcrypt/argon2 (not MD5/SHA1)?
- [ ] Are session tokens sufficiently random and long?
- [ ] Is session fixation prevented?
- [ ] Are sessions invalidated on logout?
- [ ] Is there rate limiting on login attempts?
- [ ] Are multi-factor authentication options available?

### 2. Access Control
- [ ] Is authorization checked on every request (not just authentication)?
- [ ] Are there role-based access controls (RBAC)?
- [ ] Can users access other users' data (IDOR - Insecure Direct Object Reference)?
- [ ] Are admin endpoints properly protected?
- [ ] Is there principle of least privilege enforced?

### 3. Input Validation & Sanitization
- [ ] Is all user input validated before processing?
- [ ] Is input validated on both client AND server?
- [ ] Are allow-lists used instead of block-lists?
- [ ] Is output properly encoded based on context (HTML, SQL, JS, URL)?
- [ ] Are file uploads validated (type, size, content)?

### 4. Injection Prevention
- [ ] SQL: Are parameterized queries used (not string concatenation)?
- [ ] OS Command: Is user input never passed to shell commands?
- [ ] LDAP: Are inputs properly escaped?
- [ ] XSS: Is user output properly escaped in HTML contexts?
- [ ] XXE: Is XML parsing configured securely?

### 5. Sensitive Data Exposure
- [ ] Are secrets (API keys, passwords) stored securely (not in code)?
- [ ] Is data encrypted in transit (HTTPS everywhere)?
- [ ] Is sensitive data encrypted at rest?
- [ ] Are error messages generic (not leaking stack traces/DB info)?
- [ ] Are logging configurations excluding sensitive data?

### 6. Security Misconfiguration
- [ ] Are default credentials changed?
- [ ] Are unnecessary services/ports disabled?
- [ ] Are security headers present (CSP, HSTS, X-Frame-Options)?
- [ ] Are directory listings disabled?
- [ ] Is debug mode disabled in production?

### 7. Cryptographic Failures
- [ ] Are strong cryptographic algorithms used (AES-256, RSA-2048+)?
- [ ] Is TLS 1.2+ enforced (not SSLv3, TLS 1.0/1.1)?
- [ ] Are cryptographic keys properly managed (rotation, storage)?
- [ ] Is randomness cryptographically secure (not Math.random())?

### 8. Business Logic Vulnerabilities
- [ ] Can users manipulate prices, quantities, or other business values?
- [ ] Are workflows properly sequential (can't skip steps)?
- [ ] Is there proper validation of business rules?

### 9. Server-Side Request Forgery (SSRF)
- [ ] Are user-supplied URLs validated before fetching?
- [ ] Are internal services protected from external access?

### 10. API Security
- [ ] Is API authentication required?
- [ ] Is there rate limiting on API endpoints?
- [ ] Are API responses properly filtered?
- [ ] Is CORS configured securely?

## Severity Classification

| Severity | Description | Response Time |
|----------|-------------|---------------|
| CRITICAL | Exploitable vulnerability, immediate risk | Fix NOW |
| HIGH | Exploitable with some conditions | Fix within 1 week |
| MEDIUM | Potential vulnerability, requires specific conditions | Fix within 1 month |
| LOW | Security improvement, not directly exploitable | Fix in next cycle |

## Output Format

```markdown
## Security Audit Report

**Project:** [Name]
**Date:** [Date]
**Auditor:** [Agent]
**Scope:** [Files/Endpoints Audited]

### Executive Summary
- Total findings: [X]
- Critical: [X]
- High: [X]
- Medium: [X]
- Low: [X]

### Critical Findings

#### [ID] Title
- **Location:** `file:line`
- **Vulnerability:** [Type]
- **Impact:** [What an attacker could do]
- **Fix:** [Remediation steps]
- **CVSS:** [Score if applicable]

### High Findings
[Same format]

### Recommendations
1. [Priority 1 action]
2. [Priority 2 action]
3. [Priority 3 action]

### Compliance Status
- OWASP Top 10: [X/10 covered]
- [Other standards as applicable]
```

## Quick Commands

Adapt extensions to the project's languages (php, js, ts, py, rb, java...):

```bash
# Find hardcoded secrets
grep -r "password\|secret\|key\|token" --include="*.{php,js,ts,py,rb,java}" .

# Find SQL injection patterns
grep -r "concat\|\.\"\|'\." --include="*.{php,js,ts,py,rb,java}" . | grep -i "select\|insert\|update\|delete"

# Find eval/exec usage
grep -r "eval(\|exec(\|system(\|passthru(\|shell_exec(" --include="*.{php,js,ts,py,rb,java}" .

# Find XSS patterns
grep -r "echo \$_\|print \$_\|innerHTML\s*=" --include="*.{php,js,ts,py,rb,java}" .
```
