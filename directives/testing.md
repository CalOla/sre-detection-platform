# Testing Standards

> This directive defines testing standards for all software development and infrastructure work. Tests are not optional. No PR merges to `main` without passing tests. This is a living document — update it as patterns evolve.

---

## Core Principles

1. **Tests are not optional** — they are part of the definition of done
2. **Tests document intent** — a well-named test is more valuable than a comment
3. **Tests enable refactoring** — without tests, refactoring is guessing
4. **Fast feedback loops** — unit tests must run in seconds; the full suite in minutes
5. **Test behavior, not implementation** — test what a function does, not how it does it
6. **Deterministic tests** — a test that sometimes passes is a test that doesn't work
7. **Coverage is a guide, not a goal** — 80% coverage of important logic beats 95% coverage of trivial getters

---

## Testing Pyramid

```
         ╱────────────╲
        ╱   E2E Tests   ╲   10% — Slow, expensive, critical paths only
       ╱──────────────────╲
      ╱  Integration Tests  ╲  20% — Services talking to each other
     ╱────────────────────────╲
    ╱       Unit Tests          ╲  70% — Business logic, fast, isolated
   ╱────────────────────────────────╲
```

| Layer | Target % | Speed | Scope |
|---|---|---|---|
| Unit | 70% | < 1s per test | Single function/class, no I/O |
| Integration | 20% | < 10s per test | Service + real dependency |
| E2E | 10% | < 60s per test | Full user journey, real environment |

---

## Unit Tests

### What to Unit Test
- All business logic functions
- Data transformation / mapping functions
- Validation functions
- Error handling branches
- Edge cases: empty input, null, zero, max values, boundary conditions
- Any function with branching logic (if/else, try/except)

