# Role-Permission Matrix — FinPilot AI

**Generated:** 2025-01-25  
**Source:** Code analysis of `backend/core/permissions.py` and all viewsets  
**Verification Status:** DERIVED FROM CODE — Needs test coverage

---

## Role Definitions

| Role | Code | Description | Business Function |
|------|------|-------------|-------------------|
| **Business Owner** | `owner` | Full control over organization | CEO, Founder, Managing Partner |
| **Finance Manager** | `manager` | Financial operations + policy approval | CFO, Finance Controller |
| **Accountant** | `accountant` | Create/edit financial records | Bookkeeper, Accountant |
| **Collections Executive** | `collector` | Record payments, follow up on receivables | AR Specialist, Collections Agent |
| **Viewer** | `viewer` | Read-only access to reports | Analyst, Auditor, External Consultant |
| **Platform Admin** | `staff` | System administration (not in Membership enum) | FinPilot Support Engineer |

### Permission Groups (from permissions.py)

```python
WRITE_ROLES = {Membership.Role.OWNER, Membership.Role.MANAGER, Membership.Role.ACCOUNTANT}
FINANCE_ROLES = {Membership.Role.OWNER, Membership.Role.MANAGER}
ALL_ROLES = {r.value for r in Membership.Role}
```

**Note:** `collector` role is in the enum but not explicitly in WRITE_ROLES or FINANCE_ROLES. Need to verify intended permissions.

---

## Endpoint Permission Matrix

Legend:
- ✅ **Allowed** — Full access to operation
- ⚠️ **Partial** — Conditional access (e.g., own records only)
- ❌ **Denied** — Operation blocked (403 or 404)
- 🔍 **Read-Only** — GET/HEAD/OPTIONS only
- ❓ **Unclear** — Not explicitly defined in code, needs verification

### Core Financial Records

| Endpoint | Method | Owner | Manager | Accountant | Collector | Viewer | Platform Admin |
|----------|--------|-------|---------|------------|-----------|--------|----------------|
| **Organizations** |
| `/api/v1/organizations/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ (no X-Org-ID) |
| `/api/v1/organizations/` | POST | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ (no org check) |
| `/api/v1/organizations/{id}/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| `/api/v1/organizations/{id}/` | PUT/PATCH | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| **Customers** |
| `/api/v1/customers/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| `/api/v1/customers/` | POST | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| `/api/v1/customers/{id}/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| `/api/v1/customers/{id}/` | PUT/PATCH | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| `/api/v1/customers/{id}/opt_out/` | POST | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| **Invoices** |
| `/api/v1/invoices/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| `/api/v1/invoices/` | POST | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| `/api/v1/invoices/{id}/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| `/api/v1/invoices/{id}/` | PUT/PATCH | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| `/api/v1/invoices/{id}/void/` | POST | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| **Payments** |
| `/api/v1/payments/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| `/api/v1/payments/` | POST | ✅ | ✅ | ✅ | ✅ (?) | ❌ | ❌ |
| `/api/v1/payments/{id}/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| `/api/v1/payments/{id}/allocations/{alloc_id}/reverse/` | POST | ✅ | ✅ | ✅ | ❓ | ❌ | ❌ |

**❓ Question:** Should `collector` role be able to create payments? Code shows `WRITE_ROLES` excludes `collector`, but business logic suggests collections executives record payments. **Needs clarification.**

### Reports & Dashboards

| Endpoint | Method | Owner | Manager | Accountant | Collector | Viewer | Platform Admin |
|----------|--------|-------|---------|------------|-----------|--------|----------------|
| **Dashboard** |
| `/api/v1/dashboard/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| **Aging Report** |
| `/api/v1/aging/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| **Audit Logs** |
| `/api/v1/audit-logs/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| **Team Members** |
| `/api/v1/members/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |

**Note:** All report endpoints use `HasOrganizationAccess` which allows GET for all roles. This is correct — all users can view reports.

### Data Import/Export

