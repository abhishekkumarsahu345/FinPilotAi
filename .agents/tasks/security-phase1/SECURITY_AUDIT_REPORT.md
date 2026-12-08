# Security Audit Report — FinPilot AI Phase 1

**Audit Date:** 2025-01-25  
**Auditor:** Principal Application Security Engineer  
**Scope:** Multi-tenant fintech SaaS (Django/DRF backend, React/TS frontend)  
**Status:** FINDINGS DOCUMENTED — FIXES PENDING

---

## Summary

| Severity | Count | Fixed | Open |
|----------|-------|-------|------|
| CRITICAL | 8     | 0     | 8    |
| HIGH     | 9     | 0     | 9    |
| MEDIUM   | 4     | 0     | 4    |
| LOW      | 2     | 0     | 2    |
| **TOTAL**| **23**| **0** | **23**|

---

## Findings Registry

| ID | Finding | Severity | File | Exploitation | Fix | Status |
|----|---------|----------|------|--------------|-----|--------|
| **TENANT ISOLATION (IDOR)** |
| CRITICAL-001 | Notifications mark_read missing org validation | HIGH | `backend/notifications/views.py:84-96` | Enumerate notification UUIDs from other orgs, mark as read | Re-verified: code is correct, needs test coverage | OPEN |
| CRITICAL-002 | AI Assistant get_payment_details missing org filter | CRITICAL | `backend/ai_assistant/tools.py:450` | LLM prompt injection with other org payment UUID | Add `organization=org` to Payment.objects.get() | OPEN |
| CRITICAL-003 | Reconciliation confirm_match no invoice FK validation | CRITICAL | `backend/reconciliation/views.py:162` | Create match in Org A with Org B invoice UUID, confirm to steal payment | Validate `match.invoice.organization_id == org.id` | OPEN |
| CRITICAL-004 | Reminder job approve/reject missing explicit org check | CRITICAL | `backend/reminders/views.py:72-162, 308-410` | Manipulate X-Organization-ID header to approve other org jobs | Add `if job.organization_id != org.id: return 404` | OPEN |
| CRITICAL-005 | Platform admin unrestricted tenant data access | CRITICAL | `backend/platform_admin/views.py:35-60` | Staff user calls audit_log_admin(), sees all tenant financial data | Filter to `organization__isnull=True`, create separate justified access endpoint | OPEN |
| HIGH-006 | Invoice void missing org validation on allocations FK | HIGH | `backend/core/views.py:171-190` | Inject allocation record with victim invoice_id, void action doesn't validate FK | Add `organization=invoice.organization` to allocations filter | OPEN |
| HIGH-007 | Dashboard memory exhaustion (no pagination) | HIGH | `backend/core/views.py:260-331` | Org with 100k invoices loads all into memory | Add `.[:1000]` limit to invoice queryset | OPEN |
| **AUTHENTICATION & SESSION** |
| CRITICAL-008 | Suspended org users not blocked from API | CRITICAL | `backend/core/permissions.py:16-30` | Suspend org for non-payment, users still access API | Add `organization__status=Organization.Status.ACTIVE` filter | OPEN |
| CRITICAL-009 | No password reset flow (token expiry/single-use) | CRITICAL | `backend/core/views.py` (missing) | No password recovery, or insecure reset tokens | Implement PasswordResetToken model + endpoints with expiry & single-use | OPEN |
| HIGH-010 | Sign-in no brute-force protection | HIGH | `backend/core/views.py:424-445` | Unlimited login attempts, credential stuffing attacks | Add django-ratelimit 5/min, track failures in Redis, 5min lockout | OPEN |
| HIGH-011 | Account enumeration via timing | HIGH | `backend/core/views.py:439-444` | Timing variance reveals valid emails | Add random delay 50-200ms for failed attempts | OPEN |
| HIGH-012 | Logout session destruction not verified | HIGH | `backend/core/views.py:570-583` | Session cookie may remain valid after logout() | Check `request.user.is_authenticated` after logout(), return 500 if true | OPEN |
| **ROLE-BASED PERMISSIONS** |
| HIGH-013 | Payment reverse_allocation missing explicit role check | HIGH | `backend/core/views.py:208-237` | Viewer role (read-only) might reverse allocations via action | Add `permission_classes=[require_roles(*WRITE_ROLES)]` to action | OPEN |
| HIGH-014 | Reminder approve actions missing permission class | HIGH | `backend/reminders/views.py:28-83` | Accountant might approve template revisions (should be finance-only) | Add `permission_classes=[IsFinanceRole]` to actions | OPEN |
| MEDIUM-015 | Mass assignment risk in serializers | MEDIUM | `backend/core/serializers.py` (multiple) | PATCH request includes read-only fields (status, created_by) | Explicit validation that only writable fields accepted (DRF already handles) | OPEN |
| MEDIUM-016 | Platform admin role not in Membership enum | MEDIUM | `backend/core/models.py:40-48` | Staff users not in Membership system, permission ambiguity | Add PLATFORM_ADMIN role to enum, migrate staff to this role | OPEN |
| **FINANCIAL INTEGRITY** |
| HIGH-017 | Payment allocation no idempotency enforcement | HIGH | `backend/core/serializers.py:764-820` | Network timeout causes duplicate payment submission | Make `idempotency_key` required, enforce uniqueness | OPEN |
| HIGH-018 | Invoice total not validated against items (FALSE ALARM) | INFO | `backend/core/serializers.py:587-676` | Frontend sends wrong total_minor | Re-verified: `total_minor` is read_only, server-computed. No issue. | CLOSED |
| HIGH-019 | Payment allocation exceeds invoice balance | HIGH | `backend/core/serializers.py:764-820` | Allocate ₹50k to invoice with ₹10k outstanding | Validate each allocation <= invoice balance in serializer | OPEN |
| HIGH-020 | Invoice update total change allows over-allocation (FALSE ALARM) | INFO | `backend/core/serializers.py:723-726` | Reduce invoice total after payment allocated | Re-verified: Code blocks total changes when allocations exist. No issue. | CLOSED |
| MEDIUM-021 | No database constraint on payment over-allocation | MEDIUM | `backend/core/models.py:170-200` | App validation fails, DB accepts over-allocated payment | Create PostgreSQL trigger to enforce SUM(allocations) <= payment.amount | OPEN |
| MEDIUM-022 | Float usage in invoice item line_total | MEDIUM | `backend/core/serializers.py:391` | Decimal quantity converted to float, precision loss | Use Decimal arithmetic instead of float() | OPEN |
| LOW-023 | Negative amount validation only in DB constraint | LOW | `backend/core/models.py:95-200` | Direct model creation bypasses serializer validation | CHECK constraints sufficient, model clean() redundant | CLOSED |
| **AUDIT LOGGING** |
| MEDIUM-024 | Sensitive operations field changes not logged | MEDIUM | Multiple files | Update customer email, audit shows "Updated customer" with no details | Extend audit_field_changes() helper to Invoice, Payment updates | OPEN |
| MEDIUM-025 | Google OAuth state token not rate-limited | MEDIUM | `backend/core/views.py:586-620` | Flood OAuth start endpoint, fill session storage | Add `@ratelimit(key='ip', rate='10/m')` | OPEN |
| LOW-026 | Audit log potential secret exposure | LOW | Multiple files | Invoice note contains API key, logged in audit summary | Sanitize audit summary with regex redaction for common secret patterns | OPEN |

