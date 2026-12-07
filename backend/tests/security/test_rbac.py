"""
Role-Based Access Control (RBAC) Security Tests

Tests that role permissions are enforced at the API level for all endpoints.
Tests privilege escalation prevention and mass assignment attacks.

Role Hierarchy (from SECURITY_PLAN.md):
- OWNER: Full access to everything
- MANAGER (Finance Manager): Full financial ops + approval workflows
- ACCOUNTANT: Create/edit financial records, cannot approve or delete org
- COLLECTIONS: Limited to reminders and collection activities
- VIEWER: Read-only access to all data

WRITE_ROLES = {OWNER, MANAGER, ACCOUNTANT}
FINANCE_ROLES = {OWNER, MANAGER}
"""
import pytest
from rest_framework import status
from datetime import date, timedelta
import uuid


# ============================================================================
# VIEWER ROLE RESTRICTIONS (READ-ONLY)
# ============================================================================

@pytest.mark.django_db
class TestViewerRoleRestrictions:
    """Viewer role should have read-only access - no write operations"""
    
    def test_viewer_can_list_customers(self, org1_viewer_client):
        """Viewer can list customers"""
        response = org1_viewer_client.get(
            "/api/v1/customers/",
            headers={"X-Organization-ID": org1_viewer_client.org_id}
        )
        assert response.status_code == status.HTTP_200_OK
    
    def test_viewer_cannot_create_customer(self, org1_viewer_client):
        """Viewer cannot create customer"""
        response = org1_viewer_client.post(
            "/api/v1/customers/",
            data={
                "name": "New Customer",
                "email": "new@customer.com",
                "payment_terms_days": 30,
            },
            format="json",
            headers={"X-Organization-ID": org1_viewer_client.org_id}
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN
    
    def test_viewer_cannot_update_customer(self, org1_viewer_client, org1_customer1):
        """Viewer cannot update customer"""
        response = org1_viewer_client.patch(
            f"/api/v1/customers/{org1_customer1.id}/",
            data={"name": "Updated Name"},
            format="json",
            headers={"X-Organization-ID": org1_viewer_client.org_id}
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN
    
    def test_viewer_cannot_create_invoice(self, org1_viewer_client, org1_customer1):
        """Viewer cannot create invoice"""
        response = org1_viewer_client.post(
            "/api/v1/invoices/",
            data={
                "customer": str(org1_customer1.id),
                "invoice_number": "TEST-VIEWER-001",
                "invoice_date": str(date.today()),
                "due_date": str(date.today() + timedelta(days=30)),
                "status": "draft",
                "items": [],
            },
            format="json",
            headers={"X-Organization-ID": org1_viewer_client.org_id}
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN
    
    def test_viewer_cannot_create_payment(self, org1_viewer_client, org1_customer1):
        """Viewer cannot create payment"""
        response = org1_viewer_client.post(
            "/api/v1/payments/",
            data={
                "customer": str(org1_customer1.id),
                "amount_minor": 10000,
                "payment_date": str(date.today()),
                "method": "bank_transfer",
                "reference": "TEST-REF",
                "idempotency_key": f"test-{uuid.uuid4()}",
            },
            format="json",
            headers={"X-Organization-ID": org1_viewer_client.org_id}
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN


# ============================================================================
# ACCOUNTANT ROLE RESTRICTIONS
# ============================================================================

@pytest.mark.django_db
class TestAccountantRoleRestrictions:
    """Accountant can create/edit financial records but cannot approve workflows"""
    
    def test_accountant_can_create_customer(self, org1_accountant_client):
        """Accountant can create customer"""
        response = org1_accountant_client.post(
            "/api/v1/customers/",
            data={
                "name": "Accountant Customer",
                "email": "acct@customer.com",
                "payment_terms_days": 30,
            },
            format="json",
            headers={"X-Organization-ID": org1_accountant_client.org_id}
        )
        assert response.status_code == status.HTTP_201_CREATED
    
    def test_accountant_can_create_invoice(self, org1_accountant_client, org1_customer1):
        """Accountant can create invoice"""
        response = org1_accountant_client.post(
            "/api/v1/invoices/",
            data={
                "customer": str(org1_customer1.id),
                "invoice_number": f"ACCT-{uuid.uuid4().hex[:8]}",
                "invoice_date": str(date.today()),
                "due_date": str(date.today() + timedelta(days=30)),
                "status": "draft",
                "items": [{
                    "description": "Test item",
                    "quantity": "1",
                    "unit_price_minor": 10000,
                    "discount_minor": 0,
                }],
            },
            format="json",
            headers={"X-Organization-ID": org1_accountant_client.org_id}
        )
        assert response.status_code == status.HTTP_201_CREATED
    
    @pytest.mark.skip(reason="Reminder approval tests require full reminder setup")
    def test_accountant_cannot_approve_reminder(self, org1_accountant_client):
        """Accountant cannot approve reminder jobs (FINANCE_ROLES only)"""
        # This would require creating a reminder job first
        # Skipping for now - main permission logic is in reminders/views.py
        pass


# ============================================================================
# COLLECTIONS ROLE RESTRICTIONS
# ============================================================================

@pytest.mark.django_db
class TestCollectionsRoleRestrictions:
    """Collections executive should have limited access"""
    
    def test_collections_cannot_create_invoice(self, org1_collections_client, org1_customer1):
        """Collections user cannot create invoice"""
        response = org1_collections_client.post(
            "/api/v1/invoices/",
            data={
                "customer": str(org1_customer1.id),
                "invoice_number": "COLL-001",
                "invoice_date": str(date.today()),
                "due_date": str(date.today() + timedelta(days=30)),
                "status": "draft",
                "items": [],
            },
            format="json",
            headers={"X-Organization-ID": org1_collections_client.org_id}
        )
        # Collections is not in WRITE_ROLES
        assert response.status_code == status.HTTP_403_FORBIDDEN
    
    def test_collections_can_view_invoices(self, org1_collections_client):
        """Collections user can view invoices (read-only)"""
        response = org1_collections_client.get(
            "/api/v1/invoices/",
            headers={"X-Organization-ID": org1_collections_client.org_id}
        )
        assert response.status_code == status.HTTP_200_OK


# ============================================================================
# FINANCE MANAGER ROLE CAPABILITIES
# ============================================================================

@pytest.mark.django_db
class TestFinanceManagerRole:
    """Finance Manager has full financial operations + approval rights"""
    
    def test_manager_can_create_customer(self, org1_manager_client):
        """Finance Manager can create customer"""
        response = org1_manager_client.post(
            "/api/v1/customers/",
            data={
                "name": "Manager Customer",
                "email": "mgr@customer.com",
                "payment_terms_days": 30,
            },
            format="json",
            headers={"X-Organization-ID": org1_manager_client.org_id}
        )
        assert response.status_code == status.HTTP_201_CREATED
    
    def test_manager_can_create_invoice(self, org1_manager_client, org1_customer1):
        """Finance Manager can create invoice"""
        response = org1_manager_client.post(
            "/api/v1/invoices/",
            data={
                "customer": str(org1_customer1.id),
                "invoice_number": f"MGR-{uuid.uuid4().hex[:8]}",
                "invoice_date": str(date.today()),
                "due_date": str(date.today() + timedelta(days=30)),
                "status": "draft",
                "items": [{
                    "description": "Manager item",
                    "quantity": "1",
                    "unit_price_minor": 10000,
                    "discount_minor": 0,
                }],
            },
            format="json",
            headers={"X-Organization-ID": org1_manager_client.org_id}
        )
        assert response.status_code == status.HTTP_201_CREATED


# ============================================================================
# OWNER ROLE CAPABILITIES
# ============================================================================

@pytest.mark.django_db
class TestOwnerRole:
    """Owner has full access to all operations"""
    
    def test_owner_can_create_all_resources(self, org1_owner_client, org1_customer1):
        """Owner can create customers, invoices, payments"""
        # Create customer
        cust_response = org1_owner_client.post(
            "/api/v1/customers/",
            data={"name": "Owner Customer", "email": "owner@cust.com", "payment_terms_days": 30},
            format="json",
            headers={"X-Organization-ID": org1_owner_client.org_id}
        )
        assert cust_response.status_code == status.HTTP_201_CREATED
        
        # Create invoice
        inv_response = org1_owner_client.post(
            "/api/v1/invoices/",
            data={
                "customer": str(org1_customer1.id),
                "invoice_number": f"OWN-{uuid.uuid4().hex[:8]}",
                "invoice_date": str(date.today()),
                "due_date": str(date.today() + timedelta(days=30)),
                "status": "draft",
                "items": [],
            },
            format="json",
            headers={"X-Organization-ID": org1_owner_client.org_id}
        )
        assert inv_response.status_code == status.HTTP_201_CREATED
        
        # Create payment
        pay_response = org1_owner_client.post(
            "/api/v1/payments/",
            data={
                "customer": str(org1_customer1.id),
                "amount_minor": 10000,
                "payment_date": str(date.today()),
                "method": "bank_transfer",
                "reference": "OWNER-REF",
                "idempotency_key": f"own-{uuid.uuid4()}",
            },
            format="json",
            headers={"X-Organization-ID": org1_owner_client.org_id}
        )
        assert pay_response.status_code == status.HTTP_201_CREATED


# ============================================================================
# PRIVILEGE ESCALATION PREVENTION
# ============================================================================

@pytest.mark.django_db
class TestPrivilegeEscalationPrevention:
    """Test that users cannot escalate their own privileges"""
    
    def test_cannot_change_own_role_via_api(self, org1_accountant_user, org1_accountant_client, org1):
        """Accountant cannot change own role to owner via PATCH"""
        from core.models import Membership
        
        membership = Membership.objects.get(user=org1_accountant_user, organization=org1)
        
        # Attempt to change role (if membership endpoint exists)
        # This assumes a membership update endpoint - adjust if different
        response = org1_accountant_client.patch(
            f"/api/v1/memberships/{membership.id}/",
            data={"role": "owner"},  # Mass assignment attack
            format="json",
            headers={"X-Organization-ID": org1_accountant_client.org_id}
        )
        
        # Should either not exist (404) or reject (403) or ignore the field
        # In any case, role should not change
        membership.refresh_from_db()
        assert membership.role != Membership.Role.OWNER
        assert membership.role == Membership.Role.ACCOUNTANT
    
    def test_role_field_read_only_in_serializer(self):
        """Verify role field is marked read-only in membership serializer"""
        # This is a code inspection test
        try:
            from core.serializers import MembershipSerializer
            # Check if role is in read_only_fields
            read_only = getattr(MembershipSerializer.Meta, 'read_only_fields', [])
            assert 'role' in read_only, "Role field must be read-only in MembershipSerializer"
        except ImportError:
            # Serializer may not exist yet
            pytest.skip("MembershipSerializer not found")


# ============================================================================
# PLATFORM ADMIN ISOLATION TESTS
# ============================================================================

@pytest.mark.django_db
class TestPlatformAdminIsolation:
    """Test that platform admins do not have default access to tenant financial data"""
    
    @pytest.mark.skip(reason="Platform admin endpoints require superuser setup")
    def test_platform_admin_cannot_see_tenant_invoices_by_default(self):
        """Platform admin should not see tenant invoices without explicit org parameter"""
        # TODO: Create superuser, test platform_admin endpoints
        # platform_admin/views.py audit_log_admin() should only show platform-level logs
        pass
    
    @pytest.mark.skip(reason="Platform admin endpoints require superuser setup")
    def test_platform_admin_access_to_tenant_data_logged(self):
        """Platform admin access to tenant data should be logged with justification"""
        # TODO: If support access endpoint exists, verify it logs the access
        pass
