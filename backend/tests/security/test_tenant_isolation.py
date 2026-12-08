"""
Tenant Isolation (IDOR) Security Tests

Tests that cross-organization data access is properly blocked at every endpoint.
Each test attempts to access Org2's data while authenticated as Org1 user.

CRITICAL: These tests MUST FAIL on vulnerable code and PASS after fixes.
"""
import pytest
from rest_framework import status
from django.urls import reverse
import uuid


# ============================================================================
# CUSTOMER ENDPOINT IDOR TESTS
# ============================================================================

@pytest.mark.django_db
class TestCustomerTenantIsolation:
    """Test customer endpoint tenant isolation"""
    
    def test_cannot_list_other_org_customers(self, org1_owner_client, org2_customer1):
        """Org1 user cannot see Org2 customers in list"""
        response = org1_owner_client.get(
            "/api/v1/customers/",
            headers={"X-Organization-ID": org1_owner_client.org_id}
        )
        assert response.status_code == status.HTTP_200_OK
        # Verify org2_customer1 is not in the response
        customer_ids = [c["id"] for c in response.data.get("results", response.data)]
        assert str(org2_customer1.id) not in customer_ids
    
    def test_cannot_retrieve_other_org_customer(self, org1_owner_client, org2_customer1):
        """Org1 user cannot retrieve Org2 customer by ID"""
        response = org1_owner_client.get(
            f"/api/v1/customers/{org2_customer1.id}/",
            headers={"X-Organization-ID": org1_owner_client.org_id}
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND
    
    def test_cannot_update_other_org_customer(self, org1_owner_client, org2_customer1):
        """Org1 user cannot update Org2 customer"""
        response = org1_owner_client.patch(
            f"/api/v1/customers/{org2_customer1.id}/",
            data={"name": "Hacked Name"},
            format="json",
            headers={"X-Organization-ID": org1_owner_client.org_id}
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND
        # Verify customer was not modified
        org2_customer1.refresh_from_db()
        assert org2_customer1.name != "Hacked Name"
    
    def test_cannot_delete_other_org_customer(self, org1_owner_client, org2_customer1):
        """Org1 user cannot delete Org2 customer.

        The CustomerViewSet does not expose DELETE at all
        (http_method_names has no "delete"), so any DELETE request is
        rejected with 405 before any object is fetched. Either 405
        (method not allowed) or 404 (not found in org) is acceptable;
        both prove the cross-org deletion is impossible.
        """
        response = org1_owner_client.delete(
            f"/api/v1/customers/{org2_customer1.id}/",
            headers={"X-Organization-ID": org1_owner_client.org_id}
        )
        assert response.status_code in (
            status.HTTP_405_METHOD_NOT_ALLOWED,
            status.HTTP_404_NOT_FOUND,
        )
        # Verify customer still exists
        from core.models import Customer
        assert Customer.objects.filter(id=org2_customer1.id).exists()


# ============================================================================
# INVOICE ENDPOINT IDOR TESTS
# ============================================================================

@pytest.mark.django_db
class TestInvoiceTenantIsolation:
    """Test invoice endpoint tenant isolation"""
    
    def test_cannot_list_other_org_invoices(self, org1_owner_client, org2_invoice1):
        """Org1 user cannot see Org2 invoices in list"""
        response = org1_owner_client.get(
            "/api/v1/invoices/",
            headers={"X-Organization-ID": org1_owner_client.org_id}
        )
        assert response.status_code == status.HTTP_200_OK
        invoice_ids = [inv["id"] for inv in response.data.get("results", response.data)]
        assert str(org2_invoice1.id) not in invoice_ids
    
    def test_cannot_retrieve_other_org_invoice(self, org1_owner_client, org2_invoice1):
        """Org1 user cannot retrieve Org2 invoice by ID"""
        response = org1_owner_client.get(
            f"/api/v1/invoices/{org2_invoice1.id}/",
            headers={"X-Organization-ID": org1_owner_client.org_id}
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND
    
    def test_cannot_update_other_org_invoice(self, org1_owner_client, org2_invoice1):
        """Org1 user cannot update Org2 invoice"""
        response = org1_owner_client.patch(
            f"/api/v1/invoices/{org2_invoice1.id}/",
            data={"notes": "Hacked notes"},
            format="json",
            headers={"X-Organization-ID": org1_owner_client.org_id}
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND
        org2_invoice1.refresh_from_db()
        assert org2_invoice1.notes != "Hacked notes"
    
    def test_cannot_void_other_org_invoice(self, org1_owner_client, org2_invoice1):
        """Org1 user cannot void Org2 invoice"""
        response = org1_owner_client.post(
            f"/api/v1/invoices/{org2_invoice1.id}/void/",
            headers={"X-Organization-ID": org1_owner_client.org_id}
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND
        org2_invoice1.refresh_from_db()
        assert org2_invoice1.status != "void"
    
    def test_cannot_create_invoice_with_other_org_customer(
        self, org1_owner_client, org1, org2_customer1, org1_owner_user
    ):
        """Org1 user cannot create invoice with Org2 customer FK"""
        from datetime import date, timedelta
        response = org1_owner_client.post(
            "/api/v1/invoices/",
            data={
                "customer": str(org2_customer1.id),  # Cross-org FK tampering
                "invoice_number": "HACK-001",
                "invoice_date": str(date.today()),
                "due_date": str(date.today() + timedelta(days=30)),
                "status": "issued",
                "items": [{
                    "description": "Hacked item",
                    "quantity": "1",
                    "unit_price_minor": 10000,
                    "discount_minor": 0,
                }],
            },
            format="json",
            headers={"X-Organization-ID": org1_owner_client.org_id}
        )
        # Should reject due to customer not belonging to org1
        assert response.status_code in [status.HTTP_400_BAD_REQUEST, status.HTTP_404_NOT_FOUND]


# ============================================================================
# PAYMENT ENDPOINT IDOR TESTS
# ============================================================================

@pytest.mark.django_db
class TestPaymentTenantIsolation:
    """Test payment endpoint tenant isolation"""
    
    def test_cannot_list_other_org_payments(self, org1_owner_client, org2_payment1):
        """Org1 user cannot see Org2 payments in list"""
        response = org1_owner_client.get(
            "/api/v1/payments/",
            headers={"X-Organization-ID": org1_owner_client.org_id}
        )
        assert response.status_code == status.HTTP_200_OK
        payment_ids = [p["id"] for p in response.data.get("results", response.data)]
        assert str(org2_payment1.id) not in payment_ids
    
    def test_cannot_retrieve_other_org_payment(self, org1_owner_client, org2_payment1):
        """Org1 user cannot retrieve Org2 payment by ID"""
        response = org1_owner_client.get(
            f"/api/v1/payments/{org2_payment1.id}/",
            headers={"X-Organization-ID": org1_owner_client.org_id}
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND
    
    def test_cannot_create_payment_with_other_org_customer(
        self, org1_owner_client, org2_customer1
    ):
        """Org1 user cannot create payment with Org2 customer FK"""
        from datetime import date
        response = org1_owner_client.post(
            "/api/v1/payments/",
            data={
                "customer": str(org2_customer1.id),  # Cross-org FK tampering
                "amount_minor": 50000,
                "payment_date": str(date.today()),
                "method": "bank_transfer",
                "reference": "HACK-PAY-001",
                "idempotency_key": f"hack-{uuid.uuid4()}",
            },
            format="json",
            headers={"X-Organization-ID": org1_owner_client.org_id}
        )
        assert response.status_code in [status.HTTP_400_BAD_REQUEST, status.HTTP_404_NOT_FOUND]
    
    def test_cannot_allocate_payment_to_other_org_invoice(
        self, org1_owner_client, org1_payment1, org2_invoice1
    ):
        """Org1 user cannot allocate Org1 payment to Org2 invoice"""
        from datetime import date
        response = org1_owner_client.post(
            "/api/v1/payments/",
            data={
                "customer": str(org1_payment1.customer.id),
                "amount_minor": 10000,
                "payment_date": str(date.today()),
                "method": "bank_transfer",
                "reference": f"ALLOC-TEST-{uuid.uuid4()}",
                "idempotency_key": f"test-{uuid.uuid4()}",
                "allocations_input": [
                    {
                        "invoice": str(org2_invoice1.id),  # Cross-org invoice FK
                        "amount_minor": 10000
                    }
                ],
            },
            format="json",
            headers={"X-Organization-ID": org1_owner_client.org_id}
        )
        # Should reject allocation to org2 invoice
        assert response.status_code in [status.HTTP_400_BAD_REQUEST, status.HTTP_404_NOT_FOUND]


# ============================================================================
# NOTIFICATION ENDPOINT IDOR TESTS
# ============================================================================

@pytest.mark.django_db
class TestNotificationTenantIsolation:
    """Test notification endpoint tenant isolation"""
    
    def test_cannot_mark_other_org_notification_as_read(
        self, org1_owner_client, org2_owner_user, org2
    ):
        """Org1 user cannot mark Org2 notification as read"""
        from notifications.models import Notification
        
        # Create notification for org2 user (uses real model fields:
        # event_type/entity_type/entity_id/payload — the model has no
        # notification_type/title/message fields)
        notif = Notification.objects.create(
            organization=org2,
            recipient=org2_owner_user,
            event_type=Notification.EventType.SECURITY_EVENT,
            entity_type="test",
            entity_id="tenant-isolation-check",
            payload={"note": "cross-org read attempt target"},
        )
        
        response = org1_owner_client.post(
            f"/api/v1/notifications/{notif.id}/read/",
            headers={"X-Organization-ID": org1_owner_client.org_id}
        )
        # Should reject due to notification not belonging to org1
        assert response.status_code == status.HTTP_404_NOT_FOUND
        notif.refresh_from_db()
        assert notif.read_at is None


# ============================================================================
# EXPORT ENDPOINT IDOR TESTS
# ============================================================================

@pytest.mark.django_db
class TestExportTenantIsolation:
    """Test export endpoints respect tenant isolation"""
    
    def test_export_customers_excludes_other_org_data(
        self, org1_owner_client, org1_customer1, org2_customer1
    ):
        """Customer export only includes own org data"""
        response = org1_owner_client.get(
            "/api/v1/exports/customers/",
            headers={"X-Organization-ID": org1_owner_client.org_id}
        )
        assert response.status_code == status.HTTP_200_OK
        # Parse CSV content
        content = response.content.decode('utf-8')
        assert org1_customer1.name in content
        assert org2_customer1.name not in content
    
    def test_export_invoices_excludes_other_org_data(
        self, org1_owner_client, org1_invoice1, org2_invoice1
    ):
        """Invoice export only includes own org data"""
        response = org1_owner_client.get(
            "/api/v1/exports/invoices/",
            headers={"X-Organization-ID": org1_owner_client.org_id}
        )
        assert response.status_code == status.HTTP_200_OK
        content = response.content.decode('utf-8')
        assert org1_invoice1.invoice_number in content
        assert org2_invoice1.invoice_number not in content


# ============================================================================
# AI ASSISTANT TOOL IDOR TESTS
# ============================================================================

@pytest.mark.django_db
class TestAIAssistantTenantIsolation:
    """Test AI assistant tools cannot access cross-org data.

    The /api/v1/assistant/ endpoint requires a live LLM key (it returns
    503 llm_unavailable in the test environment), so tenant isolation is
    proven at the tool layer, where every query is executed. Every tool
    takes `org` as its first argument and filters by it.
    """

    def test_invoice_details_tool_org_scoped(self, org1, org1_invoice1, org2_invoice1):
        """get_invoice_details must not return another org's invoice"""
        from ai_assistant import tools

        # Org1 context asking for Org2's invoice number -> not found
        result = tools.get_invoice_details(org1, org2_invoice1.invoice_number)
        assert result.get("error") == "invoice_not_found"

        # Sanity check: own invoice IS found
        own = tools.get_invoice_details(org1, org1_invoice1.invoice_number)
        assert "error" not in own
        assert own.get("invoice_number") == org1_invoice1.invoice_number

    def test_customer_details_tool_org_scoped(self, org1, org1_customer1, org2_customer1):
        """get_customer_details must not return another org's customer"""
        from ai_assistant import tools

        result = tools.get_customer_details(org1, customer_id=str(org2_customer1.id))
        assert result.get("error") == "customer_not_found"

        own = tools.get_customer_details(org1, customer_id=str(org1_customer1.id))
        assert "error" not in own

    def test_query_data_tool_org_scoped(self, org1, org2_customer1):
        """query_data results must not contain another org's customers"""
        from ai_assistant import tools

        result = tools.query_data(org1, entity="customer", limit=100)
        flat = str(result)
        assert org2_customer1.name not in flat
        assert org2_customer1.email not in flat


# ============================================================================
# SUSPENDED ORGANIZATION ACCESS TESTS
# ============================================================================

@pytest.mark.django_db
class TestSuspendedOrganizationBlocked:
    """Test that suspended organization users cannot access any endpoints"""
    
    def test_suspended_org_user_cannot_list_customers(self, suspended_org_client):
        """Suspended org user cannot list customers"""
        response = suspended_org_client.get(
            "/api/v1/customers/",
            headers={"X-Organization-ID": suspended_org_client.org_id}
        )
        # Should be denied access (403 or 404 depending on implementation)
        assert response.status_code in [
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
            status.HTTP_401_UNAUTHORIZED
        ]
    
    def test_suspended_org_user_cannot_create_invoice(self, suspended_org_client):
        """Suspended org user cannot create invoices"""
        from datetime import date, timedelta
        response = suspended_org_client.post(
            "/api/v1/invoices/",
            data={
                "invoice_number": "TEST-001",
                "invoice_date": str(date.today()),
                "due_date": str(date.today() + timedelta(days=30)),
                "status": "draft",
                "items": [],
            },
            format="json",
            headers={"X-Organization-ID": suspended_org_client.org_id}
        )
        assert response.status_code in [
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
            status.HTTP_401_UNAUTHORIZED
        ]
    
    def test_suspended_org_user_cannot_access_dashboard(self, suspended_org_client):
        """Suspended org user cannot access dashboard"""
        response = suspended_org_client.get(
            "/api/v1/core/dashboard/",
            headers={"X-Organization-ID": suspended_org_client.org_id}
        )
        assert response.status_code in [
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
            status.HTTP_401_UNAUTHORIZED
        ]