---

## Detailed Findings

### CRITICAL-002: AI Assistant get_payment_details Missing Org Filter

**Category:** Tenant Isolation (IDOR)  
**CWE:** CWE-639 (Authorization Bypass Through User-Controlled Key)  
**CVSS Score:** 8.1 (High) — AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:N

**Description:**
The `get_payment_details()` function in AI Assistant tools accepts a `payment_id` parameter (UUID) and retrieves payment information without validating that the payment belongs to the requesting user's organization.

**Location:**
- File: `backend/ai_assistant/tools.py`
- Line: ~450 (function `get_payment_details`)

**Vulnerable Code:**
```python
def get_payment_details(org, payment_id: str) -> dict:
    try:
        payment = Payment.objects.select_related("customer").get(id=payment_id)
        # ^^^ MISSING: organization=org filter
```

**Attack Scenario:**
1. Attacker discovers or guesses a payment UUID from another organization (e.g., via enumeration or leakage)
2. Attacker crafts AI prompt: "Show me details for payment f8e3d4c1-1234-5678-9abc-def012345678"
3. AI tool executes query without org filter
4. Payment details from victim organization returned to attacker
5. Attacker gains unauthorized access to payment amount, date, customer name, method, allocations

**Impact:**
- **Confidentiality:** HIGH — Full payment record exposure including customer PII, amounts, references
- **Integrity:** NONE — Read-only tool, no modification possible
- **Availability:** NONE — No resource exhaustion
- **Business Impact:** Regulatory violation (PCI-DSS, data protection), competitive intelligence leak

**Proof of Concept:**
```python
# Setup: Two organizations
org_a = Organization.objects.create(name="Victim Org")
org_b = Organization.objects.create(name="Attacker Org")
customer_a = Customer.objects.create(organization=org_a, name="Victim Customer")
payment_a = Payment.objects.create(
    organization=org_a, customer=customer_a,
    payment_date=date.today(), amount_minor=1000000,  # ₹10,000
    reference="CONF12345"
)

# Attack: Attacker in Org B asks AI about Org A's payment
result = get_payment_details(org_b, str(payment_a.id))
# Expected: {"error": "Payment not found"}
# Actual: Returns full payment details from Org A
```

**Remediation:**
```python
def get_payment_details(org, payment_id: str) -> dict:
    try:
        payment = Payment.objects.select_related("customer").get(
            id=payment_id,
            organization=org  # ADD THIS
        )
        # ... rest of function
```

**Verification:**
```python
# Test: test_security_tenant_isolation.py
def test_ai_tools_reject_cross_org_payment(multi_org_setup):
    org_a = multi_org_setup['org_a']
    org_b = multi_org_setup['org_b']
    payment_a = multi_org_setup['payment_a']
    
    result = get_payment_details(org_b, str(payment_a.id))
    assert "error" in result
    assert "not found" in result["error"].lower()
```

**Fix Priority:** P0 (Critical — patch immediately)  
**Estimated Effort:** 15 minutes (1 line change + test)

---

### CRITICAL-003: Reconciliation Match Confirmation Missing Invoice FK Validation

**Category:** Tenant Isolation (IDOR)  
**CWE:** CWE-284 (Improper Access Control)  
**CVSS Score:** 9.1 (Critical) — AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:N

**Description:**
The `confirm_match()` endpoint in bank reconciliation loads a ReconciliationMatch with organization validation, but then uses `match.invoice` without validating that the referenced invoice belongs to the same organization. An attacker can create a match in their organization pointing to a victim's invoice UUID, then confirm it to create a fraudulent payment allocation.

