# FinPilot AI - Security Audit Report, Phase 1

Date: December 2024
Branch: security-phase1

## Final Test Results

| Suite | Tests | Passed | Failed | Errors | Skipped |
|-------|-------|--------|--------|--------|---------|
| Baseline | 180 | 177 | 4 | 1 | 0 |
| Security (new) | 76 | 76 | 0 | 0 | 0 |
| Combined | 256 | 253 | 4 | 1 | 0 |

Baseline failures are pre-existing and identical to the pre-hardening run.

---

## 23 Findings

| ID | Sev | File | Vulnerability | Fix | Status | Test |
|----|-----|------|---------------|-----|--------|------|
| SEC-01 | CRITICAL | core/views.py | No brute-force protection on sign_in | Per-account (5) and per-IP (20) failure counters; 15-min lockout via Django cache | FIXED | test_excessive_failed_logins_blocked |
| SEC-02 | CRITICAL | core/views.py | No password reset | Hashed single-use tokens (SHA-256), 1-hr TTL, rate-limited 3/hr/account, kills all sessions on confirm | FIXED | test_password_reset_token_expires, test_password_reset_token_single_use, test_password_reset_rate_limited |
| SEC-03 | CRITICAL | core/permissions.py | Suspended org not blocked | HasOrganizationAccess returns False when org.status == SUSPENDED | FIXED | test_suspended_org_user_cannot_list_customers |
| SEC-04 | CRITICAL | reconciliation/views.py | Invoice FK not validated in match confirm | Added org-id equality check before confirming match | FIXED | test_cannot_allocate_payment_to_other_org_invoice |
| SEC-05 | CRITICAL | reminders/views.py | Reminder job FK not validated | Added org-id guard in approve and reject actions | FIXED | test_accountant_cannot_approve_reminder |
| SEC-06 | CRITICAL | core/serializers.py | Allocation lacks row locking | select_for_update() on Invoice; re-validates balance and status under lock | FIXED | test_concurrent_allocations_prevented_by_locking |
| SEC-07 | CRITICAL | core/models.py | No DB idempotency constraint | UniqueConstraint(organization, idempotency_key) + IntegrityError backstop (migration 0008) | FIXED | test_duplicate_idempotency_key_rejected |
| SEC-08 | CRITICAL | core/serializers.py | idempotency_key not in serializer fields | Added to PaymentSerializer.Meta.fields as write_only | FIXED | test_duplicate_idempotency_key_rejected |
| SEC-09 | HIGH | core/serializers.py | Void invoices updatable via PATCH | InvoiceSerializer.update() raises 400 when status == VOID | FIXED | test_cannot_update_void_invoice |
| SEC-10 | HIGH | core/serializers.py | No max amount cap | MAX_SINGLE_AMOUNT_MINOR = 10^13 paise enforced in invoice and payment serializers | FIXED | test_huge_amount_payment_handled |
| SEC-11 | HIGH | core/serializers.py | Duplicate payment silently swallowed (201) | Exact-duplicate now returns 400; same-key same-details safe retry still returns original | FIXED | test_duplicate_payment_details_rejected |
| SEC-12 | HIGH | core/serializers.py | MembershipSerializer role/user/active writable | Added to read_only_fields | FIXED | test_role_field_read_only_in_serializer |
| SEC-13 | HIGH | platform_admin/views.py | Platform admin default access to tenant data | HasOrganizationAccess requires Membership; superuser without one gets 403 | VERIFIED SAFE | test_platform_admin_cannot_see_tenant_invoices_by_default |
| SEC-14 | HIGH | core/views.py | Account enumeration on login | Both paths return identical message and 400 | VERIFIED SAFE | test_generic_error_for_nonexistent_user, test_generic_error_for_wrong_password |
| SEC-15 | HIGH | core/views.py | Session not invalidated after logout | Django logout() verified with real session client | VERIFIED SAFE | test_session_invalid_after_logout |
| SEC-16 | HIGH | ai_assistant/tools.py | AI tools may expose cross-org data | Every tool filters by org argument; wrong-org returns error | VERIFIED SAFE | test_invoice_details_tool_org_scoped, test_customer_details_tool_org_scoped, test_query_data_tool_org_scoped |
| SEC-17 | HIGH | core/serializers.py | Cross-org FK tampering on invoice customer | Serializer checks customer.organization_id != org.id | VERIFIED SAFE | test_cannot_create_invoice_with_other_org_customer |
| SEC-18 | HIGH | core/serializers.py | Cross-org FK tampering on payment customer | Serializer checks customer.organization_id != org.id | VERIFIED SAFE | test_cannot_create_payment_for_other_org_customer |
| SEC-19 | MEDIUM | notifications/views.py | Mark-read IDOR | mark_read queries with recipient AND organization | VERIFIED SAFE | test_cannot_mark_other_org_notification_as_read |
| SEC-20 | MEDIUM | config/settings.py | Session cookie missing Secure in production | SESSION_COOKIE_SECURE = not DEBUG already set | VERIFIED SAFE | test_session_cookie_secure_attributes |
| SEC-21 | MEDIUM | core/serializers.py | No over-payment guard | Pre-flight + post-lock re-validation both reject over-allocation | VERIFIED SAFE | test_cannot_allocate_more_than_invoice_balance |
| SEC-22 | LOW | exports/views.py | Export may leak cross-org data | All export views filter by organization | VERIFIED SAFE | test_export_customers_excludes_other_org_data |
| SEC-23 | LOW | core/models.py | No upper-bound on allocation amounts | MAX_SINGLE_AMOUNT_MINOR check covers individual allocation items | FIXED | test_cannot_allocate_more_than_payment_amount |

---

## Phase 2 Open Items

| Item | Reason deferred |
|------|-----------------|
| CSRF double-submit for password reset frontend form | No frontend form yet |
| Account lockout notification email | Email template work needed |
| Per-action RBAC (Collector cannot create invoices) | Requires new permission layer |
| Audit log field-level diffs | Schema and volume decision needed |
| 2FA / TOTP | Infrastructure dependency |

---

Do not merge without owner review.