| Endpoint | Method | Owner | Manager | Accountant | Collector | Viewer | Platform Admin |
|----------|--------|-------|---------|------------|-----------|--------|----------------|
| **Invoice Import** |
| `/api/v1/imports/invoices/template.csv` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| `/api/v1/imports/invoices/upload/` | POST | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| `/api/v1/imports/invoices/{batch_id}/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| `/api/v1/imports/invoices/{batch_id}/commit/` | POST | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| **Data Export** |
| `/api/v1/exports/invoices/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| `/api/v1/exports/customers/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| `/api/v1/exports/payments/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |

**Note:** Export endpoints use `HasOrganizationAccess` permission, which allows GET for all roles. This matches business requirement (all users can export data they can view).

### Reminders & Collections

| Endpoint | Method | Owner | Manager | Accountant | Collector | Viewer | Platform Admin |
|----------|--------|-------|---------|------------|-----------|--------|----------------|
| **Reminder Templates** |
| `/api/v1/reminders/templates/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| `/api/v1/reminders/templates/` | POST | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| `/api/v1/reminders/templates/{id}/` | PUT/PATCH | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| `/api/v1/reminders/templates/{id}/approve-revision/` | POST | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ |
| **Reminder Policies** |
| `/api/v1/reminders/policies/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| `/api/v1/reminders/policies/` | POST | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| `/api/v1/reminders/policies/{id}/` | PUT/PATCH | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| `/api/v1/reminders/policies/{id}/activate-auto/` | POST | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ |
| **Reminder Jobs** |
| `/api/v1/reminders/jobs/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| `/api/v1/reminders/jobs/{id}/approve/` | POST | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ |
| `/api/v1/reminders/jobs/{id}/reject/` | POST | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ |
| **Reminder Schedules** |
| `/api/v1/reminders/schedules/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| `/api/v1/reminders/schedules/` | POST | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| `/api/v1/reminders/schedules/{id}/` | PUT/PATCH | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |

**Key Restrictions:**
- **Template revision approval:** Only `FINANCE_ROLES` (Owner, Manager) can approve template changes
- **Auto-send activation:** Only `FINANCE_ROLES` can enable automatic reminder sending
- **Job approval/rejection:** Only `FINANCE_ROLES` can approve or reject reminder jobs

**❓ Question:** Should `collector` role be able to approve reminder jobs? They are collections executives and handle customer communication. **Business decision needed.**

### Bank Reconciliation

| Endpoint | Method | Owner | Manager | Accountant | Collector | Viewer | Platform Admin |
|----------|--------|-------|---------|------------|-----------|--------|----------------|
| **Bank Statement Upload** |
| `/api/v1/reconciliation/upload/` | POST | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| `/api/v1/reconciliation/batch/{id}/confirm/` | POST | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| **Reconciliation Matches** |
| `/api/v1/reconciliation/matches/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| `/api/v1/reconciliation/matches/{id}/confirm/` | POST | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| `/api/v1/reconciliation/matches/{id}/reject/` | POST | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |

**Note:** Reconciliation uses `HasOrganizationAccess` which limits POST to `WRITE_ROLES`. Collector cannot confirm matches (creates payment allocations).

### AI Assistant

| Endpoint | Method | Owner | Manager | Accountant | Collector | Viewer | Platform Admin |
|----------|--------|-------|---------|------------|-----------|--------|----------------|
| `/api/v1/assistant/` | POST | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |

**Note:** AI Assistant is read-only (no mutations), so all roles have access. This is correct — even `viewer` role can ask questions about data they're authorized to see.

**Security Consideration:** AI Assistant tools must enforce org scoping on ALL queries. See CRITICAL-002 in security audit.

### Cash Flow Forecasting

| Endpoint | Method | Owner | Manager | Accountant | Collector | Viewer | Platform Admin |
|----------|--------|-------|---------|------------|-----------|--------|----------------|
| `/api/v1/forecast/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |

**Note:** Forecast service uses data from invoices and payments — read-only operation, all roles can access.

### Notifications

