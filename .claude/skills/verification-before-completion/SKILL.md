---
name: verification-before-completion
description: Verify changes are complete and correct before declaring success
---

# Verification Before Completion

> **Use when:** You've made changes and are ready to declare a task complete

**Goal:** Ensure changes actually work, don't break anything, and meet all requirements.

---

## 🎯 The Verification Checklist

Before marking any task as complete, verify:

### ✅ Functionality
- [ ] The feature works as intended
- [ ] All use cases covered
- [ ] Edge cases handled
- [ ] Error cases handled gracefully

### ✅ Tests
- [ ] All existing tests pass
- [ ] New tests added for new functionality
- [ ] Tests cover happy path
- [ ] Tests cover edge cases
- [ ] Tests cover error cases

### ✅ Code Quality
- [ ] Code passes style checks (run the project's lint gate from `AGENTS.md`)
- [ ] Code passes quality gates (run the project's quality gate from `AGENTS.md`)
- [ ] No long functions (over the project's limit)
- [ ] No high complexity (over the project's limit)
- [ ] No deep nesting (over the project's limit)
- [ ] No magic numbers/strings
- [ ] Clear, descriptive naming

### ✅ Security
- [ ] No hardcoded secrets
- [ ] Input validated
- [ ] Output encoded
- [ ] Authorization checks present
- [ ] No SQL injection risks
- [ ] No XSS risks

### ✅ Documentation
- [ ] Public APIs documented
- [ ] Complex logic commented
- [ ] Breaking changes noted
- [ ] README updated if needed

---

## 🔍 Verification Process

### Step 1: Manual Verification
- **Test the feature manually** through the UI/API
- **Try to break it** - test edge cases, invalid inputs
- **Verify integrations** - does it work with other components?

### Step 2: Automated Tests
Run the project's test runner (commands from `AGENTS.md`):
```bash
# Examples — use the actual commands from AGENTS.md
npm test                                    # Node
pytest                                      # Python
bundle exec rspec                           # Ruby
./mvnw test                                 # Java / Spring
```

### Step 3: Static Analysis
```bash
# Run the project's lint / typecheck / style gates from AGENTS.md
npm run lint
npm run typecheck

# Language syntax checks (adapt to the project)
php -l src/file.php       # PHP
tsc --noEmit              # TypeScript
python -m py_compile x.py # Python
```

### Step 4: Security Scan
```bash
# Find potential issues (adapt extensions to the project's languages)
grep -rn "password\|secret\|key\|token" --include="*.{php,js,ts,py,rb,java,go,rs}" .
grep -rn "eval(\|exec(\|system(\|passthru(\|shell_exec(" --include="*.{php,js,ts,py,rb,java,go,rs}" .
grep -rn "SELECT.*\..*\$" --include="*.{php,js,ts,py,rb,java,go,rs}" .
```

### Step 5: Code Review
- **Self-review** using `code-review` skill
- **Check for red flags** (TODOs, debug statements, commented code)
- **Verify against design** (if design doc exists)

---

## 📝 Verification Report

Create a verification report for significant changes:

```markdown
## Verification Report: [Feature Name]

**Date:** [Date]  
**Verifier:** [Name]  
**Changes:** [Link to PR/Commit]

---

### ✅ Passed
- [ ] All tests pass
- [ ] Style checks pass
- [ ] Quality gates pass
- [ ] Manual testing successful
- [ ] Security scan clean

### ⚠️ Issues Found
[List any issues found and how they were addressed]

### 📊 Metrics
- Tests run: [X]
- Tests passed: [X]
- Tests failed: [X]
- Code coverage: [X]%
- Complexity violations: [X]

### 🎯 Conclusion
**[✅ PASS]** - Ready to merge  
**[❌ FAIL]** - Issues found, needs fixes

---

### 🔄 Next Steps
- [ ] Address any failed verifications
- [ ] Request code review
- [ ] Merge if all checks pass
```

---

## 🚨 When to Use This Skill

Use **BEFORE** declaring any of these complete:
- A feature implementation
- A bug fix
- A refactoring
- A configuration change
- A deployment

**Rule of thumb:** If you're about to say "I'm done," run verification first.

---

## ❌ Common Mistakes

| Mistake | Fix |
|---------|-----|
| Skipping tests | Always run tests |
| Not testing edge cases | Test the boundaries |
| Ignoring warnings | Fix style/quality issues |
| Assuming it works | Verify manually |
| Not documenting | Add docs for new features |

---

## 🎯 Quick Verification Commands

Create a `verify.sh` script:

```bash
#!/bin/bash
set -e

echo "=== Running Verification ==="
echo

# 1. Tests (command from AGENTS.md)
echo "🧪 Running tests..."
npm test || { echo "❌ Tests failed"; exit 1; }
echo "✅ Tests passed"

# 2. Style (command from AGENTS.md)
echo "🎨 Checking style..."
npm run lint || { echo "❌ Style issues found"; exit 1; }
echo "✅ Style clean"

# 3. Quality (command from AGENTS.md)
echo "📊 Checking quality..."
npm run typecheck || { echo "❌ Quality issues found"; exit 1; }
echo "✅ Quality clean"

# 4. Security
echo "🔒 Running security scan..."
grep -rn "password\|secret\|key\|token" --include="*.{php,js,ts,py,rb,java,go,rs}" . > /tmp/security-scan.txt 2>&1 || true
if [ -s /tmp/security-scan.txt ]; then
    echo "⚠️  Potential secrets found:"
    cat /tmp/security-scan.txt
    # Don't fail, just warn
fi
echo "✅ Security scan complete"

echo
echo "🎉 All verifications passed!"
```

---

## 📚 Related Skills

- **code-review** - For detailed code review
- **security-audit** - For thorough security checks
- **code-quality** - For quality standards
- **test-driven-development** - For test-first approach
- **systematic-debugging** - For fixing issues
