---
name: requesting-code-review
description: Request human review of your changes before merging
---

# Requesting Code Review

> **Use when:** You have changes ready for review and want a human to approve them

**Goal:** Present your changes clearly so reviewers can quickly understand and provide meaningful feedback.

---

## 📝 Pre-Review Checklist

Before requesting review, ensure:

### Code Quality
- [ ] All existing tests pass
- [ ] New tests added for new functionality
- [ ] Code follows project style (run the project's style gate from `AGENTS.md`)
- [ ] Code meets complexity limits (run the project's quality gate from `AGENTS.md`)
- [ ] No debug statements (`var_dump`, `dd`, `console.log`)
- [ ] No TODO comments (or they reference issues)
- [ ] No commented-out code

### Documentation
- [ ] Public APIs documented
- [ ] README updated if needed
- [ ] Breaking changes noted in CHANGELOG
- [ ] Complex logic has inline comments

### Testing
- [ ] All tests pass
- [ ] Edge cases tested
- [ ] Error cases tested
- [ ] Tests are deterministic

---

## 📋 Review Request Format

Use this structure for your PR/MR description or review request:

```markdown
## [Feature/Bugfix] Title

**Related Issue:** [Link or #123]
**Size:** [Small/Medium/Large] (~X lines changed)
**Type:** [Feature/Bugfix/Refactor/Chore]

---

### 🎯 What
[1-2 sentences describing the change]

### ✅ Why
[Why this change is needed - links to requirements, bugs, etc.]

### 📝 How
[High-level approach taken]

### 🧪 Testing
- [ ] Unit tests added/updated
- [ ] Integration tests added/updated
- [ ] Manual testing performed
- [ ] All existing tests pass

### 📊 Changes Summary
- Files added: [X]
- Files modified: [X]
- Lines added: [X]
- Lines removed: [X]

### 🔍 Key Changes
[Bullet list of 3-5 most important changes]

### ⚠️ Notes
[Anything reviewers should know - breaking changes, temporary workarounds, etc.]

---

## 🎯 How to Present Changes

### For Small Changes (< 200 lines)
Present in PR description with:
- What changed
- Why it changed
- Screenshots if UI changes
- Test coverage info

### For Medium Changes (200-500 lines)
- Use PR template above
- Highlight key files changed
- Explain complex decisions

### For Large Changes (> 500 lines)
- **SPLIT THE PR** if possible
- Use PR template
- Add section for "What didn't change" to help reviewers
- Consider walkthrough meeting

---

## 🔍 Code Presentation Tips

### Good Practices
✅ **Small, focused PRs** - Easier to review, faster to merge
✅ **Clear commit messages** - Each commit does one logical thing
✅ **Atomic commits** - Can be reviewed independently
✅ **Link to design** - Reference design doc if one exists
✅ **Show before/after** - For refactoring, show what changed and why

### Bad Practices
❌ **Mega PRs** - > 1000 lines, mixing multiple features
❌ **Vague descriptions** - "Fixes stuff" or "Improvements"
❌ **No tests** - Changes without test coverage
❌ **Unrelated changes** - Mixing refactoring with new features
❌ **No explanation** - Just "here's the code"

---

## 📊 Reviewer Guidance

Help reviewers by:

1. **Tagging reviewers** appropriately
   - @backend-team for backend changes
   - @frontend-team for UI changes
   - @security-team for auth/security changes

2. **Setting expectations**
   - "This is a draft - feedback welcome"
   - "Ready for review"
   - "Needs security review"

3. **Providing context**
   - Link to related issues
   - Link to design docs
   - Link to previous discussions

---

## 📝 Common Review Request Mistakes

| Mistake | Fix |
|---------|-----|
| "Please review" with no context | Add What/Why/How sections |
| Huge PR with many changes | Split into smaller PRs |
| No tests for new code | Add tests before requesting review |
| Breaking changes undocumented | Document in CHANGELOG |
| Vague commit messages | Use imperative mood: "Add X", "Fix Y" |

---

## 🎯 After Requesting Review

1. **Monitor for questions** - Respond promptly
2. **Address feedback** - Don't argue, discuss
3. **Update PR** - Fix issues, don't just explain
4. **Re-request review** - When ready for re-review
5. **Thank reviewers** - Acknowledge their time

---

## 📚 Related Skills

- **brainstorming** - For understanding requirements
- **writing-plans** - For creating implementation plans
- **receiving-code-review** - For handling review feedback
- **code-review** - For self-review before requesting
