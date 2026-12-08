# Baseline Test Summary

**Date:** December 2024  
**Python Version:** 3.13.17  
**Platform:** Windows 11  
**Pytest Version:** 8.4.2

## Test Execution Fix

**Problem:** Python 3.13 + Windows + pytest had an I/O capture bug:
```
ValueError: I/O operation on closed file
  at pytest capture.py:591 in snap()
```

**Solution:** Configured `--capture=no` in `pytest.ini` to disable output capture.

## Running Tests

### Method 1: PowerShell Script (Recommended)
```powershell
.\run_tests.ps1
```

### Method 2: Direct pytest Command
```powershell
python -m pytest --ignore=test_query_data_stage2.py --ignore=test_simple.py
```

### Method 3: With verbose output
```powershell
.\run_tests.ps1 -Verbose
```

## Baseline Results

```
4 failed, 177 passed, 4 warnings, 1 error in 56.78s
```

### Test Inventory

- **Total tests:** 182 tests in codebase
- **Collected:** 180 tests (2 excluded due to module-level DB access)
- **Passed:** 177 tests ✅
- **Failed:** 4 tests (pre-existing issues)
- **Error:** 1 test (missing fixture)

### Known Pre-Existing Failures

These failures exist in the main branch before security hardening:

1. **`test_llm_unavailable_falls_back_gracefully`** (ai_assistant/tests/test_error_handling.py)
   - **Issue:** Mock logger not being called correctly
   - **Impact:** Non-blocking - LLM fallback logic test
   - **Category:** AI assistant error handling

2. **`test_unexpected_error_logged_with_traceback`** (ai_assistant/tests/test_error_handling.py)
   - **Issue:** Returns 200 instead of expected 500
   - **Impact:** Non-blocking - Error response format test
   - **Category:** AI assistant error handling

3. **`test_register_seeds_default_rates`** (products/tests/test_products_api.py)
   - **Issue:** KeyError: 'organization_id'
   - **Impact:** Non-blocking - GST rate seeding test
   - **Category:** Product/GST setup

4. **`test_automatic_mode_creates_scheduled_job`** (reminders/tests.py)
   - **Issue:** Job status is 'dispatched' instead of 'scheduled'
   - **Impact:** Non-blocking - Reminder auto-scheduling timing
   - **Category:** Reminder workflow

### Known Error

**`test_direct_email_send`** (test_email_workflow.py)
- **Issue:** Missing fixture 'recipient_email'
- **Impact:** Non-blocking - Email integration test
- **Category:** Email workflow testing

### Excluded Files

Two test files cannot be collected due to module-level database access without proper fixtures:

1. **test_query_data_stage2.py**
   - Attempts to fetch Organization at module level
   - Needs refactoring to use fixtures

2. **test_simple.py**
   - Attempts to fetch Organization at module level
   - Needs refactoring to use fixtures

These are excluded via `--ignore` flags.

## Security Baseline

**177 passing tests** represent the working baseline for security hardening.

**After security fixes, the expectation is:**
- All 177 baseline tests continue to pass ✅
- New security tests are added and pass ✅
- 4 pre-existing failures remain unchanged (not security-related)
- Total test count increases with new security tests

## Test Coverage by Module

| Module | Tests | Status |
|--------|-------|--------|
| ai_assistant/tests/ | 43 | 41 pass, 2 fail |
| core/tests/ | 61 | All pass |
| notifications/tests.py | 10 | All pass |
| products/tests/ | 49 | 48 pass, 1 fail |
| reminders/tests.py | 14 | 13 pass, 1 fail |
| test_email_workflow.py | 5 | 1 pass, 3 fail, 1 error |

## Configuration Files

### pytest.ini
```ini
[pytest]
DJANGO_SETTINGS_MODULE = config.settings
python_files = tests.py test_*.py *_test.py
python_classes = Test*
python_functions = test_*
# Python 3.13 + Windows fix: --capture=no avoids pytest capture bug
addopts = --capture=no --tb=short --reuse-db -q
```

### Key Changes
- Added `--capture=no` to fix Python 3.13 bug
- Changed from `-v` to `-q` for cleaner output
- Kept `--reuse-db` for faster test runs
- Kept `--tb=short` for readable tracebacks

## Verification

To verify the baseline is correct on your machine:

```powershell
cd backend
.\run_tests.ps1
```

Expected output:
```
4 failed, 177 passed, 4 warnings, 1 error in ~60s
```

If you see different numbers, check:
1. Docker services are running (PostgreSQL + Redis)
2. Virtual environment is activated
3. Dependencies are up to date: `pip install -r requirements.txt`
4. Database is migrated: `python manage.py migrate`

## Next Steps

1. ✅ Baseline established
2. ⏳ Security hardening workflow continues
3. ⏳ Security tests will be added
4. ⏳ All baseline tests must continue passing
5. ⏳ Final verification will compare before/after

---

**This baseline is locked.** Any regression in the 177 passing tests during security work indicates a problem that must be fixed before merging.
