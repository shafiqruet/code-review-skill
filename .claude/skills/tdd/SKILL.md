---
name: test-driven-development
description: >
  Test-Driven Development workflow: Write tests first, implement to pass, refactor.
tools: Read, Bash
---

# Test-Driven Development (TDD) Skill

> **"Red, Green, Refactor"** - The TDD Mantra

Follow this **strict cycle** for all new functionality:

---

## 🔴 Step 1: RED - Write a Failing Test

### Write the Test FIRST
Before writing any implementation code:

1. **Identify the behavior** you want to implement
2. **Write a test** that specifies that behavior
3. **Run the test** - it should FAIL (this is expected!)
4. **Verify it fails** for the right reason (not a syntax error)

### Test Structure (Arrange-Act-Assert)

```php
// BAD: Vague test name
public function test1() { ... }

// GOOD: Descriptive test name
public function testAddsItemToCart() { ... }

// BETTER: Behavior-focused
public function testAddItemIncreasesCartTotalByItemPrice() { ... }
```

### Example: PHPUnit

```php
public function testMultiplyReturnsProductOfTwoNumbers()
{
    $result = Calculator::multiply(3, 4);
    $this->assertEquals(12, $result);
}
```

### Example: Codeception (for your project)

```php
public function testLoginWithValidCredentials()
{
    $I = $this->tester;
    $I->amOnPage('/login');
    $I->fillField('email', 'user@example.com');
    $I->fillField('password', 'secure123');
    $I->click('Login');
    $I->see('Dashboard', 'h1');
    $I->dontSee('Login');
}
```

### Key Principles for RED Phase
- ✅ Test **one thing** at a time
- ✅ Test **behavior**, not implementation
- ✅ Use **descriptive names**
- ✅ Test **edge cases** (null, empty, boundaries)
- ❌ Don't write implementation code yet!

---

## 🟢 Step 2: GREEN - Write Minimal Implementation

### Make the Test Pass
Write **only enough code** to make the test pass:

1. **Run the test** - confirm it fails
2. **Write minimal code** to make it pass
3. **Run the test** - it should PASS
4. **Resist the urge** to write more code than needed

### Example

```php
// Test (already written in RED phase)
public function testMultiplyReturnsProductOfTwoNumbers()
{
    $result = Calculator::multiply(3, 4);
    $this->assertEquals(12, $result);
}

// Minimal implementation
class Calculator
{
    public static function multiply($a, $b)
    {
        return $a * $b;  // Only this - nothing more!
    }
}
```

### Key Principles for GREEN Phase
- ✅ Write **minimal** code
- ✅ Make **only one test pass** at a time
- ✅ Don't add features not covered by tests
- ✅ Don't refactor yet (that comes next)
- ❌ Don't optimize prematurely

---

## 🔄 Step 3: REFACTOR - Improve the Code

### Clean Up
Now that the test passes, improve the code **without changing behavior**:

1. **Remove duplication**
2. **Improve naming**
3. **Extract methods** for clarity
4. **Apply design patterns** where appropriate
5. **Run tests after every change** - they must still pass!

### Example

```php
// Before refactoring
class Calculator
{
    public static function multiply($a, $b)
    {
        return $a * $b;
    }
}

// After refactoring (if we had more operations)
class Calculator
{
    public static function multiply($a, $b)
    {
        return self::operate($a, $b, '*');
    }
    
    public static function add($a, $b)
    {
        return self::operate($a, $b, '+');
    }
    
    private static function operate($a, $b, $operator)
    {
        return eval("return $a $operator $b;");  // Note: eval is bad, just for example
    }
}
```

### Key Principles for REFACTOR Phase
- ✅ Improve **structure** without changing behavior
- ✅ Run tests **frequently** (after every change)
- ✅ Keep tests **passing**
- ✅ Remove **duplication**
- ❌ Don't add new functionality

---

