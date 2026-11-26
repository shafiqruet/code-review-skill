---
name: systematic-debugging
description: Use when encountering any bug, test failure, or unexpected behavior, before proposing fixes
---

# Systematic Debugging

> **IRON LAW:** NO FIXES WITHOUT ROOT CAUSE INVESTIGATION FIRST

If you haven't completed Phase 1, you **cannot** propose fixes.

---

## When to Use

**ALWAYS** for:
- Test failures
- Bugs in production
- Unexpected behavior
- Performance problems
- Build failures
- Integration issues

**ESPECIALLY** when:
- Under time pressure (emergencies make guessing tempting)
- "Just one quick fix" seems obvious
- Already tried multiple fixes
- Previous fix didn't work
- Don't fully understand the issue

---

## ❌ NEVER Skip When

- Issue seems simple (simple bugs have root causes)
- In a hurry (systematic is FASTER than thrashing)
- Manager wants it fixed NOW
- You're "pretty sure" you know the fix

---

## 🎯 The Four Phases

### Phase 1: Root Cause Investigation (MANDATORY)

**BEFORE attempting ANY fix:**

1. **Read Error Messages Carefully**
   - Don't skip past errors or warnings
   - They often contain the exact solution
   - Read stack traces COMPLETELY
   - Note line numbers, file paths, error codes

2. **Reproduce Consistently**
   - Can you trigger it reliably?
   - What are the EXACT steps?
   - Does it happen EVERY time?
   - If not reproducible → gather more data, **DON'T GUESS**

3. **Check Recent Changes**
   - What changed that could cause this?
   - `git log --oneline -10`
   - `git diff HEAD~5`
   - New dependencies? Config changes?

4. **Gather Evidence**
   - Add logging/tracing at component boundaries
   - Log input data to each component
   - Log output data from each component
   - Verify environment/config propagation
   - Run once to gather evidence showing WHERE it breaks
   - Then analyze evidence to identify failing component
   - Then investigate that specific component

5. **Trace Data Flow Backward**
   - Where does bad value originate?
   - What called this with bad value?
   - Keep tracing up until you find the source
   - **Fix at source, NOT at symptom**

### Phase 2: Pattern Analysis

1. **Find Working Examples**
   - Locate similar working code in same codebase
   - What works that's similar to what's broken?

2. **Compare Against References**
   - Read reference implementation COMPLETELY
   - Don't skim - read every line
   - Understand the pattern fully before applying

3. **Identify Differences**
   - What's different between working and broken?
   - List EVERY difference, however small
   - Don't assume "that can't matter"

4. **Understand Dependencies**
   - What other components does this need?
   - What settings, config, environment?
   - What assumptions does it make?

### Phase 3: Hypothesis and Testing

**Scientific method:**

1. **Form Single Hypothesis**
   - "I think X is the root cause because Y"
   - Write it down
   - Be SPECIFIC, not vague

2. **Test Minimally**
   - Make the SMALLEST possible change to test
   - One variable at a time
   - Don't fix multiple things at once

3. **Verify Before Continuing**
   - Did it work? → Phase 4
   - Didn't work? → Form NEW hypothesis
   - DON'T add more fixes on top

4. **When You Don't Know**
   - Say "I don't understand X"
   - Don't pretend to know
   - Ask for help
   - Research more

### Phase 4: Implementation

**Fix the root cause, NOT the symptom:**

1. **Create Failing Test Case**
   - Simplest possible reproduction
   - Automated test if possible
   - One-off test script if no framework
   - **MUST have before fixing**

2. **Implement Single Fix**
   - Address ONLY the root cause identified
   - ONE change at a time
   - No "while I'm here" improvements
   - No bundled refactoring

3. **Verify Fix**
   - Test passes now?
   - No other tests broken?
   - Issue actually resolved?

4. **If Fix Doesn't Work**
   - STOP
   - Count: How many fixes have you tried?
   - If < 3: Return to Phase 1
   - **If ≥ 3: STOP - Question the architecture**

---

## 🚨 RED FLAGS - STOP IMMEDIATELY

**If you catch yourself thinking:**
- ❌ "Quick fix for now, investigate later"
- ❌ "Just try changing X and see if it works"
- ❌ "Add multiple changes, run tests"
- ❌ "Skip the test, I'll manually verify"
- ❌ "It's probably X, let me fix that"
- ❌ "I don't fully understand but this might work"
- ❌ "One more fix attempt" (after already tried 2+)
- ❌ Each fix reveals new problem in different place

**✅ ACTION: STOP. Return to Phase 1.**

---

## 🎯 3+ Fixes Failed = Architecture Problem

**Pattern indicating architectural issue:**
- Each fix reveals new shared state/coupling/problem in different place
- Fixes require "massive refactoring" to implement
- Each fix creates new symptoms elsewhere

**STOP and question fundamentals:**
- Is this pattern fundamentally sound?
- Are we "sticking with it through sheer inertia"?
- Should we refactor architecture vs. continue fixing symptoms?

**DISCUSS with human partner before attempting more fixes.**

---

## 🔄 Quick Reference

| Phase | Activities | Success Criteria |
|-------|------------|------------------|
| **1. Root Cause** | Read errors, reproduce, check changes, gather evidence | Understand WHAT and WHY |
| **2. Pattern** | Find working examples, compare | Identify differences |
| **3. Hypothesis** | Form theory, test minimally | Confirmed or new hypothesis |
| **4. Implementation** | Create test, fix, verify | Bug resolved, tests pass |

---

## 🎯 Common Rationalizations

| Excuse | Reality |
|-------|---------|
| "Simple, don't need process" | Process is FAST for simple bugs |
| "Emergency, no time" | Systematic is FASTER than guessing |
| "Just try this first" | First fix sets the pattern. Do it right. |
| "I'll test after" | Untested fixes don't stick |
| "Multiple fixes at once" | Can't isolate what worked. Causes new bugs. |
| "Reference too long" | Partial understanding = bugs. Read it. |

---

## 🛠 Debugging Commands

```bash
# Check recent changes
git log --oneline -10
git diff HEAD~5
git status

# Find where variable is set (adapt extension to the language)
grep -rn "variable_name" --include="*.{php,js,ts,py,rb,java,go,rs}"

# Check error logs (paths are language/framework specific)
tail -n 100 /var/log/application.log

# Framework-specific tooling (examples — use the project's actual commands)
php -l filename.php        # PHP syntax check
tsc --noEmit               # TypeScript check
python -m py_compile x.py  # Python syntax check
cargo check                # Rust check
go vet ./...               # Go vet
```

---

## 📚 Related Skills

- **test-driven-development** - Write failing test first (Phase 4.1)
- **verification-before-completion** - Ensure it's actually fixed
- **subagent-driven-development** - Use subagents for complex debugging
