"""
Security Test Fixtures â€” Multi-Org, Multi-Role, Multi-User

Provides comprehensive test fixtures for security testing:
- Two organizations (org1, org2)
- Five roles per org (owner, finance_manager, accountant, collections_executive, viewer)
- Test data: customers, invoices, payments in each org
- API client fixtures for each role
"""
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from core.models import Organization, Membership, Customer, Invoice, InvoiceItem, Payment, PaymentAllocation
from decimal import Decimal
from datetime import date, timedelta
import uuid

User = get_user_model()


# ============================================================================
# ORGANIZATIONS
# ============================================================================

@pytest.fixture
def org1(db):
    """Organization 1 (Active)"""
    return Organization.objects.create(
        id=uuid.uuid4(),
        name="Acme Corp",
        status=Organization.Status.ACTIVE,
    )


@pytest.fixture
def org2(db):
    """Organization 2 (Active)"""
    return Organization.objects.create(
        id=uuid.uuid4(),
        name="Widgets Inc",
        status=Organization.Status.ACTIVE,
    )


@pytest.fixture
def org_suspended(db):
    """Suspended organization for testing access denial"""
    return Organization.objects.create(
        id=uuid.uuid4(),
        name="Suspended Co",
        status=Organization.Status.SUSPENDED,
    )


# ============================================================================
# USERS & MEMBERSHIPS â€” ORG 1
# ============================================================================

@pytest.fixture
def org1_owner_user(db, org1):
    """Owner user in Org1"""
    user = User.objects.create_user(
        username="owner1@acme.com",
        email="owner1@acme.com",
        password="SecurePass123!",
        first_name="Alice",
        last_name="Owner",
    )
    Membership.objects.create(
        user=user,
        organization=org1,
        role=Membership.Role.OWNER,
        active=True,
    )
    return user


@pytest.fixture
def org1_manager_user(db, org1):
    """Finance Manager user in Org1"""
    user = User.objects.create_user(username="manager1@acme.com",email="manager1@acme.com",
        password="SecurePass123!",
        first_name="Bob",
        last_name="Manager",
    )
    Membership.objects.create(
        user=user,
        organization=org1,
        role=Membership.Role.MANAGER,
        active=True,
    )
    return user


@pytest.fixture
def org1_accountant_user(db, org1):
    """Accountant user in Org1"""
    user = User.objects.create_user(username="accountant1@acme.com",email="accountant1@acme.com",
        password="SecurePass123!",
        first_name="Carol",
        last_name="Accountant",
    )
    Membership.objects.create(
        user=user,
        organization=org1,
        role=Membership.Role.ACCOUNTANT,
        active=True,
    )
    return user


@pytest.fixture
def org1_collections_user(db, org1):
    """Collections Executive user in Org1"""
    user = User.objects.create_user(username="collections1@acme.com",email="collections1@acme.com",
        password="SecurePass123!",
        first_name="Dave",
        last_name="Collections",
    )
    Membership.objects.create(
        user=user,
        organization=org1,
        role=Membership.Role.COLLECTIONS,
        active=True,
    )
    return user


@pytest.fixture
def org1_viewer_user(db, org1):
    """Viewer (read-only) user in Org1"""
    user = User.objects.create_user(username="viewer1@acme.com",email="viewer1@acme.com",
        password="SecurePass123!",
        first_name="Eve",
        last_name="Viewer",
    )
    Membership.objects.create(
        user=user,
        organization=org1,
        role=Membership.Role.VIEWER,
        active=True,
    )
    return user


# ============================================================================
# USERS & MEMBERSHIPS â€” ORG 2
# ============================================================================

@pytest.fixture
def org2_owner_user(db, org2):
    """Owner user in Org2"""
    user = User.objects.create_user(username="owner2@widgets.com",email="owner2@widgets.com",
        password="SecurePass123!",
        first_name="Frank",
        last_name="Owner",
    )
    Membership.objects.create(
        user=user,
        organization=org2,
        role=Membership.Role.OWNER,
        active=True,
    )
    return user


@pytest.fixture
def org2_manager_user(db, org2):
    """Finance Manager user in Org2"""
    user = User.objects.create_user(username="manager2@widgets.com",email="manager2@widgets.com",
        password="SecurePass123!",
        first_name="Grace",
        last_name="Manager",
    )
    Membership.objects.create(
        user=user,
        organization=org2,
        role=Membership.Role.MANAGER,
        active=True,
    )
    return user