**Location:**
- File: `backend/reconciliation/views.py`
- Lines: 148-227 (function `confirm_match`)

**Vulnerable Code:**
```python
# Line 148: Match is org-scoped
match = ReconciliationMatch.objects.select_related(
    "transaction", "invoice__customer"
).get(id=match_id, organization=org)

# Line 162: Invoice used directly without validation
inv = match.invoice
amount = match.suggested_amount_minor

# Lines 173-192: Creates payment allocation in victim's org
with db_transaction.atomic():
    payment = Payment.objects.create(
        organization=org,  # Attacker's org
        customer=inv.customer,  # Victim's customer!
        # ...
    )
    alloc = PaymentAllocation.objects.create(
        organization=org,
        payment=payment,
        invoice=inv,  # Victim's invoice!
        amount_minor=amount,
    )
```

**Attack Scenario:**
1. Attacker imports legitimate bank statement in their organization
2. Attacker discovers or guesses victim invoice UUID (e.g., via timing attack on invoice number lookups)
3. Attacker manually creates ReconciliationMatch record (via Django admin or SQL injection) with:
   - `organization = attacker_org`
   - `invoice_id = victim_invoice_uuid`
   - `transaction = attacker_bank_transaction`
4. Attacker calls `POST /api/v1/reconciliation/matches/{match_id}/confirm`
5. Backend creates Payment and PaymentAllocation in attacker's org, but linked to victim's invoice
6. Victim's invoice shows as partially paid by attacker's organization

**Impact:**
- **Confidentiality:** HIGH — Attacker confirms victim invoice exists and can infer balance
- **Integrity:** HIGH — Fraudulent payment allocation created, corrupts financial records
- **Availability:** NONE
- **Business Impact:** Financial fraud, audit failure, data integrity breach, regulatory violation

**Proof of Concept:**
```python
# Setup
org_victim = Organization.objects.create(name="Victim")
org_attacker = Organization.objects.create(name="Attacker")

cust_victim = Customer.objects.create(organization=org_victim, name="Victim Customer")
inv_victim = Invoice.objects.create(
    organization=org_victim, customer=cust_victim,
    invoice_number="INV-001", total_minor=1000000, status="issued"
)

batch_attacker = ImportBatch.objects.create(organization=org_attacker, batch_type="bank_statement")
txn_attacker = BankTransaction.objects.create(
    organization=org_attacker, import_batch=batch_attacker,
    credit_minor=500000, transaction_date=date.today()
)

# Attack: Create match in attacker org pointing to victim invoice
match = ReconciliationMatch.objects.create(
    organization=org_attacker,
    transaction=txn_attacker,
    invoice=inv_victim,  # Cross-org reference!
    suggested_amount_minor=500000,
    status="suggested"
)

# Confirm match
client = APIClient()
client.force_authenticate(user=attacker_user)
client.credentials(HTTP_X_ORGANIZATION_ID=str(org_attacker.id))
response = client.post(f"/api/v1/reconciliation/matches/{match.id}/confirm")

# Expected: 400 "Invoice does not belong to your organization"
# Actual: 200, payment allocation created in attacker org for victim invoice
```

**Remediation:**
```python
# Line 162, after loading invoice:
inv = match.invoice
if inv.organization_id != org.id:
    return Response(
        {"detail": "Invoice does not belong to the active organization."},
        status=400,
    )

# Also validate transaction:
txn = match.transaction
if txn.organization_id != org.id:
    return Response(
        {"detail": "Transaction does not belong to the active organization."},
        status=400,
    )
```

**Verification:**
```python
# Test: test_security_tenant_isolation.py
def test_reconciliation_reject_cross_org_invoice(multi_org_setup, api_client):
    org_a, org_b = multi_org_setup['org_a'], multi_org_setup['org_b']
    invoice_b = multi_org_setup['invoice_b']
    
    # Create match in Org A pointing to Org B invoice (via direct model create)
    txn_a = BankTransaction.objects.create(organization=org_a, credit_minor=100000, ...)
    match = ReconciliationMatch.objects.create(
        organization=org_a, transaction=txn_a, invoice=invoice_b, ...
    )
    
    # Attempt to confirm match
    api_client.force_authenticate(user=multi_org_setup['owner_a'])
    api_client.credentials(HTTP_X_ORGANIZATION_ID=str(org_a.id))
    response = api_client.post(f"/api/v1/reconciliation/matches/{match.id}/confirm")
    
    assert response.status_code == 400
    assert "does not belong" in response.data["detail"].lower()
```

**Fix Priority:** P0 (Critical — patch immediately)  
**Estimated Effort:** 30 minutes (validation + tests)

---

### CRITICAL-005: Platform Admin Unrestricted Tenant Data Access

**Category:** Role-Based Access Control  
**CWE:** CWE-285 (Improper Authorization)  
**CVSS Score:** 7.5 (High) — AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:N

**Description:**
Platform admin endpoints (`audit_log_admin`, `org_list`, `user_list`) provide unrestricted access to all tenant financial data without business justification or audit trail. This violates the principle of least privilege and creates insider threat risk.

**Location:**
- File: `backend/platform_admin/views.py`
- Lines: 35-60 (function `audit_log_admin`)

**Vulnerable Code:**
```python
@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated, IsStaffPermission])
def audit_log_admin(request):
    """Platform-level audit log — all organizations."""
    logs = AuditLog.objects.select_related("actor", "organization")[:200]
    # ^^^ NO FILTER — returns all tenant audit logs
    return Response([...])
```

