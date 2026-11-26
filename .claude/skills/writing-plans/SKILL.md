---
name: writing-plans
description: Create detailed implementation plans from approved designs
---

# Writing Implementation Plans

> **Use after:** Brainstorming (Architectural path) or when you have an approved design

**Purpose:** Break down complex work into bite-sized tasks that can be executed reliably.

---

## 📝 Plan Structure

Create a numbered plan with this structure:

```markdown
## Implementation Plan: [Feature Name]

**Design:** [Link to design doc]
**Date:** [Date]
**Estimated Effort:** [X hours/days]

---

### Tasks

1. **[Task Title]** - [1-2 sentence description]
   - **File:** `path/to/file` (adapt to project structure)
   - **Action:** [what to do]
   - **Verification:** [how to verify it works]
   - **Estimate:** [X minutes]
   - **Dependencies:** [list any dependencies]

2. **[Task Title]**
   - **File:** `path/to/another-file`
   - **Action:** [what to do]
   - **Verification:** [tests/commands to run]
   - **Estimate:** [X minutes]
   - **Dependencies:** [prerequisites]

---

### Execution Order

[List tasks in order, noting any parallel work]

### Success Criteria

- [ ] All tasks complete
- [ ] All tests pass
- [ ] Design requirements met
- [ ] Code reviewed
```

---

## 🎯 Task Characteristics

Each task should:
- **Take 2-5 minutes** for a human to review
- **Have clear verification** (test, command, or manual check)
- **Be atomic** (one logical change)
- **Have clear file paths** (where the change goes)
- **Include complete code** (when possible)

---

## 📋 Step-by-Step Process

### Step 1: Review Design
- Re-read the approved design document
- Identify all components to build
- Note dependencies between components

### Step 2: Decompose into Tasks
- Break each component into small tasks
- Each task = one logical unit of work
- Group related tasks together
- Identify parallelizable work

### Step 3: Define Each Task
For each task, specify:
- **Title:** Clear, action-oriented name
- **File:** Exact file path
- **Action:** What to implement
- **Verification:** How to confirm it works
- **Estimate:** Time estimate
- **Dependencies:** What must be done first

### Step 4: Order Tasks
- Dependencies first (A before B)
- Foundation before features
- Tests with implementation
- Group by file when possible

### Step 5: Review Plan
- Does every task have clear verification?
- Are estimates reasonable?
- Are dependencies correct?
- Can tasks be parallelized?

### Step 6: Get Approval
Present plan to human partner:
> "Here's the implementation plan for [feature]. It has [X] tasks, estimated [Y] hours. Does this look right?"

---

## 🎯 Example Plan

> **Note:** Adapt file paths and verification commands to the project's actual stack — the plan structure is what matters.

```markdown
## Implementation Plan: User Authentication

**Design:** .claude/specs/2026-08-20-auth-design.md
**Date:** 2026-08-20
**Estimated Effort:** 4 hours

---

### Tasks

#### 1. Create User Model/Entity
- **File:** `src/models/User.java` | `models/user.rb` | `app/Models/User.php` | `src/models/User.ts`
- **Action:** Create model with name, email, password_hash fields
- **Verification:** Model instantiates, schema/migration creates table
- **Estimate:** 15 minutes
- **Dependencies:** None

#### 2. Create Migration/Schema
- **File:** `migrations/001_create_users_table.java` | `db/migrate/xxx_create_users.rb` | `migrations/m001.php`
- **Action:** Migration for users table with proper schema
- **Verification:** Migration runs without errors
- **Estimate:** 10 minutes
- **Dependencies:** Task 1

#### 3. Create Auth Controller/Handler
- **File:** `src/controllers/AuthController.java` | `app/controllers/auth.rb` | `controllers/AuthController.php`
- **Action:** Login/logout actions with CSRF protection
- **Verification:** Manual test of login flow, CSRF token present
- **Estimate:** 30 minutes
- **Dependencies:** Task 1, 2

#### 4. Add Password Hashing
- **File:** `src/models/User.java` (same file as Task 1)
- **Action:** Hash passwords with bcrypt/argon2 on save
- **Verification:** Test user creation stores hashed password
- **Estimate:** 20 minutes
- **Dependencies:** Task 1

#### 5. Create Auth Tests
- **File:** `tests/AuthTest.java` | `spec/requests/auth_spec.rb` | `tests/functional/AuthCest.php`
- **Action:** Test login success, failure, logout
- **Verification:** Test runner passes (command from `AGENTS.md`)
- **Estimate:** 45 minutes
- **Dependencies:** Tasks 1-4

---

### Execution Order

1 → 2 → 3 → 4 → 5

(Tasks 3 and 4 can be done in parallel after Task 1-2 complete)

### Success Criteria

- [ ] All models created and validated
- [ ] Migrations/schema applied successfully
- [ ] Authentication flow works manually
- [ ] All tests pass
- [ ] Code meets quality gates (from `AGENTS.md`)
```

---

## 📊 Task Size Guidelines

| Size | Description | Review Time | Example |
|------|-------------|-------------|---------|
| Tiny | < 2 min to review | Trivial | Typo fix |
| Small | 2-5 min to review | Standard | Add getter |
| Medium | 5-15 min to review | Needs focus | New endpoint |
| Large | > 15 min to review | **SPLIT** | New feature |

**Rule:** If a task is "Large", split it into smaller tasks.

---

## 🔄 Iterative Planning

1. **Start with best estimate** - It's okay if wrong
2. **Update as you learn** - Refine estimates based on actual effort
3. **Re-plan when blocked** - If stuck, re-assess the plan
4. **Celebrate progress** - Mark tasks complete as you go

---

## 🛠 Plan Commands

```bash
# Create plan file
# .claude/plans/YYYY-MM-DD-feature-plan.md

# Check task file exists
ls -la path/to/file

# Verify syntax (language-specific — see AGENTS.md)
php -l path/to/file.php    # PHP
tsc --noEmit               # TypeScript
python -m py_compile x.py  # Python

# Run tests (see AGENTS.md for the actual command)
npm test
pytest
bundle exec rspec
./mvnw test
```

---

## 📚 Related Skills

- **brainstorming** - Must come before planning
- **executing-plans** - Execute the plan
- **subagent-driven-development** - Multi-agent execution
- **test-driven-development** - Use for TDD tasks