| Endpoint | Method | Owner | Manager | Accountant | Collector | Viewer | Platform Admin |
|----------|--------|-------|---------|------------|-----------|--------|----------------|
| `/api/v1/notifications/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| `/api/v1/notifications/{id}/mark-read/` | POST | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| `/api/v1/notifications/mark-all-read/` | POST | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |

**Note:** Users can only manage their own notifications (filtered by `recipient=request.user`). Org scoping also applied.

### Platform Administration

| Endpoint | Method | Owner | Manager | Accountant | Collector | Viewer | Platform Admin |
|----------|--------|-------|---------|------------|-----------|--------|----------------|
| `/api/platform/organizations/` | GET | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ |
| `/api/platform/users/` | GET | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ |
| `/api/platform/audit-logs/` | GET | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ (no tenant data) |

**Security Issue:** Platform admin endpoints currently expose ALL tenant data without filtering. See CRITICAL-005 in security audit.

**Recommended:**
- `/api/platform/audit-logs/` should return only platform-level actions (`organization__isnull=True`)
- Create new `/api/platform/tenant-access/` endpoint that requires justification and logs access

### Authentication (Public Endpoints)

| Endpoint | Method | Owner | Manager | Accountant | Collector | Viewer | Platform Admin |
|----------|--------|-------|---------|------------|-----------|--------|----------------|
| `/api/v1/auth/csrf/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| `/api/v1/auth/sign-in/` | POST | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| `/api/v1/auth/register/` | POST | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| `/api/v1/auth/sign-out/` | POST | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| `/api/v1/auth/me/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| `/api/v1/auth/google/start/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| `/api/v1/auth/google/callback/` | GET | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |

**Note:** Auth endpoints use `AllowAny` permission. These are public by design.

---

## Role Capability Summary

### Business Owner (owner)
**All Permissions** — Full control over organization
- Create/edit all financial records
- Manage team members (add/remove, change roles)
- Approve reminders and templates
- Activate automatic reminder sending
- Access all reports and exports
- Manage organization settings

### Finance Manager (manager)
**Financial Operations + Policy Approval**
- Create/edit all financial records
- Approve reminders and templates
- Activate automatic reminder sending
- Access all reports and exports
- Cannot manage team members (owner-only)

### Accountant (accountant)
**Create/Edit Financial Records**
- Create/edit customers, invoices, payments
- Upload and commit invoice imports
- Manage bank reconciliation (upload, confirm matches)
- Create reminder templates and schedules (but cannot approve revisions or activate auto-send)
- Access all reports and exports
- Read-only access to reminder policies

### Collections Executive (collector)
**❓ Unclear Permissions — Needs Business Clarification**

**Current Implementation (from code):**
- Read access to all data (customers, invoices, payments, reports)
- **Cannot create or edit** financial records (not in WRITE_ROLES)
- **Cannot approve** reminders (not in FINANCE_ROLES)

**Expected Business Role:**
- Record customer payments (create Payment records)
- Manage reminder workflows (approve/reject reminder jobs)
- View aging reports and overdue invoices
- Contact customers about overdue payments

**Recommendation:** Add `collector` to WRITE_ROLES with restricted scope:
```python
# Allow collector to create payments (but not invoices or customers)
class CanRecordPayments(BasePermission):
    def has_permission(self, request, view):
        membership = getattr(request, "membership", None)
        if not membership:
            return False
        return membership.role in {
            Membership.Role.OWNER,
            Membership.Role.MANAGER,
            Membership.Role.ACCOUNTANT,
            Membership.Role.COLLECTOR,  # ADD THIS
        }
```

Apply this permission to `PaymentViewSet` only, while keeping `WRITE_ROLES` for other viewsets.

### Viewer (viewer)
**Read-Only Access**
- View all financial data (customers, invoices, payments)
- View all reports (dashboard, aging, audit logs)
- Export data (invoices, customers, payments)
- Ask AI Assistant questions
- **Cannot create or edit** any records
- **Cannot approve** any workflows

**Use Cases:**
- External auditors reviewing financial records
- Board members monitoring company finances
- Analysts generating reports

### Platform Admin (staff)
**System Administration — No Tenant Data Access**

**Current (Insecure):**
- View all organizations
- View all users
- View ALL tenant audit logs (including sensitive financial data)

**Recommended (Secure):**
- View platform-level metrics (org count, user count, system health)
- View platform-level audit logs only (auth events, org creation, subscription changes)
- **Justified Access:** Access tenant data only with explicit justification (support ticket), logged in audit trail

