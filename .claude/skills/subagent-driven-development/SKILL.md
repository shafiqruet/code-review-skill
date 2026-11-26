---
name: subagent-driven-development
description: Use subagents for parallel, focused development tasks
---

# Subagent-Driven Development

> **Use when:** You have multiple independent tasks that can be worked on in parallel

**Goal:** Delegate specific tasks to specialized subagents to work faster and more reliably.

---

## 🎯 When to Use Subagents

**✅ Use subagents for:**
- Multiple independent tasks
- Complex tasks that benefit from focus
- Tasks requiring different expertise
- Parallelizable work
- Tasks that can be clearly scoped

**❌ Don't use subagents for:**
- Single, simple tasks
- Tasks with many dependencies
- Tasks requiring frequent coordination
- Tasks where you lack clear specifications

---

## 📋 Subagent Workflow

### Step 1: Task Breakdown
1. Review the plan or design
2. Identify tasks that can be done in parallel
3. Group tasks by expertise or file location
4. Ensure each task is independent

### Step 2: Subagent Creation
For each subagent, define:
- **Name:** Clear, descriptive name
- **Task:** Specific, scoped work
- **Files:** Files it will touch
- **Constraints:** Rules it must follow
- **Verification:** How to confirm success

### Step 3: Launch Subagents
Launch each subagent with:
- Clear task definition
- All necessary context
- Constraints and rules
- Verification criteria

### Step 4: Monitor and Coordinate
- Check in on subagents periodically
- Help if they're blocked
- Coordinate if dependencies emerge
- Collect results

### Step 5: Integration
- Merge subagent changes
- Resolve any conflicts
- Run integration tests
- Verify complete solution

---

## 🎯 Subagent Template

```markdown
## Subagent: [Name]

**Task:** [Clear description of what to do]

**Scope:**
- Files to modify: [list]
- Files to create: [list]
- Tests to update: [list]

**Constraints:**
- [Rule 1]
- [Rule 2]
- [Rule 3]

**Verification:**
1. [Test/Check 1]
2. [Test/Check 2]
3. [Test/Check 3]

**Success Criteria:**
- [Criteria 1]
- [Criteria 2]
- [Criteria 3]
```

---

## 📝 Example: Multi-Feature Development

**Scenario:** Building a user management system with authentication, profile, and settings

### Subagent Definitions:

```markdown
## Subagent: Authentication System

**Task:** Implement login/logout functionality

**Scope:**
- Files to modify: `src/controllers/AuthController`, `src/models/User`
- Files to create: `src/forms/LoginForm`
- Tests to update: `tests/AuthTest`

**Constraints:**
- Use the framework's built-in auth components
- Passwords must be hashed with bcrypt/argon2
- Include CSRF protection
- Follow existing code style

**Verification:**
1. Login/logout flow works manually
2. Invalid credentials rejected
3. Session maintained after login
4. All tests pass (command from `AGENTS.md`)

**Success Criteria:**
- Users can login with valid credentials
- Invalid credentials rejected
- Session maintained after login
- CSRF tokens validated
```

```markdown
## Subagent: User Profile

**Task:** Implement user profile management

**Scope:**
- Files to modify: `src/controllers/ProfileController`, `src/models/User`
- Files to create: `src/forms/ProfileForm`, `src/views/profile/*`
- Tests to update: `tests/ProfileTest`

**Constraints:**
- Profile updates require authentication
- Only allow updates to own profile
- Validate all profile fields
- Use existing view layout

**Verification:**
1. Profile page loads for authenticated users
2. Profile updates save correctly
3. Invalid data shows validation errors
4. All tests pass (command from `AGENTS.md`)

**Success Criteria:**
- Users can view their profile
- Users can edit their profile
- Changes persist after save
- Validation errors displayed
```

```markdown
## Subagent: Settings Management

**Task:** Implement user settings

**Scope:**
- Files to modify: `src/models/User`
- Files to create: `src/controllers/SettingsController`, `src/forms/SettingsForm`
- Tests to update: `tests/SettingsTest`

**Constraints:**
- Settings stored in JSON column or preferences table
- Default settings defined
- Changes validated before save

**Verification:**
1. Settings page loads
2. Settings save and persist
3. Invalid settings rejected
4. All tests pass (command from `AGENTS.md`)

**Success Criteria:**
- Users can view settings
- Users can update settings
- Defaults applied for new users
- Settings validated
```

---

## 🔄 Subagent Coordination

### Communication Protocol
- Subagents report progress periodically
- Subagents request help when blocked
- Main agent coordinates between subagents
- All subagents must check in before integration

### Conflict Resolution
If subagents modify the same file:
1. **Last write wins** - If changes are compatible
2. **Manual merge** - If changes conflict
3. **Re-assign** - If one subagent should own it

### Dependency Management
If Task B depends on Task A:
1. Wait for Task A to complete
2. Pass results from A to B
3. Only start B when A is done

---

## 📊 Subagent Status Tracking

Track subagents in a status table:

```markdown
## Subagent Status

| Subagent | Task | Status | Progress | Blocked | Notes |
|----------|------|--------|----------|--------|-------|
| Auth | Login/Logout | ✅ Complete | 100% | No | Ready to merge |
| Profile | User Profile | 🔄 Working | 70% | No | 2/3 tasks done |
| Settings | User Settings | ⏳ Not Started | 0% | Yes | Waiting on Auth |
```

---

## ⚠️ Subagent Red Flags

| Situation | Action |
|-----------|--------|
| Subagent stuck for > 30 min | Offer help or reassign |
| Subagent going off-scope | Redirect with clearer task |
| Subagent violating constraints | Stop and correct |
| Subagent producing low-quality code | Review and provide feedback |
| Dependencies not ready | Pause and wait |

---

## 🎯 Two-Stage Review Process

Each subagent's work goes through:

### Stage 1: Spec Compliance Review
- Did the subagent do what was asked?
- Are all requirements met?
- Are constraints followed?

### Stage 2: Code Quality Review
- Is the code clean?
- Are there tests?
- Does it follow style?
- Are there security issues?

**Both stages must pass before accepting subagent work.**

---

## 📚 Related Skills

- **brainstorming** - For initial design
- **writing-plans** - For task breakdown
- **executing-plans** - For sequential execution
- **test-driven-development** - For subagent implementation
- **code-review** - For reviewing subagent work
