---
name: receiving-code-review
description: Handle feedback from code reviews professionally and effectively
---

# Receiving Code Review

> **Use when:** You've received feedback on your PR/MR and need to respond

**Goal:** Address feedback professionally, improve code quality, and get changes merged efficiently.

---

## 🎯 Mindset

### ✅ Good Mindset
- **Feedback is a gift** - Reviewers are helping you improve
- **Not personal** - It's about the code, not you
- **Collaborative** - We're on the same team
- **Learning opportunity** - Every review teaches you something

### ❌ Bad Mindset
- **Defensive** - "But it works!"
- **Argumentative** - Arguing about style preferences
- **Dismissive** - Ignoring feedback
- **Passive** - Not responding to questions

---

## 📋 Feedback Handling Process

### Step 1: Read Carefully
- Read ALL feedback before responding
- Understand what each comment is asking for
- Group related comments together
- Identify blocking vs. non-blocking issues

### Step 2: Categorize Feedback

| Type | Emoji | Response |
|------|-------|----------|
| **Blocking** | 🔴 | Must fix before merge |
| **Important** | 🟡 | Should fix, discuss if disagree |
| **Nitpick** | 🟢 | Nice to have, non-blocking |
| **Suggestion** | 💡 | Alternative approach |
| **Question** | ❓ | Needs clarification |
| **Praise** | 🎉 | Acknowledge |

### Step 3: Respond to Each Comment

#### For 🔴 Blocking Issues
```
✅ **Fixed** - [describe what you did]
```
OR if you disagree:
```
❓ **Question** - [explain why you think it's not needed]
```

#### For 🟡 Important Issues
```
✅ **Fixed** - [describe what you did]
```
OR
```
💬 **Discussion** - [explain alternative approach]
```

#### For 🟢 Nitpicks
```
✅ **Fixed** - [if you agree]
```
OR
```
🙏 **Thanks, but leaving as-is** - [brief reason]
```

#### For ❓ Questions
```
💬 **Answer** - [clear, direct answer]
```

#### For 💡 Suggestions
```
✅ **Implemented** - [if you agree]
```
OR
```
🙏 **Thanks, noted for future** - [if not now]
```

#### For 🎉 Praise
```
🙏 **Thank you!**
```

---

## 📝 Response Templates

### Single Comment Response
```
Thanks for catching that! Fixed in commit [abc123].
```

### Multiple Comments Response
```
Thanks for the thorough review! I've addressed all feedback:

- 🔴 **Blocking**: [list fixed items]
- 🟡 **Important**: [list fixed items]
- 🟢 **Nits**: [list fixed or acknowledged items]

Please let me know if you'd like any changes to the approach I took.
```

### Disagreeing with Feedback
```
I appreciate the suggestion! I chose [my approach] because [reason]. 
However, I'm open to discussion if you think [their approach] would be better for [specific reason].
```

---

## 🔄 Addressing Feedback

### For Code Changes
1. **Make the change** in a new commit
2. **Reference the comment** in commit message:
   ```
   Fix: Address PR feedback about X
   
   - Changed Y to Z as suggested
   - Added validation for A
   ```
3. **Update the PR description** if scope changed

### For Discussion Points
1. **Acknowledge** the comment
2. **Explain your reasoning**
3. **Ask for clarification** if needed
4. **Escalate** if you can't resolve

---

## 📊 Handling Different Feedback Types

### Security Issues (🔴 Always Blocking)
- **Action:** Fix immediately
- **Response:** "Fixed in [commit] - added input validation/parameterized queries/etc."
- **Verify:** Run security checks again

### Logic Errors (🔴 Usually Blocking)
- **Action:** Fix with tests
- **Response:** "Fixed in [commit] - added test case for edge scenario"
- **Verify:** Tests pass

### Performance Issues (🟡 Usually Important)
- **Action:** Optimize if significant
- **Response:** "Optimized in [commit] - reduced from O(n²) to O(n)"
- **Verify:** Performance tests pass

### Style Issues (🟢 Usually Nit)
- **Action:** Fix if quick, otherwise acknowledge
- **Response:** "Fixed" or "Will address in follow-up PR"
- **Verify:** Style checks pass

---

## 🎯 After Addressing Feedback

1. **Check all tests pass** (run the project's gates from `AGENTS.md`)
   ```bash
   # Examples — use the actual commands from AGENTS.md
   npm test
   npm run lint
   npm run typecheck
   ```

2. **Re-request review**
   ```
   @reviewer - I've addressed all feedback. Ready for re-review!
   ```

3. **Thank the reviewer**
   ```
   Thank you for the thorough review! Your feedback significantly improved the code.
   ```

---

## ⚠️ Red Flags in Feedback

| Feedback Pattern | What It Means | Your Response |
|------------------|---------------|---------------|
| "Why not X?" | Suggesting alternative | Explain your choice |
| "This seems complex" | Over-engineered | Simplify or explain |
| "I don't understand" | Poor documentation | Add comments/docs |
| "This breaks Y" | Unintended side effect | Fix or revert |
| "Needs tests" | Missing coverage | Add tests |

---

## 📈 Continuous Improvement

After each review:
1. **Reflect** on feedback patterns
2. **Identify** recurring issues in your code
3. **Improve** your development process
4. **Apply** lessons to future work

---

## 📚 Related Skills

- **requesting-code-review** - For requesting reviews
- **code-review** - For self-reviewing your code
- **test-driven-development** - For writing tests
- **writing-plans** - For better planning