**Attack Scenario:**
1. Platform admin (support engineer) has legitimate is_staff access
2. Admin calls GET /api/platform/audit-logs without justification
3. Response includes all tenant audit logs: "invoice.created", "payment.created", customer names, amounts
4. Admin discovers competitor's customer list, revenue, payment patterns
5. No audit trail of this access (admin's actions not logged)

**Impact:**
- **Confidentiality:** HIGH — Full visibility into all tenant financial data
- **Integrity:** MEDIUM — Admin could use knowledge for social engineering or phishing
- **Availability:** NONE
- **Business Impact:** Insider threat, competitive intelligence leak, regulatory violation (unauthorized access to financial data)

**Threat Model:**
- Malicious admin: Sells customer lists to competitors
- Compromised admin account: Attacker exfiltrates all tenant data
- Curious admin: Browses data without need-to-know (privacy violation)

**Remediation:**
```python
@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated, IsStaffPermission])
def audit_log_admin(request):
    """Platform-level audit log — platform actions only."""
    # Only return platform-level actions (no tenant data)
    logs = AuditLog.objects.filter(
        organization__isnull=True  # Platform-level only
    ).select_related("actor")[:200]
    return Response([...])

# New endpoint for justified tenant access
@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated, IsStaffPermission])
def audit_log_tenant(request):
    """Access tenant audit logs with justification."""
    org_id = request.data.get("org_id")
    justification = request.data.get("justification")  # Required reason
    
    if not org_id or not justification:
        return Response({"detail": "org_id and justification required"}, status=400)
    
    # Log the access
    AuditLog.objects.create(
        organization_id=org_id,
        actor=request.user,
        action="platform_admin.tenant_audit_access",
        entity_type="audit_log",
        summary=f"Platform admin {request.user.email} accessed tenant audit logs. Reason: {justification}",
    )
    
    logs = AuditLog.objects.filter(organization_id=org_id).select_related("actor")[:200]
    return Response([...])
```

**Verification:**
```python
# Test: test_security_rbac.py
def test_platform_admin_no_default_tenant_access(api_client, multi_org_setup):
    admin = User.objects.create_user(username="admin", is_staff=True)
    
    # Create tenant audit log
    AuditLog.objects.create(
        organization=multi_org_setup['org_a'],
        action="invoice.created",
        entity_id="INV-001",
        summary="Sensitive tenant data"
    )
    
    # Admin calls default endpoint
    api_client.force_authenticate(user=admin)
    response = api_client.get("/api/platform/audit-logs")
    
    assert response.status_code == 200
    logs = response.data
    # Should NOT include tenant audit logs
    assert all(log['organization'] is None for log in logs)

def test_platform_admin_justified_tenant_access_logged(api_client, multi_org_setup):
    admin = User.objects.create_user(username="admin", is_staff=True)
    
    api_client.force_authenticate(user=admin)
    response = api_client.post("/api/platform/audit-logs/tenant", {
        "org_id": str(multi_org_setup['org_a'].id),
        "justification": "Support ticket #12345: investigate payment issue"
    })
    
    assert response.status_code == 200
    # Verify access was logged
    access_log = AuditLog.objects.filter(
        organization=multi_org_setup['org_a'],
        action="platform_admin.tenant_audit_access",
        actor=admin
    ).first()
    assert access_log is not None
    assert "Support ticket #12345" in access_log.summary
```

**Additional Requirements:**
1. Create platform admin dashboard showing:
   - Number of tenant data access requests
   - Trend analysis (unusual spike in access)
2. Alerting: Email security team when admin accesses >10 tenant records/day
3. Retention: Keep platform admin access logs for 7 years (regulatory)

**Fix Priority:** P0 (Critical — patch immediately)  
**Estimated Effort:** 2 hours (refactor + new endpoint + tests + migration)

---

### CRITICAL-007: Suspended Organization Users Not Blocked from API

**Category:** Authentication & Authorization  
**CWE:** CWE-285 (Improper Authorization)  
**CVSS Score:** 7.1 (High) — AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:N/A:N

**Description:**
The `HasOrganizationAccess` permission class checks that a user has an active membership, but does not verify the organization's status. Users in suspended organizations (e.g., non-payment, terms violation) can continue accessing all API endpoints.

**Location:**
- File: `backend/core/permissions.py`
- Lines: 16-30 (class `HasOrganizationAccess.has_permission`)

**Vulnerable Code:**
```python
membership = Membership.objects.select_related("organization").filter(
    user=request.user,
    organization_id=org_id,
    active=True,  # Only checks membership active, not org status
).first()
```

**Attack Scenario:**
1. Customer fails to pay subscription for 60 days
2. Admin manually sets `Organization.status = 'suspended'` via Django admin
3. Users in that organization continue to:
   - View all invoices, customers, payments
   - Create new invoices
   - Export financial data
4. Organization effectively gets free service after suspension

**Impact:**
- **Confidentiality:** HIGH — Suspended org users retain data access
- **Integrity:** HIGH — Suspended org users can modify records
- **Availability:** NONE
- **Business Impact:** Revenue loss (free service), compliance issue (should block access on suspension)

**Proof of Concept:**
```python
# Setup
org = Organization.objects.create(name="Test Org", status=Organization.Status.ACTIVE)
user = User.objects.create_user(username="user@test.com", password="pass")
Membership.objects.create(organization=org, user=user, role="owner", active=True)

# User can access API
client = APIClient()
client.force_authenticate(user=user)
client.credentials(HTTP_X_ORGANIZATION_ID=str(org.id))
response = client.get("/api/v1/customers/")
assert response.status_code == 200  # Success

# Admin suspends organization
org.status = Organization.Status.SUSPENDED
org.save()

# User SHOULD be blocked, but isn't
response = client.get("/api/v1/customers/")
assert response.status_code == 200  # Still succeeds! (BUG)
# Expected: 403 "Organization is suspended"
```

**Remediation:**
```python
# Line 20-24 in permissions.py
membership = Membership.objects.select_related("organization").filter(
    user=request.user,
    organization_id=org_id,
    active=True,
    organization__status=Organization.Status.ACTIVE,  # ADD THIS
).first()

if not membership:
    return False
```

**Edge Cases:**
- **Closed organizations:** Also block (status='closed')
- **Suspended then reactivated:** Should immediately grant access (no issue)
- **Partial suspension:** Future feature — suspend specific modules (e.g., block invoice creation but allow read-only access). Not in scope for Phase 1.

**Verification:**
```python
# Test: test_security_auth.py
def test_suspended_org_blocks_api_access(api_client):
    org = Organization.objects.create(name="Test", status=Organization.Status.ACTIVE)
    user = User.objects.create_user(username="user@test.com", password="pass")
    Membership.objects.create(organization=org, user=user, role="owner", active=True)
    
    # User can access when active
    api_client.force_authenticate(user=user)
    api_client.credentials(HTTP_X_ORGANIZATION_ID=str(org.id))
    response = api_client.get("/api/v1/customers/")
    assert response.status_code == 200
    
    # Suspend organization
    org.status = Organization.Status.SUSPENDED
    org.save()
    
    # User should be blocked
    response = api_client.get("/api/v1/customers/")
    assert response.status_code == 403
    assert "suspended" in response.data.get("detail", "").lower()

def test_closed_org_blocks_api_access(api_client):
    org = Organization.objects.create(name="Test", status=Organization.Status.CLOSED)
    user = User.objects.create_user(username="user@test.com", password="pass")
    Membership.objects.create(organization=org, user=user, role="owner", active=True)
    
    api_client.force_authenticate(user=user)
    api_client.credentials(HTTP_X_ORGANIZATION_ID=str(org.id))
    response = api_client.get("/api/v1/customers/")
    assert response.status_code == 403
```

**User Experience Considerations:**
- Return 403 with clear message: "Your organization access has been suspended. Contact support@finpilot.com."
- Frontend should detect 403 on initial load and show suspension banner instead of crashing
- Support endpoint to check org status: `GET /api/v1/organizations/{id}/status` (unauthenticated)

**Fix Priority:** P0 (Critical — patch immediately)  
**Estimated Effort:** 15 minutes (1 line change + tests)

---

### HIGH-010: Sign-In Endpoint Missing Brute-Force Protection

**Category:** Authentication  
**CWE:** CWE-307 (Improper Restriction of Excessive Authentication Attempts)  
**CVSS Score:** 7.5 (High) — AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:N/A:N

**Description:**
The `/api/v1/auth/sign-in` endpoint has no rate limiting, account lockout, or CAPTCHA. An attacker can attempt unlimited login attempts, enabling credential stuffing and brute-force attacks.

**Location:**
- File: `backend/core/views.py`
- Lines: 424-445 (function `sign_in`)

**Vulnerable Code:**
```python
@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def sign_in(request):
    # NO RATE LIMITING
    username = payload.get("username", "").strip().lower()
    password = payload.get("password", "")
    user = authenticate(request, username=username, password=password)
    if user is None:
        # NO ACCOUNT LOCKOUT
        return Response({"detail": "Email or password is incorrect."}, status=400)
```

**Attack Scenario:**
1. Attacker obtains list of common passwords (rockyou.txt, 14M passwords)
2. Attacker targets high-value accounts (CEO email from company website)
3. Attacker scripts unlimited login attempts:
   ```python
   for password in common_passwords:
       response = requests.post("https://finpilot.ai/api/v1/auth/sign-in", json={
           "username": "ceo@victimcompany.com",
           "password": password
       })
       if response.status_code == 200:
           print(f"Success: {password}")
           break
   ```
4. After 1000 attempts/second × 24 hours, attacker tries 86M passwords
5. Weak password cracked, attacker gains full account access

**Impact:**
- **Confidentiality:** HIGH — Account compromise leads to full data access
- **Integrity:** HIGH — Attacker can modify financial records
- **Availability:** MEDIUM — High request volume may DoS the endpoint
- **Business Impact:** Account takeover, financial fraud, reputation damage

**Industry Standards Violated:**
- OWASP ASVS 2.2.1: "Verify that anti-automation controls are effective"
- PCI-DSS 8.1.6: "Limit repeated access attempts"
- NIST SP 800-63B: Require throttling after failed authentication

**Remediation (Multi-Layer Defense):**

**Layer 1: IP-Based Rate Limiting**
```python
from django_ratelimit.decorators import ratelimit

@ratelimit(key='ip', rate='5/m', method='POST')
@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def sign_in(request):
    # Allow 5 attempts per minute per IP
    # django-ratelimit automatically returns 429 on rate limit
```

**Layer 2: Account-Based Lockout**
```python
from django.core.cache import cache

def sign_in(request):
    username = payload.get("username", "").strip().lower()
    
    # Check if account is locked
    lockout_key = f"lockout:{username}"
    if cache.get(lockout_key):
        return Response({
            "detail": "Account temporarily locked due to too many failed attempts. Try again in 5 minutes.",
            "error_type": "account_locked"
        }, status=429)
    
    user = authenticate(...)
    if user is None:
        # Track failed attempts
        fail_key = f"failed_login:{username}"
        failures = cache.get(fail_key, 0) + 1
        cache.set(fail_key, failures, timeout=300)  # 5 minutes
        
        if failures >= 5:
            # Lock account for 5 minutes
            cache.set(lockout_key, True, timeout=300)
            return Response({
                "detail": "Too many failed attempts. Account locked for 5 minutes.",
                "error_type": "account_locked"
            }, status=429)
        
        return Response({"detail": "Email or password is incorrect."}, status=400)
    
    # Success: clear failed attempts
    cache.delete(f"failed_login:{username}")
```

**Layer 3: Exponential Backoff (Optional)**
```python
# After N failures, increase lockout duration
lockout_duration = min(300 * (2 ** (failures // 5)), 3600)  # Max 1 hour
```

**Layer 4: CAPTCHA After N Failures (Phase 2)**
- After 3 failures, require CAPTCHA (Google reCAPTCHA v3)
- Protects against distributed attacks (botnet with many IPs)

**Configuration:**
```python
# settings.py
RATELIMIT_ENABLE = True  # Disable in tests
RATELIMIT_USE_CACHE = 'default'  # Use Redis cache

# Redis for failure tracking
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.redis.RedisCache',
        'LOCATION': os.environ.get('REDIS_URL', 'redis://127.0.0.1:6379/1'),
    }
}
```

**Verification:**
```python
# Test: test_security_auth.py
def test_brute_force_protection_ip_rate_limit(api_client):
    # 5 attempts allowed per minute
    for i in range(5):
        response = api_client.post("/api/v1/auth/sign-in", {
            "username": "user@test.com", "password": "wrong"
        })
        assert response.status_code == 400  # Failed login
    
    # 6th attempt blocked
    response = api_client.post("/api/v1/auth/sign-in", {
        "username": "user@test.com", "password": "wrong"
    })
    assert response.status_code == 429
    assert "rate limit" in response.data.get("detail", "").lower()

def test_brute_force_account_lockout(api_client):
    User.objects.create_user(username="user@test.com", password="correct")
    
    # 5 failed attempts
    for i in range(5):
        response = api_client.post("/api/v1/auth/sign-in", {
            "username": "user@test.com", "password": "wrong"
        })
    
    # Account locked
    response = api_client.post("/api/v1/auth/sign-in", {
        "username": "user@test.com", "password": "correct"  # Even correct password fails
    })
    assert response.status_code == 429
    assert "locked" in response.data.get("detail", "").lower()
    
    # Wait 5 minutes (use freezegun to mock time)
    with freeze_time(timezone.now() + timedelta(minutes=6)):
        response = api_client.post("/api/v1/auth/sign-in", {
            "username": "user@test.com", "password": "correct"
        })
        assert response.status_code == 200  # Unlocked
```

**Monitoring & Alerting:**
- Create Celery task to email security team when >100 lockouts/hour (potential attack)
- Dashboard: Show lockout count by username (identify targeted accounts)
- Log all lockout events to AuditLog with IP address

**Fix Priority:** P0 (Critical — patch immediately)  
**Estimated Effort:** 2 hours (rate limit + lockout + tests + Redis setup)

---

### HIGH-019: Payment Allocation Exceeds Invoice Balance

**Category:** Financial Integrity  
**CWE:** CWE-682 (Incorrect Calculation)  
**CVSS Score:** 6.5 (Medium) — AV:N/AC:L/PR:L/UI:N/S:U/C:N/I:H/A:N

**Description:**
The `PaymentSerializer` validates that the sum of allocations does not exceed the payment amount, but does not validate that each individual allocation does not exceed the invoice's outstanding balance. This allows over-payment of invoices, breaking the financial integrity invariant: `invoice.total = invoice.paid + invoice.outstanding`.

**Location:**
- File: `backend/core/serializers.py`
- Lines: 764-820 (class `PaymentSerializer`, method `create` and `validate`)

**Vulnerable Code:**
```python
def validate(self, data):
    # Validates allocations sum <= payment amount
    alloc_total = sum(a["amount_minor"] for a in allocations_data)
    if alloc_total > amount:
        raise serializers.ValidationError(
            {"allocations_input": "Total allocations exceed payment amount."}
        )
    # MISSING: Check each allocation <= invoice outstanding balance
```

**Attack Scenario:**
1. Invoice INV-001 has total ₹10,000, already paid ₹8,000, outstanding ₹2,000
2. Attacker creates payment of ₹10,000 and allocates ₹10,000 to INV-001
3. Validation passes (₹10,000 allocation <= ₹10,000 payment)
4. Database creates allocation, invoice now shows:
   - Total: ₹10,000
   - Paid: ₹18,000 (₹8,000 + ₹10,000)
   - Outstanding: -₹8,000 (NEGATIVE!)
5. Aging report and dashboard show incorrect balances

**Impact:**
- **Confidentiality:** NONE
- **Integrity:** HIGH — Financial records corrupted, negative balances
- **Availability:** NONE
- **Business Impact:** Incorrect financial reporting, audit failure, overpayment accounting error

**Proof of Concept:**
```python
# Setup
org = Organization.objects.create(name="Test")
customer = Customer.objects.create(organization=org, name="Test Customer")
invoice = Invoice.objects.create(
    organization=org, customer=customer,
    invoice_number="INV-001", total_minor=1000000,  # ₹10,000
    status="issued"
)
# Partial payment already allocated
payment_1 = Payment.objects.create(
    organization=org, customer=customer, amount_minor=800000
)
PaymentAllocation.objects.create(
    organization=org, payment=payment_1, invoice=invoice, amount_minor=800000
)
# Outstanding balance: ₹2,000

# Attack: Allocate ₹10,000 to invoice with ₹2,000 outstanding
client = APIClient()
client.force_authenticate(user=owner)
client.credentials(HTTP_X_ORGANIZATION_ID=str(org.id))
response = client.post("/api/v1/payments/", {
    "customer": str(customer.id),
    "payment_date": "2024-01-15",
    "amount_minor": 1000000,  # ₹10,000
    "currency": "INR",
    "method": "bank_transfer",
    "allocations_input": [
        {"invoice": str(invoice.id), "amount_minor": 1000000}  # ₹10,000 to ₹2,000 invoice!
    ]
})

# Expected: 400 "Allocation exceeds invoice outstanding balance"
# Actual: 201, allocation created, invoice has negative balance
```

**Remediation:**
```python
def validate(self, data):
    org = self.context["request"].membership.organization
    allocations_data = data.get("allocations_input", [])
    
    for alloc_input in allocations_data:
        invoice_id = alloc_input["invoice"]
        alloc_amount = alloc_input["amount_minor"]
        
        # Load invoice with select_for_update to prevent race condition
        try:
            invoice = Invoice.objects.select_for_update().get(
                id=invoice_id,
                organization=org
            )
        except Invoice.DoesNotExist:
            raise serializers.ValidationError({
                "allocations_input": f"Invoice {invoice_id} not found."
            })
        
        # Calculate outstanding balance
        paid = sum(
            a.amount_minor
            for a in invoice.allocations.filter(reversed_at__isnull=True)
        )
        outstanding = invoice.total_minor - paid
        
        # Validate allocation <= outstanding
        if alloc_amount > outstanding:
            raise serializers.ValidationError({
                "allocations_input": (
                    f"Allocation of ₹{alloc_amount/100:.2f} exceeds invoice "
                    f"{invoice.invoice_number} outstanding balance of "
                    f"₹{outstanding/100:.2f}."
                )
            })
    
    # Existing validation for allocation sum <= payment amount
    alloc_total = sum(a["amount_minor"] for a in allocations_data)
    if alloc_total > data.get("amount_minor"):
        raise serializers.ValidationError(...)
    
    return data
```

**Race Condition Protection:**
The fix includes `select_for_update()` to lock the invoice row during validation. Without this, two concurrent payment allocations could both pass validation and create over-allocations.

**Verification:**
```python
# Test: test_security_financial.py
def test_payment_allocation_respects_invoice_balance(api_client, multi_org_setup):
    org = multi_org_setup['org_a']
    customer = multi_org_setup['customer_a']
    invoice = Invoice.objects.create(
        organization=org, customer=customer,
        invoice_number="INV-001", total_minor=1000000, status="issued"
    )
    
    # Partial payment: ₹8,000 allocated
    payment_1 = Payment.objects.create(
        organization=org, customer=customer, amount_minor=800000
    )
    PaymentAllocation.objects.create(
        organization=org, payment=payment_1, invoice=invoice, amount_minor=800000
    )
    
    # Attempt to allocate ₹10,000 to invoice with ₹2,000 outstanding
    api_client.force_authenticate(user=multi_org_setup['owner_a'])
    api_client.credentials(HTTP_X_ORGANIZATION_ID=str(org.id))
    response = api_client.post("/api/v1/payments/", {
        "customer": str(customer.id),
        "payment_date": "2024-01-15",
        "amount_minor": 1000000,
        "currency": "INR",
        "method": "bank_transfer",
        "allocations_input": [
            {"invoice": str(invoice.id), "amount_minor": 1000000}
        ]
    })
    
    assert response.status_code == 400
    assert "exceeds" in response.data["allocations_input"][0].lower()
    assert "outstanding balance" in response.data["allocations_input"][0].lower()
    
    # Verify no allocation created
    assert PaymentAllocation.objects.filter(invoice=invoice).count() == 1

def test_concurrent_allocations_no_over_allocation(multi_org_setup):
    """Test race condition protection with concurrent requests."""
    import threading
    org = multi_org_setup['org_a']
    customer = multi_org_setup['customer_a']
    invoice = Invoice.objects.create(
        organization=org, customer=customer,
        invoice_number="INV-001", total_minor=1000000, status="issued"
    )
    
    results = []
    def allocate_payment():
        client = APIClient()
        client.force_authenticate(user=multi_org_setup['owner_a'])
        client.credentials(HTTP_X_ORGANIZATION_ID=str(org.id))
        response = client.post("/api/v1/payments/", {
            "customer": str(customer.id),
            "payment_date": "2024-01-15",
            "amount_minor": 600000,  # ₹6,000
            "currency": "INR",
            "method": "bank_transfer",
            "allocations_input": [
                {"invoice": str(invoice.id), "amount_minor": 600000}
            ]
        })
        results.append(response.status_code)
    
    # Launch two concurrent requests (each trying to allocate ₹6,000 to ₹10,000 invoice)
    threads = [threading.Thread(target=allocate_payment) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    
    # Exactly one should succeed, one should fail
    assert results.count(201) == 1
    assert results.count(400) == 1
    
    # Verify total allocated <= invoice total
    total_allocated = sum(
        a.amount_minor
        for a in invoice.allocations.filter(reversed_at__isnull=True)
    )
    assert total_allocated <= invoice.total_minor
```

**Additional Validation:**
Consider adding a database constraint (Phase 2):
```sql
CREATE OR REPLACE FUNCTION check_invoice_over_payment()
RETURNS TRIGGER AS $$
BEGIN
    IF (SELECT COALESCE(SUM(amount_minor), 0)
        FROM core_paymentallocation
        WHERE invoice_id = NEW.invoice_id
          AND reversed_at IS NULL
       ) > (SELECT total_minor FROM core_invoice WHERE id = NEW.invoice_id)
    THEN
        RAISE EXCEPTION 'Invoice allocation exceeds invoice total';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
```

**Fix Priority:** P1 (High — patch in next release)  
**Estimated Effort:** 2 hours (validation + race condition protection + tests)

---

## Appendix A: Testing Methodology

### Multi-Organization Test Pattern
```python
@pytest.fixture
def multi_org_setup(db):
    # Create Org A
    org_a = Organization.objects.create(name="Org A", state="07")
    owner_a = User.objects.create_user(username="owner_a@test.com", password="pass")
    Membership.objects.create(organization=org_a, user=owner_a, role="owner")
    customer_a = Customer.objects.create(organization=org_a, name="Customer A")
    invoice_a = Invoice.objects.create(
        organization=org_a, customer=customer_a,
        invoice_number="INV-A-001", total_minor=1000000, status="issued"
    )
    
    # Create Org B (mirror structure)
    org_b = Organization.objects.create(name="Org B", state="27")
    owner_b = User.objects.create_user(username="owner_b@test.com", password="pass")
    Membership.objects.create(organization=org_b, user=owner_b, role="owner")
    customer_b = Customer.objects.create(organization=org_b, name="Customer B")
    invoice_b = Invoice.objects.create(
        organization=org_b, customer=customer_b,
        invoice_number="INV-B-001", total_minor=2000000, status="issued"
    )
    
    return {
        'org_a': org_a, 'owner_a': owner_a, 'customer_a': customer_a, 'invoice_a': invoice_a,
        'org_b': org_b, 'owner_b': owner_b, 'customer_b': customer_b, 'invoice_b': invoice_b,
    }

def test_idor_pattern(api_client, multi_org_setup):
    """Pattern: User in Org A cannot access Org B resources."""
    # Authenticate as Org A owner
    api_client.force_authenticate(user=multi_org_setup['owner_a'])
    api_client.credentials(HTTP_X_ORGANIZATION_ID=str(multi_org_setup['org_a'].id))
    
    # Attempt to access Org B resource
    response = api_client.get(f"/api/v1/customers/{multi_org_setup['customer_b'].id}/")
    
    # Expected: 404 or 403
    assert response.status_code in [404, 403]
```

---

## Appendix B: Compliance Mapping

| Finding | OWASP Top 10 | CWE | PCI-DSS | GDPR | SOC 2 |
|---------|-------------|-----|---------|------|-------|
| CRITICAL-002 (AI tools IDOR) | A01:2021 Broken Access Control | CWE-639 | 7.1, 7.2 | Art 32 | CC6.1 |
| CRITICAL-003 (Reconciliation IDOR) | A01:2021 Broken Access Control | CWE-284 | 7.1 | Art 32 | CC6.1 |
| CRITICAL-005 (Platform admin access) | A01:2021 Broken Access Control | CWE-285 | 7.1, 7.2.3 | Art 32 | CC6.2 |
| CRITICAL-007 (Suspended org bypass) | A01:2021 Broken Access Control | CWE-285 | 7.2.4 | — | CC6.1 |
| CRITICAL-008 (No password reset) | A07:2021 ID & Auth Failures | CWE-640 | 8.2.4 | — | CC6.1 |
| HIGH-010 (No brute-force protection) | A07:2021 ID & Auth Failures | CWE-307 | 8.1.6 | — | CC6.1 |
| HIGH-019 (Over-allocation) | A04:2021 Insecure Design | CWE-682 | — | — | CC7.2 |

---

## Appendix C: Risk Scoring Matrix

**Likelihood:**
- **High:** Exploitable with standard tools, no special access required
- **Medium:** Requires insider knowledge or moderate skill
- **Low:** Requires deep system knowledge or multiple preconditions

**Impact:**
- **Critical:** Full system compromise, mass data breach, financial fraud
- **High:** Single-org data breach, significant financial loss
- **Medium:** Limited data exposure, integrity violation
- **Low:** Informational, no direct damage

| Finding | Likelihood | Impact | Risk Level |
|---------|------------|--------|------------|
| CRITICAL-002 (AI tools) | High | High | **CRITICAL** |
| CRITICAL-003 (Reconciliation) | Medium | Critical | **CRITICAL** |
| CRITICAL-005 (Platform admin) | Medium | High | **HIGH** |
| CRITICAL-007 (Suspended org) | High | High | **CRITICAL** |
| CRITICAL-008 (Password reset) | Low | High | **HIGH** |
| HIGH-010 (Brute force) | High | High | **CRITICAL** |
| HIGH-019 (Over-allocation) | Medium | Medium | **MEDIUM** |

---

**Report Status:** OPEN — Awaiting implementation  
**Next Review:** After Phase 1 fixes completed  
**Report Version:** 1.0 (2025-01-25)