---

## Permission Inheritance & Hierarchy

```
Platform Admin (staff)
  └─ [No tenant access by default]

Business Owner (owner)
  └─ All permissions within organization
      ├─ Finance Manager (manager)
      │   └─ All financial ops + approvals
      │       └─ Accountant (accountant)
      │           └─ Create/edit records
      │               └─ Collections Executive (collector) [❓ unclear]
      │                   └─ Viewer (viewer)
      │                       └─ Read-only
```

**Note:** This is a flat role system (no true hierarchy in code). The diagram shows functional capability nesting, not code inheritance.

---

## Verification Test Cases

### Test: Viewer Cannot Create Invoice
```python
def test_viewer_cannot_create_invoice(api_client, multi_org_setup):
    viewer = User.objects.create_user(username="viewer@test.com", password="pass")
    Membership.objects.create(
        organization=multi_org_setup['org_a'],
        user=viewer,
        role=Membership.Role.VIEWER
    )
    
    api_client.force_authenticate(user=viewer)
    api_client.credentials(HTTP_X_ORGANIZATION_ID=str(multi_org_setup['org_a'].id))
    
    response = api_client.post("/api/v1/invoices/", {
        "customer": str(multi_org_setup['customer_a'].id),
        "invoice_number": "INV-001",
        "invoice_date": "2024-01-01",
        "due_date": "2024-01-31",
        "subtotal_minor": 100000,
        "currency": "INR",
        "status": "issued",
    })
    
    assert response.status_code == 403
```

### Test: Accountant Cannot Approve Template Revision
```python
def test_accountant_cannot_approve_template(api_client, multi_org_setup):
    accountant = User.objects.create_user(username="accountant@test.com", password="pass")
    Membership.objects.create(
        organization=multi_org_setup['org_a'],
        user=accountant,
        role=Membership.Role.ACCOUNTANT
    )
    
    template = ReminderTemplate.objects.create(
        organization=multi_org_setup['org_a'],
        name="Test Template",
        pending_revision=True
    )
    
    api_client.force_authenticate(user=accountant)
    api_client.credentials(HTTP_X_ORGANIZATION_ID=str(multi_org_setup['org_a'].id))
    
    response = api_client.post(f"/api/v1/reminders/templates/{template.id}/approve-revision/")
    
    assert response.status_code == 403
    assert "Finance Manager or Business Owner" in response.data["detail"]
```

### Test: Collector Role Permission Ambiguity
```python
def test_collector_payment_creation(api_client, multi_org_setup):
    """❓ EXPECTED TO FAIL — Collector cannot create payments in current code."""
    collector = User.objects.create_user(username="collector@test.com", password="pass")
    Membership.objects.create(
        organization=multi_org_setup['org_a'],
        user=collector,
        role=Membership.Role.COLLECTOR
    )
    
    api_client.force_authenticate(user=collector)
    api_client.credentials(HTTP_X_ORGANIZATION_ID=str(multi_org_setup['org_a'].id))
    
    response = api_client.post("/api/v1/payments/", {
        "customer": str(multi_org_setup['customer_a'].id),
        "payment_date": "2024-01-15",
        "amount_minor": 100000,
        "currency": "INR",
        "method": "bank_transfer",
    })
    
    # Current behavior: 403 (collector not in WRITE_ROLES)
    # Expected behavior: 200 (collector should be able to record payments)
    assert response.status_code == 403  # Will fail when fixed
```

### Test: Platform Admin Cannot Access Tenant Data by Default
```python
def test_platform_admin_no_tenant_data_access(api_client, multi_org_setup):
    admin = User.objects.create_user(username="admin@test.com", is_staff=True)
    
    # Create tenant audit log
    AuditLog.objects.create(
        organization=multi_org_setup['org_a'],
        action="invoice.created",
        entity_id="INV-001",
        summary="Created invoice INV-001 for Customer A, amount ₹10,000"
    )
    
    # Admin calls platform audit endpoint
    api_client.force_authenticate(user=admin)
    response = api_client.get("/api/platform/audit-logs/")
    
    assert response.status_code == 200
    logs = response.data
    
    # Should NOT include tenant audit logs (only platform-level)
    # Currently FAILS: returns all logs including tenant data
    assert all(log.get('organization') is None for log in logs)
```