@pytest.fixture
def org2_accountant_user(db, org2):
    """Accountant user in Org2"""
    user = User.objects.create_user(username="accountant2@widgets.com",email="accountant2@widgets.com",
        password="SecurePass123!",
        first_name="Henry",
        last_name="Accountant",
    )
    Membership.objects.create(
        user=user,
        organization=org2,
        role=Membership.Role.ACCOUNTANT,
        active=True,
    )
    return user


@pytest.fixture
def suspended_org_user(db, org_suspended):
    """User in suspended organization"""
    user = User.objects.create_user(username="user@suspended.com",email="user@suspended.com",
        password="SecurePass123!",
        first_name="Inactive",
        last_name="User",
    )
    Membership.objects.create(
        user=user,
        organization=org_suspended,
        role=Membership.Role.OWNER,
        active=True,
    )
    return user


# ============================================================================
# API CLIENTS
# ============================================================================

@pytest.fixture
def org1_owner_client(org1_owner_user, org1):
    """API client authenticated as Org1 owner"""
    client = APIClient()
    client.force_authenticate(user=org1_owner_user)
    client.org_id = str(org1.id)
    return client


@pytest.fixture
def org1_manager_client(org1_manager_user, org1):
    """API client authenticated as Org1 finance manager"""
    client = APIClient()
    client.force_authenticate(user=org1_manager_user)
    client.org_id = str(org1.id)
    return client


@pytest.fixture
def org1_accountant_client(org1_accountant_user, org1):
    """API client authenticated as Org1 accountant"""
    client = APIClient()
    client.force_authenticate(user=org1_accountant_user)
    client.org_id = str(org1.id)
    return client


@pytest.fixture
def org1_collections_client(org1_collections_user, org1):
    """API client authenticated as Org1 collections executive"""
    client = APIClient()
    client.force_authenticate(user=org1_collections_user)
    client.org_id = str(org1.id)
    return client


@pytest.fixture
def org1_viewer_client(org1_viewer_user, org1):
    """API client authenticated as Org1 viewer (read-only)"""
    client = APIClient()
    client.force_authenticate(user=org1_viewer_user)
    client.org_id = str(org1.id)
    return client


@pytest.fixture
def org2_owner_client(org2_owner_user, org2):
    """API client authenticated as Org2 owner"""
    client = APIClient()
    client.force_authenticate(user=org2_owner_user)
    client.org_id = str(org2.id)
    return client


@pytest.fixture
def org2_manager_client(org2_manager_user, org2):
    """API client authenticated as Org2 finance manager"""
    client = APIClient()
    client.force_authenticate(user=org2_manager_user)
    client.org_id = str(org2.id)
    return client


@pytest.fixture
def org2_accountant_client(org2_accountant_user, org2):
    """API client authenticated as Org2 accountant"""
    client = APIClient()
    client.force_authenticate(user=org2_accountant_user)
    client.org_id = str(org2.id)
    return client


@pytest.fixture
def suspended_org_client(suspended_org_user, org_suspended):
    """API client for suspended organization user"""
    client = APIClient()
    client.force_authenticate(user=suspended_org_user)
    client.org_id = str(org_suspended.id)
    return client


# ============================================================================
# TEST DATA â€” ORG 1
# ============================================================================

@pytest.fixture
def org1_customer1(db, org1):
    """Customer in Org1"""
    return Customer.objects.create(
        id=uuid.uuid4(),
        organization=org1,
        name="Acme Customer One",
        email="customer1@acme-client.com",
        phone="+919876543210",
        gstin="29ABCDE1234F1Z5",
        payment_terms_days=30,
    )


@pytest.fixture
def org1_customer2(db, org1):
    """Second customer in Org1"""
    return Customer.objects.create(
        id=uuid.uuid4(),
        organization=org1,
        name="Acme Customer Two",
        email="customer2@acme-client.com",
        phone="+919876543211",
        payment_terms_days=45,
    )


@pytest.fixture
def org1_invoice1(db, org1, org1_customer1, org1_owner_user):
    """Issued invoice in Org1 with no payments"""
    invoice = Invoice.objects.create(
        id=uuid.uuid4(),
        organization=org1,
        invoice_number="INV-2025-001",
        customer=org1_customer1,
        invoice_date=date.today() - timedelta(days=10),
        due_date=date.today() + timedelta(days=20),
        status=Invoice.Status.ISSUED,
        subtotal_minor=10000,  # â‚¹100.00
        discount_minor=0,
        tax_minor=1800,  # 18% GST
        total_minor=11800,
        notes="Test invoice 1",
        created_by=org1_owner_user,
    )
    InvoiceItem.objects.create(
        organization=org1,
        invoice=invoice,
        description="Consulting Services",
        quantity=Decimal("1.00"),
        unit_price_minor=10000,
        discount_minor=0,
        line_total_minor=10000,
    )
    return invoice


