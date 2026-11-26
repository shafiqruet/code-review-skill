---
name: brainstorming
description: "You MUST use this before any creative work - creating features, building components, adding functionality, or modifying behavior. Explores user intent, requirements and design before implementation."
---

# Brainstorming: Ideas Into Designs

**HARD GATE:** Do NOT invoke any implementation skill, write any code, scaffold any project, or take any implementation action until you have told your human partner what you intend and they have approved it.

---

## Three Paths

Classify the request FIRST, announce the path, then proceed:

### 🎯 Spike
A feasibility question ("can we...", "is it possible...", "quick and dirty is fine")
- **Output:** Answer/recommendation (NOT code you keep)
- **Artifact:** None - report findings in chat
- **Label:** Throw away anything built

**Process:**
1. Explore project context (enough to frame the probe)
2. Present question + probe plan (2-3 sentences)
3. Get approval (a nod is enough)
4. Investigate (as cheaply as correctness allows)
5. Report findings as recommendation

### ✂️ Bounded
Well-scoped change to EXISTING code in this repo
- **Output:** Implementation
- **Artifact:** Short design in chat (no spec file)
- **Gate:** Explicit approval before starting

**Process:**
1. Explore project context (files, docs, recent commits)
2. Ask clarifying questions (one at a time, the ones that matter)
3. Present short design IN CHAT (approach, files touched, testing)
4. **STOP** and wait for explicit "yes"
5. Implement via normal workflow (TDD applies)

### 🏗️ Architectural
New projects, new subsystems, restructuring interfaces
- **Output:** Implementation plan → code
- **Artifact:** Written spec document
- **Gate:** User review of spec before implementation

**Process:**
1. Explore project context
2. Offer visual companion JUST-IN-TIME (not upfront)
3. Ask clarifying questions (one at a time)
4. Propose 2-3 approaches with trade-offs
5. Present design in sections (ask for approval after each)
6. Write design doc to `.claude/specs/YYYY-MM-DD-<topic>-design.md`
7. Spec self-review (check for placeholders, contradictions, ambiguity)
8. User reviews written spec
9. Invoke **writing-plans** skill

**When in doubt:** Take the heavier path. Hidden complexity discovered mid-task upgrades the path.

---

## 🚨 Anti-Patterns

| ❌ Thought | ✅ Reality |
|-----------|------------|
| "Too simple to need design" | Simple = short design, not no design. 2 sentences + approval. |
| "I'll call it bounded and skip spec" | Reaching for label to skip work = doubt → take heavier path |
| "Obvious, start while they read" | Gate is APPROVAL, not design length. Present, STOP, wait for yes. |
| "I know this app type, so bounded" | Bounded measures REPO, not familiarity. New project = architectural. |
| "Spike works, keep the code" | Spike output = answer. Keeping code = new request → classify it. |
| "It grew, but almost done" | Hidden complexity → STOP, upgrade path, say so. |
| "They approved spike, follow-up is ok" | Each task = own classification + own approval. |

---

## 📝 Design Requirements

### For ALL Paths:
- Present intent
- Get approval
- **NO implementation before approval**

### Design Presentation
- Scale to complexity: few sentences → 200-300 words
- Ask after each section: "Does this look right so far?"
- Cover: architecture, components, data flow, error handling, testing

### Design Principles
- **YAGNI:** You Aren't Gonna Need It - remove unnecessary features
- **DRY:** Don't Repeat Yourself
- **Single Responsibility:** One thing per component
- **Clear boundaries:** Understandable interfaces, hidden implementation
- **Testable:** Can test each unit independently

---

## 🔍 Context Exploration

### For Existing Codebases:
1. Review current structure before proposing changes
2. Follow existing patterns
3. Include targeted improvements for problems affecting the work
4. **Don't** propose unrelated refactoring

### Questions to Ask:
- What problem are we solving?
- What does success look like?
- What constraints exist? (time, technical, business)
- What are the edge cases?
- How will we know it's done?
- What could go wrong?

---

## 🎯 After Design

### Spike:
- Report recommendation
- Label anything built as throwaway

### Bounded:
- Proceed with implementation
- Normal development workflow applies
- TDD recommended

### Architectural:
1. Write spec document
2. Commit to git
3. User reviews spec
4. Only then: invoke **writing-plans** skill

---

## 💡 Red Flags During Brainstorming

- Request describes multiple independent subsystems
- "Build a platform with X, Y, Z" → needs decomposition first
- User can't clearly articulate the problem
- Scope is "whatever it takes to solve this"
- No clear success criteria

**Action:** Flag immediately, help decompose, then brainstorm first sub-project.

---

## 📊 Quick Decision Tree

```
Is it a question?
  │
  ├─ Yes → Spike path
  │
  No → Does existing code for this flow exist in THIS repo?
  │
  ├─ Yes → Bounded path
  │
  No → Multiple independent subsystems?
  │
  ├─ Yes → Decompose first, then Architectural for each
  │
  No → Architectural path
```

---

## 📚 Related Skills

- **writing-plans** - Next step for Architectural path
- **test-driven-development** - Use during implementation
- **systematic-debugging** - For investigating issues during spike
