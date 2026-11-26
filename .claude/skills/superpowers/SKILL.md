---
name: superpowers
description: >
  Professional development workflow framework for AI coding agents. Structured approach to building reliable software.
tools: Read, Grep, Glob, Bash
---

# Superpowers: Professional Development Workflow

> **Superpowers** is a composable workflow framework for AI coding agents. It enforces a structured, plan-before-code approach that mirrors senior engineer practices.

Follow this workflow for **every** development task:

---

## 🎯 Phase 1: Understand the Problem (10-20% of time)

### Step 1: Gather Context
- Read the ticket/issue description carefully
- Identify the **actual problem** vs. requested solution
- Ask clarifying questions if ambiguous
- Review related code, tests, and documentation

### Step 2: Define Success Criteria
- What does "done" look like?
- What are the acceptance criteria?
- What tests must pass?
- What edge cases must be handled?

### Step 3: Identify Constraints
- Time constraints
- Technical constraints (dependencies, compatibility)
- Business constraints (regulations, policies)
- Performance requirements

**Deliverable:** Clear problem statement + success criteria

---

## 📝 Phase 2: Write a Plan (10-15% of time)

### Step 4: Brainstorm Solutions
- List 3-5 possible approaches
- Evaluate pros/cons of each
- Consider trade-offs (speed vs. maintainability, simplicity vs. flexibility)

### Step 5: Select Best Approach
- Choose based on constraints and success criteria
- Justify the decision

### Step 6: Create Implementation Plan
Write a **numbered plan** with:
```markdown
## Plan

1. [Task 1] Description
   - Subtask A
   - Subtask B
   
2. [Task 2] Description
   - Subtask A
   
3. [Task 3] Description
```

**Deliverable:** Numbered plan with tasks and subtasks

---

## 💻 Phase 3: Execute the Plan (50-60% of time)

### Step 7: Implement Incrementally
- Work on **one task at a time** from the plan
- Commit after each logical task
- Run tests after each change

### Step 8: Test-Driven Development (TDD)
For each feature:
1. **RED**: Write a failing test first
2. **GREEN**: Write minimal code to pass the test
3. **REFACTOR**: Improve the code while keeping tests passing

### Step 9: Verify Each Step
- Does this solve the problem?
- Does it meet the success criteria?
- Are all tests passing?
- Is the code clean and maintainable?

**Deliverable:** Working implementation with tests

---

## 🔍 Phase 4: Review & Validate (10-15% of time)

### Step 10: Code Review
- **Security:** Check for vulnerabilities
- **Logic:** Verify correctness
- **Performance:** Look for bottlenecks
- **Style:** Ensure consistency

### Step 11: Request Human Review
Present your changes with:
```markdown
## Summary
- What was changed
- Why it was changed
- What was tested
- Any open questions
```

### Step 12: Incorporate Feedback
- Address all review comments
- Update tests if needed
- Document decisions

**Deliverable:** Approved, tested, documented changes

---

## 🎉 Phase 5: Complete & Deploy (5-10% of time)

### Step 13: Final Verification
- All tests pass
- All success criteria met
- No breaking changes
- Documentation updated

### Step 14: Deploy
- Follow deployment checklist
- Monitor after deployment
- Rollback plan in place

### Step 15: Retrospective
- What went well?
- What could be improved?
- Lessons learned

**Deliverable:** Deployed feature + retrospective notes

---

## 📋 Superpowers Sub-Skills

Use these specialized skills when needed:

### Brainstorming
- Generate multiple solutions before committing to one
- Consider unconventional approaches
- Evaluate trade-offs systematically

### Systematic Debugging
1. Reproduce the issue
2. Isolate the problem (binary search, divide and conquer)
3. Form hypotheses
4. Test each hypothesis
5. Fix the root cause, not symptoms

### Writing and Executing Plans
- Break down complex tasks
- Estimate effort for each step
- Identify dependencies between tasks
- Update plan as you learn more

### Subagent-Driven Development
- Delegate specific tasks to specialized subagents
- Define clear interfaces between subagents
- Verify each subagent's work

### Requesting and Receiving Code Review
- Present changes clearly
- Explain the "why" not just the "what"
- Respond to feedback professionally
- Iterate until approval

---

## 🎯 Golden Rules

1. **Plan before code** - Always write a plan for non-trivial tasks
2. **Test first** - TDD produces better, more maintainable code
3. **Small commits** - One logical change per commit
4. **Verify often** - Run tests after every change
5. **Document decisions** - Future you (and others) will thank you
6. **Ask for help** - When stuck for >30 minutes, ask
7. **Leave it better** - Improve code you touch, even if not the main task

---

## 📊 Time Allocation (Rough Guide)

| Phase | Time % | Key Activities |
|-------|--------|----------------|
| Understand | 10-20% | Read, ask questions, define success |
| Plan | 10-15% | Brainstorm, decide, write plan |
| Execute | 50-60% | Implement, test, verify |
| Review | 10-15% | Self-review, request review, incorporate feedback |
| Complete | 5-10% | Final checks, deploy, retrospective |

---

## 💡 When to Use Superpowers

**Use for:**
- New features
- Bug fixes
- Refactoring
- Complex problems
- Any task > 30 minutes

**Skip for:**
- Tiny fixes (< 5 lines)
- Obvious changes (typo fixes, config updates)
- Emergency hotfixes (but document after)

---

## 📚 Resources

- [Superpowers GitHub](https://github.com/Superpowers/agent)
- [Professional Development Workflow Guide](https://openclawapi.org/en/blog/2026-03-14-superpowers)
- [TDD Example](https://github.com/Superpowers/agent/tree/main/skills/test-driven-development)