### What NOT to Unit Test
- Framework internals (don't test that Django routing works)
- Trivial getters/setters with no logic
- Configuration constants
- Pure I/O with no logic (test at integration level instead)

### Characteristics of a Good Unit Test
```
Arrange → Act → Assert
```
- **Isolated:** no database calls, no HTTP calls, no filesystem access — mock them
- **Fast:** should run in milliseconds
- **Descriptive:** test name explains what is tested and expected outcome
- **Single assertion focus:** each test verifies one behavior
- **Independent:** tests don't depend on execution order

### Python (pytest) Examples
```python
# tests/unit/test_pricing.py
import pytest
from src.pricing import calculate_discount

class TestCalculateDiscount:
    def test_returns_zero_discount_for_regular_customer(self):
        price = calculate_discount(base_price=100.0, customer_tier="regular")
        assert price == 100.0

    def test_applies_10_percent_discount_for_premium_customer(self):
        price = calculate_discount(base_price=100.0, customer_tier="premium")
        assert price == 90.0

    def test_applies_20_percent_discount_for_vip_customer(self):
        price = calculate_discount(base_price=100.0, customer_tier="vip")
        assert price == 80.0

    def test_raises_value_error_for_unknown_tier(self):
        with pytest.raises(ValueError, match="Unknown customer tier"):
            calculate_discount(base_price=100.0, customer_tier="unknown")

    def test_handles_zero_base_price(self):
        price = calculate_discount(base_price=0.0, customer_tier="vip")
        assert price == 0.0

    @pytest.mark.parametrize("tier,expected", [
        ("regular", 100.0),
        ("premium", 90.0),
        ("vip", 80.0),
    ])
    def test_discount_tiers(self, tier, expected):
        assert calculate_discount(100.0, tier) == expected
```

### JavaScript/TypeScript (Jest) Examples
```typescript
// tests/unit/pricing.test.ts
import { calculateDiscount } from "../../src/pricing";

describe("calculateDiscount", () => {
  it("returns full price for regular customers", () => {
    expect(calculateDiscount(100, "regular")).toBe(100);
  });

  it("applies 10% discount for premium customers", () => {
    expect(calculateDiscount(100, "premium")).toBe(90);
  });

  it("throws on unknown customer tier", () => {
    expect(() => calculateDiscount(100, "unknown")).toThrow("Unknown customer tier");
  });
});
```

### Mocking External Dependencies
```python
# Mock AWS clients, HTTP calls, filesystem — never let them hit real services in unit tests
from unittest.mock import patch, MagicMock

def test_sends_email_via_ses(self):
    with patch("src.notifications.boto3.client") as mock_boto:
        mock_ses = MagicMock()
        mock_boto.return_value = mock_ses
        mock_ses.send_email.return_value = {"MessageId": "abc123"}

        result = send_welcome_email("user@example.com")

        mock_ses.send_email.assert_called_once()
        call_args = mock_ses.send_email.call_args[1]
        assert call_args["Destination"]["ToAddresses"] == ["user@example.com"]
        assert result == "abc123"
```

---

## Integration Tests

### What to Integration Test
- API endpoint request/response cycle (handler → service → database → response)
- Database queries against a real (test) database
- Message queue publish/consume flows
- External service integrations (with test accounts or sandbox environments)
- Authentication and authorization middleware

### What NOT to Integration Test
- Business logic covered by unit tests (don't duplicate)
- Third-party library internals

### Setup Patterns

**Local database (pytest + docker):**
```python
# conftest.py
import pytest
import psycopg2
from testcontainers.postgres import PostgresContainer

@pytest.fixture(scope="session")
def db():
    with PostgresContainer("postgres:15") as pg:
        conn = psycopg2.connect(pg.get_connection_url())
        run_migrations(conn)
        yield conn
        conn.close()

@pytest.fixture(autouse=True)
def clean_db(db):
    yield
    db.rollback()
    # Truncate test tables
    cursor = db.cursor()
    cursor.execute("TRUNCATE users, orders RESTART IDENTITY CASCADE")
    db.commit()
```

**LocalStack for AWS services:**
```python
# conftest.py
import boto3
import pytest

@pytest.fixture(scope="session")
def localstack_s3():
    client = boto3.client(
        "s3",
        endpoint_url="http://localhost:4566",
        region_name="us-east-1",
        aws_access_key_id="test",
        aws_secret_access_key="test",
    )
    client.create_bucket(Bucket="test-bucket")
    yield client

def test_uploads_file_to_s3(localstack_s3):
    upload_report(bucket="test-bucket", key="reports/2024/jan.csv", data=b"a,b,c")
    response = localstack_s3.get_object(Bucket="test-bucket", Key="reports/2024/jan.csv")
    assert response["Body"].read() == b"a,b,c"
```

**API integration tests (FastAPI/Flask):**
```python
# tests/integration/test_users_api.py
import pytest
from fastapi.testclient import TestClient
from src.main import app

client = TestClient(app)

def test_create_user_returns_201(db):
    response = client.post("/users", json={
        "email": "test@example.com",
        "name": "Test User"
    })
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "test@example.com"
    assert "id" in body

def test_create_user_rejects_duplicate_email(db, existing_user):
    response = client.post("/users", json={
        "email": existing_user["email"],
        "name": "Duplicate"
    })
    assert response.status_code == 409
    assert "already exists" in response.json()["detail"]

def test_get_user_returns_404_for_missing_user(db):
    response = client.get("/users/nonexistent-id")
    assert response.status_code == 404
```

---

## End-to-End (E2E) Tests

### What to E2E Test
- Critical user journeys only — the paths that must never break:
  - User registration and login
  - Core purchase/checkout flow
  - Key data submission flows
  - Integration between major system components
- Run against staging (not production)

### What NOT to E2E Test
- Everything (E2E tests are expensive to write and maintain)
- Scenarios already covered by integration tests

### Playwright Example (Web UI)
```typescript
// tests/e2e/checkout.spec.ts
import { test, expect } from "@playwright/test";

test.describe("Checkout flow", () => {
  test("user can complete purchase end to end", async ({ page }) => {
    // Login
    await page.goto("/login");
    await page.fill('[name="email"]', "test@example.com");
    await page.fill('[name="password"]', process.env.TEST_USER_PASSWORD!);
    await page.click('button[type="submit"]');
    await expect(page).toHaveURL("/dashboard");

    // Add item to cart
    await page.goto("/products/widget-pro");
    await page.click('button:has-text("Add to Cart")');
    await expect(page.locator(".cart-count")).toHaveText("1");

    // Checkout
    await page.goto("/checkout");
    await page.fill('[name="card-number"]', "4242424242424242");
    await page.fill('[name="expiry"]', "12/28");
    await page.fill('[name="cvv"]', "123");
    await page.click('button:has-text("Place Order")');

    // Verify success
    await expect(page).toHaveURL(/\/orders\/\w+/);
    await expect(page.locator("h1")).toHaveText("Order Confirmed");
  });
});
```

### API E2E Example
```python
# tests/e2e/test_pipeline.py
"""
E2E test: full data pipeline — ingest → transform → output to S3
Runs against staging environment only.
"""
import pytest
import boto3
import time

STAGING_API = "https://api-staging.example.com"

def test_ingestion_pipeline_end_to_end(staging_token):
    # Submit data
    response = requests.post(
        f"{STAGING_API}/ingest",
        headers={"Authorization": f"Bearer {staging_token}"},
        json={"records": [{"id": "e2e-test-001", "value": 42}]}
    )
    assert response.status_code == 202
    job_id = response.json()["job_id"]

    # Poll for completion (max 60s)
    s3 = boto3.client("s3")
    for _ in range(12):
        time.sleep(5)
        try:
            s3.head_object(Bucket="staging-output", Key=f"processed/{job_id}.json")
            break
        except s3.exceptions.ClientError:
            continue
    else:
        pytest.fail("Pipeline did not produce output within 60s")

    # Verify output
    obj = s3.get_object(Bucket="staging-output", Key=f"processed/{job_id}.json")
    result = json.loads(obj["Body"].read())
    assert result["records"][0]["id"] == "e2e-test-001"
```

---

## Infrastructure Tests

### Terraform (Terratest)
```go
// terraform/test/vpc_test.go
package test

import (
    "testing"
    "github.com/gruntwork-io/terratest/modules/terraform"
    "github.com/stretchr/testify/assert"
)

func TestVPCCreation(t *testing.T) {
    t.Parallel()

    opts := &terraform.Options{
        TerraformDir: "../modules/vpc",
        Vars: map[string]interface{}{
            "environment": "test",
            "cidr_block":  "10.99.0.0/16",
        },
    }

    defer terraform.Destroy(t, opts)
    terraform.InitAndApply(t, opts)

    vpcID := terraform.Output(t, opts, "vpc_id")
    assert.NotEmpty(t, vpcID)

    privateSubnets := terraform.OutputList(t, opts, "private_subnet_ids")
    assert.Len(t, privateSubnets, 2, "Expected 2 private subnets across 2 AZs")
}
```

### CDK Assertions
```typescript
// cdk/test/api-stack.test.ts
import { App } from "aws-cdk-lib";
import { Template, Match } from "aws-cdk-lib/assertions";
import { ApiStack } from "../lib/api-stack";

test("Lambda function has correct memory and timeout", () => {
  const app = new App();
  const stack = new ApiStack(app, "TestStack");
  const template = Template.fromStack(stack);

  template.hasResourceProperties("AWS::Lambda::Function", {
    MemorySize: 512,
    Timeout: 30,
    Runtime: "python3.11",
    Environment: {
      Variables: Match.objectLike({
        ENVIRONMENT: "test",
      }),
    },
  });
});

test("API Gateway has authorizer attached", () => {
  const template = Template.fromStack(new ApiStack(new App(), "Test"));
  template.resourceCountIs("AWS::ApiGateway::Authorizer", 1);
});
```

---

## Test Organization

### Directory Structure
```
tests/
├── conftest.py              # Shared fixtures (pytest) — db, clients, auth tokens
├── unit/
│   ├── test_pricing.py
│   ├── test_auth.py
│   └── test_validators.py
├── integration/
│   ├── test_users_api.py
│   ├── test_orders_api.py
│   └── test_s3_uploader.py
└── e2e/
    ├── test_checkout_flow.py
    └── test_auth_flow.py
```

### Naming Conventions
| Convention | Example |
|---|---|
| Test file | `test_<module>.py` or `<module>.test.ts` |
| Test class (Python) | `class TestCalculateDiscount:` |
| Test function | `test_<what>_<expected_outcome>` |
| Fixture | `db`, `auth_token`, `mock_ses`, `sample_user` |

**Good test names:**
```
test_create_user_returns_201_with_valid_input
test_create_user_rejects_missing_email
test_login_rate_limits_after_5_failed_attempts
test_calculate_discount_applies_20_percent_for_vip_tier
```

**Bad test names:**
```
test_user
test_1
test_create
test_it_works
```

### Fixtures and Factories
```python
# conftest.py — shared across all tests
import pytest
from src.models import User, Order

@pytest.fixture
def sample_user(db):
    user = User.create(
        email="test@example.com",
        name="Test User",
        tier="premium"
    )
    yield user
    user.delete()  # Cleanup

@pytest.fixture
def auth_token(sample_user):
    return generate_jwt(user_id=sample_user.id, expires_in=3600)

# Factory pattern for complex objects
def make_user(**overrides):
    defaults = {"email": "user@example.com", "tier": "regular", "active": True}
    return User.create(**{**defaults, **overrides})
```

---

## CI/CD Integration

### GitHub Actions Test Pipeline
```yaml
# .github/workflows/test.yml
name: Test

on:
  pull_request:
    branches: [main, dev]
  push:
    branches: [dev]

jobs:
  unit-tests:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -r requirements-dev.txt
      - run: pytest tests/unit/ -v --tb=short
      - name: Upload coverage
        uses: codecov/codecov-action@v4

  integration-tests:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:15
        env:
          POSTGRES_PASSWORD: testpass
          POSTGRES_DB: testdb
        options: >-
          --health-cmd pg_isready
          --health-interval 10s
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -r requirements-dev.txt
      - run: pytest tests/integration/ -v --tb=short
        env:
          DATABASE_URL: postgresql://postgres:testpass@localhost/testdb

  # E2E runs only on merge to dev (not every PR)
  e2e-tests:
    if: github.ref == 'refs/heads/dev'
    runs-on: ubuntu-latest
    environment: staging
    steps:
      - uses: actions/checkout@v4
      - uses: aws-actions/configure-aws-credentials@v4
        with:
          role-to-assume: ${{ secrets.STAGING_ROLE_ARN }}
          aws-region: us-east-1
      - run: pytest tests/e2e/ -v --tb=short
        env:
          STAGING_API_URL: ${{ secrets.STAGING_API_URL }}
          TEST_USER_PASSWORD: ${{ secrets.TEST_USER_PASSWORD }}
```

### Gates
| Branch | Required Gates |
|---|---|
| PR → `dev` | Unit tests + Integration tests |
| PR → `main` | Unit + Integration + E2E (on staging) |
| All merges | No failing tests, no critical security CVEs |

Tests failing = PR blocked. No exceptions.

---

## Coverage Guidelines

### Targets (guides, not hard gates)
| Layer | Coverage Target |
|---|---|
| Unit — business logic | > 90% |
| Unit — utilities/helpers | > 80% |
| Integration — API endpoints | All endpoints have at least one test |
| E2E | All critical user journeys covered |

### Measuring Coverage
```bash
# Python
pytest --cov=src --cov-report=term-missing --cov-report=html tests/unit/

# JavaScript
jest --coverage

# View report
open htmlcov/index.html
```

### What Coverage Doesn't Tell You
- High coverage doesn't mean good tests — you can cover code without asserting anything
- Low coverage on a simple file may be fine
- Focus coverage efforts on: complex business logic, financial calculations, auth/authz, data transformations

---

## Testing Best Practices

### Do
- Write tests before or alongside the code (TDD where it makes sense)
- Keep tests fast — if a test takes > 10s, investigate
- Use descriptive assertions with helpful failure messages
- Clean up test data after each test (use fixtures with teardown)
- Test error paths as much as happy paths
- Use factories for test data — avoid hardcoded magic values

### Don't
- `time.sleep()` in tests — use polling with timeout or mock time
- Share mutable state between tests — each test starts clean
- Test multiple behaviors in one test — split into separate tests
- Commit tests with `pytest.mark.skip` without a tracking issue
- Test third-party library behavior — trust it, test your usage of it
- Use production data in tests

### Handling Flaky Tests
A flaky test is a broken test — treat it that way.
1. Identify flaky test (fails intermittently)
2. Mark with `@pytest.mark.flaky` and open an issue immediately
3. Investigate root cause: timing, shared state, external dependency, randomness
4. Fix or quarantine (move to separate suite that doesn't block CI)
5. Never let flaky tests live in the main suite unfixed

### Test Data Management
```python
# Use factories, not hardcoded values
# BAD:
user = {"id": 1, "email": "bob@example.com", "tier": "premium"}

# GOOD:
from tests.factories import UserFactory
user = UserFactory.create(tier="premium")

# For parametrized edge case testing:
@pytest.mark.parametrize("amount,expected_error", [
    (-1, "Amount must be positive"),
    (0, "Amount must be positive"),
    (10_000_001, "Amount exceeds maximum"),
    (float("inf"), "Amount must be finite"),
])
def test_validate_payment_amount_rejects_invalid_values(amount, expected_error):
    with pytest.raises(ValueError, match=expected_error):
        validate_payment_amount(amount)
```

---

## Framework Quick Reference

| Language | Unit | Integration | E2E | Coverage |
|---|---|---|---|---|
| Python | pytest | pytest + testcontainers | pytest / Playwright | pytest-cov |
| TypeScript/JS | Jest | Jest + supertest | Playwright / Cypress | Jest built-in |
| Go | testing (stdlib) | testing + testcontainers-go | — | go test -cover |
| Infrastructure | — | LocalStack | Terratest | — |

### Installing Test Dependencies
```bash
# Python
pip install pytest pytest-cov pytest-asyncio testcontainers moto boto3

# TypeScript
npm install --save-dev jest @types/jest ts-jest supertest @playwright/test

# Go
go get github.com/stretchr/testify
go get github.com/gruntwork-io/terratest

# Infrastructure
brew install terraform
go install github.com/gruntwork-io/terratest/...
```

### Running Tests Locally
```bash
# Python — all tests
pytest

# Python — specific layer
pytest tests/unit/ -v
pytest tests/integration/ -v
pytest tests/e2e/ -v

# Python — with coverage
pytest tests/unit/ --cov=src --cov-report=term-missing

# Python — fast feedback (fail on first error)
pytest tests/unit/ -x

# TypeScript
npm test
npm run test:unit
npm run test:integration
npm run test:e2e

# Go
go test ./...
go test -v -run TestVPC ./terraform/test/
```

---

## Checklist: Before Every PR

Run through this before opening a PR.

### Tests Written
- [ ] New business logic has unit tests
- [ ] New API endpoints have integration tests
- [ ] New critical user journeys have E2E tests (or existing E2E tests cover them)
- [ ] Bug fix has a regression test that would have caught the bug

### Tests Pass
- [ ] `pytest tests/unit/` passes locally
- [ ] `pytest tests/integration/` passes locally
- [ ] No tests skipped without explanation
- [ ] No flaky tests introduced

### Test Quality
- [ ] Test names describe what is tested and expected outcome
- [ ] Tests assert specific values, not just "it didn't crash"
- [ ] Edge cases covered: empty, null, boundary values, error paths
- [ ] No `time.sleep()` in tests
- [ ] No hardcoded test data that could conflict with other tests
- [ ] Fixtures clean up after themselves

### Coverage
- [ ] Coverage not significantly lower than before the change
- [ ] Complex/critical business logic covered > 90%

### CI
- [ ] CI pipeline is green
- [ ] No test environment secrets hardcoded in test files