@pytest.fixture
def org1_invoice2(db, org1, org1_customer2, org1_owner_user):
    """Overdue invoice in Org1"""
    invoice = Invoice.objects.create(
        id=uuid.uuid4(),
        organization=org1,
        invoice_number="INV-2025-002",
        customer=org1_customer2,
        invoice_date=date.today() - timedelta(days=60),
        due_date=date.today() - timedelta(days=30),  # Overdue
        status=Invoice.Status.ISSUED,
        subtotal_minor=50000,  # â‚¹500.00
        discount_minor=5000,  # â‚¹50 discount
        tax_minor=8100,  # 18% on (50000-5000)
        total_minor=53100,
        notes="Test invoice 2 - overdue",
        created_by=org1_owner_user,
    )
    InvoiceItem.objects.create(organization=org1,invoice=invoice,
        description="Software License",
        quantity=Decimal("5.00"),
        unit_price_minor=10000,
        discount_minor=5000,
        line_total_minor=45000,
    )
    return invoice


@pytest.fixture
def org1_payment1(db, org1, org1_customer1, org1_owner_user):
    """Unallocated payment in Org1"""
    return Payment.objects.create(
        id=uuid.uuid4(),
        organization=org1,
        customer=org1_customer1,
        amount_minor=20000,  # â‚¹200.00
        payment_date=date.today(),
        method=Payment.Method.BANK_TRANSFER,
        reference="TXN-20250125-001",
        idempotency_key=f"test-payment-{uuid.uuid4()}",
        recorded_by=org1_owner_user,
    )


# ============================================================================
# TEST DATA â€” ORG 2
# ============================================================================

@pytest.fixture
def org2_customer1(db, org2):
    """Customer in Org2"""
    return Customer.objects.create(
        id=uuid.uuid4(),
        organization=org2,
        name="Widgets Customer One",
        email="customer1@widgets-client.com",
        phone="+919876543220",
        gstin="29XYZAB5678G1Z9",
        payment_terms_days=30,
    )


@pytest.fixture
def org2_invoice1(db, org2, org2_customer1, org2_owner_user):
    """Issued invoice in Org2"""
    invoice = Invoice.objects.create(
        id=uuid.uuid4(),
        organization=org2,
        invoice_number="WID-2025-001",
        customer=org2_customer1,
        invoice_date=date.today() - timedelta(days=5),
        due_date=date.today() + timedelta(days=25),
        status=Invoice.Status.ISSUED,
        subtotal_minor=25000,  # â‚¹250.00
        discount_minor=0,
        tax_minor=4500,  # 18% GST
        total_minor=29500,
        notes="Test invoice from Org2",
        created_by=org2_owner_user,
    )
    InvoiceItem.objects.create(organization=org1,invoice=invoice,
        description="Widget Assembly",
        quantity=Decimal("10.00"),
        unit_price_minor=2500,
        discount_minor=0,
        line_total_minor=25000,
    )
    return invoice


@pytest.fixture
def org2_payment1(db, org2, org2_customer1, org2_owner_user):
    """Unallocated payment in Org2"""
    return Payment.objects.create(
        id=uuid.uuid4(),
        organization=org2,
        customer=org2_customer1,
        amount_minor=15000,  # â‚¹150.00
        payment_date=date.today(),
        method=Payment.Method.UPI,
        reference="UPI-20250125-002",
        idempotency_key=f"test-payment-{uuid.uuid4()}",
        recorded_by=org2_owner_user,
    )


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def api_request_with_org(client, method, url, org_id, **kwargs):
    """
    Make API request with X-Organization-ID header.
    
    Args:
        client: APIClient instance
        method: 'get', 'post', 'patch', 'put', 'delete'
        url: Endpoint URL
        org_id: Organization UUID (str or UUID)
        **kwargs: Additional arguments for the request (data, format, etc.)
    
    Returns:
        Response object
    """
    headers = kwargs.pop('headers', {})
    headers['X-Organization-ID'] = str(org_id)
    
    request_method = getattr(client, method)
    return request_method(url, headers=headers, **kwargs)


@pytest.fixture
def api_request():
    """Fixture providing the helper function"""
    return api_request_with_org