---

## Security Recommendations

### 1. Clarify Collector Role Permissions
**Current Issue:** `collector` role exists but has unclear permissions. Not in WRITE_ROLES or FINANCE_ROLES.

**Business Decision Needed:**
- Should collectors create payment records? (Likely YES)
- Should collectors approve reminder jobs? (Likely YES for manual approval, NO for auto-send activation)
- Should collectors edit existing invoices? (Likely NO)

**Recommended Implementation:**
```python
# In permissions.py
PAYMENT_WRITE_ROLES = WRITE_ROLES | {Membership.Role.COLLECTOR}

# In PaymentViewSet
class PaymentViewSet(OrgScopedMixin, viewsets.ModelViewSet):
    def get_permissions(self):
        if self.action in ['create', 'list', 'retrieve']:
            return [permissions.IsAuthenticated(), HasOrganizationAccess()]
        # Reversing allocations requires WRITE_ROLES (not collector)
        return [permissions.IsAuthenticated(), require_roles(*WRITE_ROLES)]
```

### 2. Add Explicit Permission Classes to Actions
**Current Issue:** Some actions rely on viewset-level permissions, which can be ambiguous.

**Recommendation:**
```python
# Every action should have explicit permission_classes
@action(detail=True, methods=["post"], permission_classes=[IsFinanceRole])
def approve_revision(self, request, pk=None):
    ...
```

### 3. Test Coverage for Permission Matrix
**Current Issue:** No comprehensive test suite verifying role permissions.

**Recommendation:** Create `test_security_rbac.py` with:
- 5 roles × 20 endpoints × 3-5 methods = ~400 test cases
- Parametrized tests to reduce duplication
- Test cross-org access denial (IDOR)

**Example:**
```python
@pytest.mark.parametrize("role,endpoint,method,expected_status", [
    ("viewer", "/api/v1/invoices/", "POST", 403),
    ("viewer", "/api/v1/invoices/", "GET", 200),
    ("accountant", "/api/v1/invoices/", "POST", 201),
    ("collector", "/api/v1/payments/", "POST", 201),  # After fix
    # ... 400+ more cases
])
def test_role_permission_matrix(api_client, multi_org_setup, role, endpoint, method, expected_status):
    user = create_user_with_role(multi_org_setup['org_a'], role)
    api_client.force_authenticate(user=user)
    api_client.credentials(HTTP_X_ORGANIZATION_ID=str(multi_org_setup['org_a'].id))
    
    if method == "GET":
        response = api_client.get(endpoint)
    elif method == "POST":
        response = api_client.post(endpoint, {...})
    # ... other methods
    
    assert response.status_code == expected_status
```

### 4. Document Business Justification for Each Permission
**Current Issue:** Code defines technical permissions, but business justification is unclear.

**Recommendation:** Add docstrings to permission classes:
```python
class IsFinanceRole(BasePermission):
    """
    Restricts access to Finance Manager and Business Owner only.
    
    Business Justification:
    - Reminder auto-send activation: Financial risk if misconfigured
    - Template approval: Policy changes affect customer communication
    - Reminder job approval: Manual override for sensitive customers
    
    Use Cases:
    - CFO approves reminder policy changes
    - Finance Manager reviews and approves auto-send configuration
    - Business Owner has ultimate approval authority
    """
    def has_permission(self, request, view):
        ...
```

### 5. Add Organization Status Check to All Permissions
**Current Issue:** Suspended/closed organizations can still access API (see CRITICAL-007).

**Fix:** Already documented in security audit. Apply to `HasOrganizationAccess`.

---

## Change History

| Date | Version | Changes | Author |
|------|---------|---------|--------|
| 2025-01-25 | 1.0 | Initial matrix derived from code analysis | Security Audit |
| TBD | 1.1 | Add test coverage for all roles × endpoints | Phase 1 Implementation |
| TBD | 2.0 | Clarify collector role permissions after business decision | Phase 1 Implementation |

---

**Status:** DRAFT — Requires test verification  
**Next Step:** Implement test suite to verify every entry in this matrix