## 🎯 TDD Cycle Summary

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│     RED          │────▶│     GREEN        │────▶│    REFACTOR     │
│ Write Failing    │     │ Write Minimal    │     │ Improve Code    │
│   Test          │     │ Implementation   │     │   Structure      │
└─────────────────┘     └─────────────────┘     └─────────────────┘
          ▲                                                        ↓
          └───────────────────────────────────────────────────────┘
                              (Repeat)
```

---

## 📋 TDD Best Practices

### Test Types (Pyramid)

```
       ┌─────────┐
       │   UI    │  5-10%
       ├─────────┤
       │  API    │ 15-20%
       ├─────────┤
       │ Integration │ 25-30%
       ├─────────┤
       │  Unit   │ 40-50%
       └─────────┘
```

### Test Characteristics

| Good Tests | Bad Tests |
|------------|-----------|
| Fast (< 100ms) | Slow (> 1s) |
| Deterministic | Non-deterministic (random) |
| Isolated | Dependent on other tests |
| Clear failure messages | Cryptic failures |
| Test behavior | Test implementation |

### When to Use TDD

**✅ Use TDD for:**
- New features
- Bug fixes (write test that reproduces bug first)
- Refactoring (tests prevent regressions)
- Complex logic
- API endpoints

**❌ Maybe skip TDD for:**
- Simple getters/setters
- Trivial code changes
- Experimental/spike code
- UI-only changes (hard to test)

---

## 🛠 TDD Commands for Your Project

Use the project's test runner from `AGENTS.md`. Examples:
```bash
# Node / JS / TS
npm test                                    # run all
npm test -- --grep "UserService"            # run a specific test

# Python
pytest                                      # run all
pytest tests/test_users.py::test_register   # run specific test

# Java / Spring
./mvnw test                                 # Maven
./gradlew test                              # Gradle

# Ruby / Rails
bundle exec rspec                           # run all
bundle exec rspec spec/models/user_spec.rb  # run specific file
```

---

## 📚 TDD Resources

- [Test-Driven Development by Example](https://www.amazon.com/Test-Driven-Development-Example-Kent-Beck/dp/0321146530) - Kent Beck
- [TDD Manifesto](https://tddmanifesto.com/)
- The project's own test conventions live in `rules/testing.md` when present.

---

## 🎓 TDD Example: Complete Cycle

### Requirement: Add user registration

#### 1. RED: Write failing test

```typescript
// Example (TypeScript / Jest) — the RED-GREEN-REFACTOR cycle is universal
// tests/user-registration.test.ts
describe('User Registration', () => {
  it('registers user with valid data', async () => {
    const result = await registerUser({
      name: 'John Doe',
      email: 'john@example.com',
      password: 'Secure123!',
    });
    expect(result.success).toBe(true);
    expect(result.user.email).toBe('john@example.com');
  });
});
```

Run: `npm test -- --grep "registers user with valid data"`
**Result:** ❌ FAIL (expected - no implementation yet)

#### 2. GREEN: Minimal implementation

```typescript
// src/services/user-service.ts
export async function registerUser(data: CreateUserInput) {
  const user = await db.users.create(data);
  return { success: true, user };
}
```

Run: `npm test -- --grep "registers user with valid data"`
**Result:** ✅ PASS

#### 3. REFACTOR: Improve the code

```typescript
// src/services/user-service.ts
export async function registerUser(data: CreateUserInput) {
  const hashedPassword = await bcrypt.hash(data.password, 12);
  const user = await db.users.create({ ...data, password: hashedPassword });
  return { success: true, user };
}
```

Run: `npm test -- --grep "registers user with valid data"`
**Result:** ✅ PASS (still passing after refactor)

#### 4. Add more tests

```typescript
it('rejects invalid email', async () => {
  const result = await registerUser({
    name: 'John Doe',
    email: 'invalid-email',
    password: 'Secure123!',
  });
  expect(result.success).toBe(false);
  expect(result.error).toContain('email');
});
```

**Repeat the RED-GREEN-REFACTOR cycle!**
