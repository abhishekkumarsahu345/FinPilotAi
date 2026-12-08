# Testing Guide for FinPilot AI Backend

## Running Tests

### Prerequisites

1. **Activate virtual environment:**
   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```

2. **Ensure Docker services are running:**
   ```powershell
   docker-compose up -d
   ```

3. **Apply migrations:**
   ```powershell
   python manage.py migrate
   ```

### Running the Full Test Suite

**Primary command** (Python 3.13 + Windows compatible):

```powershell
python -m pytest --ignore=test_query_data_stage2.py --ignore=test_simple.py
```

This command:
- Uses `--capture=no` (configured in `pytest.ini`) to avoid Python 3.13 capture bug
- Ignores 2 broken test files that have module-level database access
- Runs 180 properly structured tests
- Takes approximately 68 seconds

### Expected Results (Baseline)

```
4 failed, 177 passed, 4 warnings, 1 error in 68.01s
```

**Known pre-existing issues** (not security-related):
1. `test_llm_unavailable_falls_back_gracefully` - AI assistant LLM fallback logic
2. `test_unexpected_error_logged_with_traceback` - Error handling test
3. `test_register_seeds_default_rates` - GST rate seeding response format
4. `test_automatic_mode_creates_scheduled_job` - Reminder auto-scheduling timing
5. `test_direct_email_send` - Missing fixture (error, not failure)

**Total effective test count:** 177 passing tests

### Running Specific Test Files

```powershell
# Single test file
python -m pytest core/tests/test_auth.py

# Specific test
python -m pytest core/tests/test_auth.py::TestLogout::test_logout_returns_200_for_authenticated_user

# Pattern matching
python -m pytest -k "test_customer"
```

### Running with Verbose Output

```powershell
python -m pytest --ignore=test_query_data_stage2.py --ignore=test_simple.py -v
```

### Running with Coverage

```powershell
python -m pytest --ignore=test_query_data_stage2.py --ignore=test_simple.py --cov=. --cov-report=html
```

Coverage report will be in `htmlcov/index.html`

## Test Organization

```
backend/
├── ai_assistant/tests/
│   ├── test_error_handling.py      # AI assistant error scenarios
│   └── test_new_tools.py           # AI assistant tool functions
├── core/tests/
│   ├── test_auth.py                # Authentication & authorization
│   ├── test_financial.py           # Financial calculations & integrity
│   ├── test_formatting.py          # Data formatting utilities
│   └── test_google_oauth.py        # Google OAuth integration
├── notifications/tests.py          # Notification system
├── products/tests/
│   ├── test_gst_service.py         # GST calculation service
│   ├── test_invoice_gst.py         # Invoice GST integration
│   ├── test_products_api.py        # Product & GST rate APIs
│   └── test_regression.py          # Regression test suite
├── reminders/tests.py              # Reminder scheduling & dispatch
└── test_email_workflow.py          # Email integration tests
```

## Python 3.13 + Windows Compatibility Fix

**Issue:** pytest's output capture has a bug on Python 3.13 + Windows that causes:
```
ValueError: I/O operation on closed file
  at pytest capture.py:591 in snap()
```

**Solution:** `pytest.ini` configures `--capture=no` to disable output capture, which:
- ✅ Allows all tests to run successfully
- ✅ Provides complete pass/fail summary
- ⚠️ Shows test print() output directly (less clean but functional)

**Alternative solutions tried:**
- `PYTHONUTF8=1` environment variable - didn't help
- `-p no:cacheprovider` - didn't help
- `--capture=sys` - still failed
- Python script wrapper - output still truncated
- Downgrading pytest - version is current

**Recommended for CI/CD:**
- Use Python 3.12 on Windows
- Use Python 3.13 on Linux/macOS (no issue there)
- Or use the `--capture=no` workaround as configured

## Writing New Tests

### Test Structure

```python
import pytest
from django.test import TestCase
from core.models import Organization, Customer

class TestCustomerSecurity(TestCase):
    """Security tests for customer endpoints."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.org_a = Organization.objects.create(name="Org A")
        self.org_b = Organization.objects.create(name="Org B")
        # ... more setup
    
    def test_cross_org_access_blocked(self):
        """Customer from Org B should not be accessible via Org A context."""
        # ... test implementation
        pass
```

### Using Fixtures

```python
import pytest

@pytest.fixture
def sample_organization(db):
    """Create a sample organization for testing."""
    return Organization.objects.create(name="Test Org")

def test_something(sample_organization):
    """Test using the fixture."""
    assert sample_organization.name == "Test Org"
```

### Database Access

**Always** use one of:
- `@pytest.mark.django_db` decorator
- `db` fixture parameter
- Inherit from `django.test.TestCase`

```python
# Method 1: Decorator
@pytest.mark.django_db
def test_customer_creation():
    org = Organization.objects.create(name="Test")
    assert org.name == "Test"

# Method 2: Fixture
def test_customer_creation(db):
    org = Organization.objects.create(name="Test")
    assert org.name == "Test"

# Method 3: TestCase (unittest style)
from django.test import TestCase

class TestCustomer(TestCase):
    def test_creation(self):
        org = Organization.objects.create(name="Test")
        assert org.name == "Test"
```

## Security Testing

Security tests are located in `tests/security/`:

```
tests/security/
├── conftest.py                     # Multi-org, multi-role fixtures
├── test_tenant_isolation.py        # IDOR vulnerability tests
├── test_authentication.py          # Auth & session security
├── test_rbac.py                    # Role-based access control
├── test_financial_integrity.py     # Financial data integrity
└── test_audit.py                   # Audit logging verification
```

**Run security tests only:**

```powershell
python -m pytest tests/security/
```

## Troubleshooting

### "Database access not allowed" error

Add `@pytest.mark.django_db` or use `db` fixture:

```python
@pytest.mark.django_db
def test_something():
    # Can now access database
    pass
```

### Tests hang or timeout

Check if Docker services (PostgreSQL, Redis) are running:

```powershell
docker-compose ps
docker-compose up -d  # if not running
```

### Import errors

Ensure virtual environment is activated and dependencies installed:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Stale test database

Delete and recreate:

```powershell
python manage.py flush --no-input
python manage.py migrate
```

Or pytest will auto-prompt to recreate (thanks to `conftest.py` auto-yes patch).

## CI/CD Integration

**GitHub Actions example:**

```yaml
- name: Run tests
  run: |
    cd backend
    source .venv/bin/activate  # Linux/macOS
    pytest --ignore=test_query_data_stage2.py --ignore=test_simple.py --junitxml=test-results.xml
```

**Expected baseline:** 177 passing tests (4 known failures, 1 error)

Any deviation from this baseline indicates a regression.
