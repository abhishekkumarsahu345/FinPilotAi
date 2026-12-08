import re
from django.db import transaction, IntegrityError
from django.db.models import Sum

# Maximum single monetary amount accepted from any client, in paise
# (Rs 10,000 crore). Guards against overflow/absurd-value attacks.
MAX_SINGLE_AMOUNT_MINOR = 10 ** 13
from django.utils import timezone
from rest_framework import serializers
from .models import (
    Organization, Membership, Customer, Invoice, InvoiceItem,
    Payment, PaymentAllocation, AuditLog,
)

GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")


def _normalize_phone(raw: str) -> str:
    """
    Normalize an Indian phone number to a canonical form for duplicate comparison.

    Rules:
    - Strip spaces, dashes, dots, parentheses.
    - 10 digits  → store as bare 10-digit string (e.g. "8338895747")
    - 12 digits starting with '91' → store as "+91XXXXXXXXXX"
    - '+' + 11 digits starting with '91' → store as "+91XXXXXXXXXX"
    - Anything else → return stripped digits (best-effort; still de-dupes identical entries)
    """
    if not raw:
        return ""
    # Strip everything that isn't a digit or a leading '+'
    stripped = raw.strip()
    has_plus = stripped.startswith("+")
    digits = re.sub(r"\D", "", stripped)

    if len(digits) == 10:
        return digits                       # bare 10-digit mobile
    if len(digits) == 12 and digits.startswith("91"):
        return "+" + digits                 # +91XXXXXXXXXX
    if has_plus and len(digits) == 11 and digits.startswith("91"):
        return "+" + digits                 # +91XXXXXXXXXX ('+' was present)
    return digits if digits else stripped   # fallback: stripped digits


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_next_invoice_number(organization):
    """
    Returns the next available invoice number for an organization.
    
    Finds the highest numeric invoice number and adds 1. If no invoices exist,
    returns "1". Falls back to returning None if invoice numbers aren't numeric.
    """
    last_invoice = (
        Invoice.objects
        .filter(organization=organization)
        .order_by("-invoice_number")
        .values_list("invoice_number", flat=True)
        .first()
    )
    
    if not last_invoice:
        return "1"
    
    # Try to extract a number from the invoice number
    # Handle patterns like "INV-123", "123", "2024-123", etc.
    import re
    numbers = re.findall(r'\d+', last_invoice)
    if numbers:
        # Take the last number found and increment it
        last_num = int(numbers[-1])
        return str(last_num + 1)
    
    return None  # Can't determine next number


# ---------------------------------------------------------------------------
# Organization
# ---------------------------------------------------------------------------

class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = [
            "id", "name", "legal_name", "trading_name", "business_email",
            "contact_phone", "country", "state", "default_currency", "timezone",
            "billing_address", "status", "created_at",
        ]
        read_only_fields = ["id", "status", "created_at"]

    def create(self, validated_data):
        from products.gst import create_default_gst_rates
        with transaction.atomic():
            org = Organization.objects.create(**validated_data)
            Membership.objects.create(
                organization=org,
                user=self.context["request"].user,
                role=Membership.Role.OWNER,
            )
            # Seed default GST rates for the new organization.
            create_default_gst_rates(org)
            AuditLog.objects.create(
                organization=org,
                actor=self.context["request"].user,
                action="organization.created",
                entity_type="organization",
                entity_id=str(org.id),
                summary=f"Created organization {org.name}",
            )
            return org


class MembershipSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_name = serializers.CharField(source="user.get_full_name", read_only=True)

    class Meta:
        model = Membership
        fields = ["id", "user", "user_email", "user_name", "role", "active", "created_at"]
        # Mass-assignment hardening: `role`, `user` and `active` are never
        # client-writable through this serializer. Role changes are an
        # owner-only operation handled by dedicated invite/role endpoints.
        read_only_fields = ["id", "created_at", "user", "role", "active"]


# ---------------------------------------------------------------------------
# Customer
# ---------------------------------------------------------------------------

class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = [
            "id", "name", "contact_name", "email", "phone", "billing_address",
            "gstin", "state", "payment_terms_days", "notes", "active",
            "opt_out", "opt_out_recorded_at", "created_at",
        ]
        read_only_fields = ["id", "opt_out_recorded_at", "created_at"]

    def validate_email(self, value):
        if value:
            # Strip whitespace and normalise to lowercase
            return value.strip().lower()
        return value

    def validate_gstin(self, value):
        if value and not GSTIN_RE.match(value.upper()):
            raise serializers.ValidationError(
                "GSTIN must be in the format 22AAAAA0000A1Z5. "
                "This is a format check only, not official government verification."
            )
        return value.upper() if value else value

    def validate(self, data):
        org = self.context["request"].membership.organization
        instance_pk = self.instance.pk if self.instance else None

        email = data.get("email", getattr(self.instance, "email", "") if self.instance else "")
        phone = data.get("phone", getattr(self.instance, "phone", "") if self.instance else "")

        qs = Customer.objects.filter(organization=org).exclude(pk=instance_pk)
        errors = {}

        if email:
            if qs.filter(email__iexact=email.strip()).exists():
                errors["email"] = "A customer with this email already exists in your organization."

        if phone:
            normalized = _normalize_phone(phone)
            if normalized and qs.filter(phone=normalized).exists():
                errors["phone"] = "A customer with this phone number already exists in your organization."
            # Store normalized phone back so the model receives the canonical form
            data["phone"] = normalized if normalized else phone.strip()

        if errors:
            raise serializers.ValidationError(errors)

        return data

    def create(self, validated_data):
        return Customer.objects.create(
            organization=self.context["request"].membership.organization,
            **validated_data,
        )

    def update(self, instance, validated_data):
        for key, value in validated_data.items():
            setattr(instance, key, value)
        instance.save()
        return instance

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # warnings are only present during create/update responses
        return data


# ---------------------------------------------------------------------------
# InvoiceItem
# ---------------------------------------------------------------------------

class InvoiceItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceItem
        fields = [
            "id", "product", "description", "quantity", "unit_price_minor",
            "discount_minor", "line_total_minor", "sort_order",
            "gst_rate_bps", "gst_rate_name", "hsn_sac",
            "gst_tax_minor", "gst_cgst_minor", "gst_sgst_minor", "gst_igst_minor",
        ]
        read_only_fields = [
            "id", "line_total_minor",
            "gst_tax_minor", "gst_cgst_minor", "gst_sgst_minor", "gst_igst_minor",
        ]

    def validate(self, data):
        qty = data.get("quantity", 1)
        unit = data.get("unit_price_minor", 0)
        disc = data.get("discount_minor", 0)
        if qty <= 0:
            raise serializers.ValidationError({"quantity": "Quantity must be positive."})
        if unit <= 0:
            raise serializers.ValidationError({"unit_price_minor": "Unit price must be positive."})
        if disc < 0:
            raise serializers.ValidationError({"discount_minor": "Discount cannot be negative."})
        import math
        line_total = math.floor(float(qty) * unit) - disc
        if line_total <= 0:
            raise serializers.ValidationError("Line total must be positive after discount.")

        # ── GST (server-computed via the single GST service) ──────────────
        rate_bps = data.get("gst_rate_bps", 0) or 0
        if rate_bps < 0:
            raise serializers.ValidationError({"gst_rate_bps": "GST rate cannot be negative."})
        # Taxable value is the line total after line discount.
        from products.gst import compute_line_tax_minor
        data["line_total_minor"] = line_total
        data["gst_tax_minor"] = compute_line_tax_minor(line_total, rate_bps)
        # The CGST/SGST/IGST split depends on place of supply (invoice-level),
        # so it is set by the parent InvoiceSerializer after validating the
        # customer/organization states.
        data["gst_cgst_minor"] = 0
        data["gst_sgst_minor"] = 0
        data["gst_igst_minor"] = 0
        return data


# ---------------------------------------------------------------------------
# Invoice
# ---------------------------------------------------------------------------

class InvoiceSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    paid_minor = serializers.SerializerMethodField()
    balance_minor = serializers.SerializerMethodField()
    display_status = serializers.SerializerMethodField()
    items = InvoiceItemSerializer(many=True, required=False)
    gst_summary = serializers.SerializerMethodField()
    gst_warning = serializers.SerializerMethodField()
    # Reminder schedule selection
    # On write: accepts a UUID string (or null).
    # On read: returns the UUID string of the FK (or null) via to_representation override.
    reminder_schedule = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, default=None
    )
    reminder_schedule_name = serializers.SerializerMethodField()
    no_reminders = serializers.BooleanField(required=False, default=False)

    class Meta:
        model = Invoice
        fields = [
            "id", "customer", "customer_name", "invoice_number",
            "invoice_date", "due_date", "currency",
            "subtotal_minor", "discount_minor", "tax_minor", "total_minor",
            "status", "source", "notes",
            "paid_minor", "balance_minor", "display_status",
            "items", "gst_summary", "gst_warning", "created_at",
            "reminder_schedule", "reminder_schedule_name", "no_reminders",
        ]
        read_only_fields = ["id", "total_minor", "source", "created_at"]
        # subtotal_minor is required for header-only invoices (no items), but is
        # server-computed from line items when `items` are provided. Make it
        # optional at the field level and enforce the presence/positivity rule in
        # validate().
        extra_kwargs = {"subtotal_minor": {"required": False}}

    def get_reminder_schedule_name(self, obj):
        if obj.no_reminders:
            return "No reminders"
        if obj.reminder_schedule_id:
            return obj.reminder_schedule.name
        return "Default schedule"

    def get_paid_minor(self, obj):
        return sum(
            a.amount_minor for a in obj.allocations.all() if a.reversed_at is None
        )

    def get_balance_minor(self, obj):
        return max(0, obj.total_minor - self.get_paid_minor(obj))

    def get_display_status(self, obj):
        bal = self.get_balance_minor(obj)
        if obj.status == Invoice.Status.VOID:
            return "void"
        if obj.status == Invoice.Status.DRAFT:
            return "draft"
        if bal == 0:
            return "paid"
        if bal < obj.total_minor:
            return "partially_paid"
        today = timezone.localdate()
        if obj.due_date < today:
            return "overdue"
        return "issued"

    def get_gst_warning(self, obj):
        """Place-of-supply warning stored on the invoice at write time."""
        return getattr(obj, "_gst_warning", "") or ""

    def to_representation(self, obj):
        data = super().to_representation(obj)
        # Overwrite reminder_schedule with the FK's UUID string (not __str__)
        data["reminder_schedule"] = str(obj.reminder_schedule_id) if obj.reminder_schedule_id else None
        return data

    def get_gst_summary(self, obj):
        """Rate-wise GST breakdown, aggregated from stored line snapshots.

        Read-only: this only reads stored values; it never calculates GST.
        If no line carries GST, has_gst is False (the UI hides the GST section).
        """
        from products.gst import rate_label

        items = list(obj.items.all())
        rates = {}
        totals = {
            "taxable_minor": 0,
            "cgst_minor": 0, "sgst_minor": 0, "igst_minor": 0,
            "tax_minor": 0,
        }
        has_gst = False
        for it in items:
            key = it.gst_rate_bps or 0
            g = rates.setdefault(key, {
                "rate_bps": key, "rate_label": rate_label(key) if key else "No GST",
                "taxable_minor": 0, "cgst_minor": 0, "sgst_minor": 0,
                "igst_minor": 0, "tax_minor": 0, "line_count": 0,
            })
            g["taxable_minor"] += it.line_total_minor
            g["cgst_minor"] += it.gst_cgst_minor
            g["sgst_minor"] += it.gst_sgst_minor
            g["igst_minor"] += it.gst_igst_minor
            g["tax_minor"] += it.gst_tax_minor
            g["line_count"] += 1
            totals["taxable_minor"] += it.line_total_minor
            totals["cgst_minor"] += it.gst_cgst_minor
            totals["sgst_minor"] += it.gst_sgst_minor
            totals["igst_minor"] += it.gst_igst_minor
            totals["tax_minor"] += it.gst_tax_minor
            if it.gst_tax_minor > 0:
                has_gst = True

        # Place-of-supply classification
        org_state = obj.organization.state if hasattr(obj.organization, "state") else ""
        cust_state = obj.customer.state if hasattr(obj.customer, "state") else ""
        if not org_state or not cust_state:
            pos = "unknown"
        elif org_state == cust_state:
            pos = "intra_state"
        else:
            pos = "inter_state"

        return {
            "has_gst": has_gst,
            "place_of_supply": pos,
            "warning": self.get_gst_warning(obj),
            "rates": [rates[k] for k in sorted(rates)],
            "totals": {
                **totals,
                "grand_total_minor": obj.total_minor,
            },
        }

    def validate(self, data):
        req = self.context["request"]
        org = req.membership.organization

        customer = data.get("customer", getattr(self.instance, "customer", None))
        if not customer or customer.organization_id != org.id:
            raise serializers.ValidationError(
                {"customer": "Customer must belong to the active organization."}
            )
        currency = data.get("currency", getattr(self.instance, "currency", org.default_currency))
        if currency != org.default_currency:
            raise serializers.ValidationError(
                {"currency": f"Invoice currency must match the organization default ({org.default_currency})."}
            )

        # ── Reminder schedule validation ─────────────────────────────────
        schedule_uuid = data.get("reminder_schedule", ...)  # sentinel to detect absence
        if schedule_uuid is not ...:
            if schedule_uuid is not None:
                from reminders.models import ReminderSchedule
                try:
                    sched_obj = ReminderSchedule.objects.get(id=schedule_uuid)
                except ReminderSchedule.DoesNotExist:
                    raise serializers.ValidationError(
                        {"reminder_schedule": "Reminder schedule not found."}
                    )
                if sched_obj.organization_id != org.id:
                    raise serializers.ValidationError(
                        {"reminder_schedule": "Reminder schedule must belong to the active organization."}
                    )
                if not sched_obj.enabled or sched_obj.archived:
                    raise serializers.ValidationError(
                        {"reminder_schedule": "Reminder schedule is archived or disabled."}
                    )
                data["_resolved_reminder_schedule"] = sched_obj
            else:
                data["_resolved_reminder_schedule"] = None

        # Track whether schedule-related fields changed (for update path)
        if self.instance:
            old_schedule_id = self.instance.reminder_schedule_id
            new_schedule_obj = data.get("_resolved_reminder_schedule", ...)
            new_no_reminders = data.get("no_reminders", ...)
            schedule_field_changed = (
                (new_schedule_obj is not ... and (
                    new_schedule_obj is None and old_schedule_id is not None
                    or new_schedule_obj is not None and str(new_schedule_obj.id) != str(old_schedule_id or "")
                ))
                or (new_no_reminders is not ... and new_no_reminders != self.instance.no_reminders)
            )
            data["_old_schedule_id"] = old_schedule_id
            data["_schedule_field_changed"] = schedule_field_changed

        items_data = data.get("items", None)

        # ── Determine place of supply (intra vs inter-state) ─────────────
        from products.gst import determine_place_of_supply, split_line_tax
        is_intra, gst_warning = determine_place_of_supply(org.state or "", customer.state or "")

        # ── Compute totals ───────────────────────────────────────────────
        # When line items are provided, the server computes subtotal and tax
        # from the items (the frontend preview is display-only). When no items
        # are provided (e.g. file import, or a header-only update), the
        # supplied subtotal/tax are used as-is — preserving existing behavior.
        if items_data:
            subtotal = sum(it["line_total_minor"] for it in items_data)
            tax = sum(it.get("gst_tax_minor", 0) for it in items_data)
            data["subtotal_minor"] = subtotal
            data["tax_minor"] = tax
            # Apply the CGST/SGST/IGST split to each line based on place of supply.
            for it in items_data:
                cgst, sgst, igst = split_line_tax(it.get("gst_tax_minor", 0), is_intra)
                it["gst_cgst_minor"] = cgst
                it["gst_sgst_minor"] = sgst
                it["gst_igst_minor"] = igst
        else:
            subtotal = data.get("subtotal_minor", getattr(self.instance, "subtotal_minor", 0))
            discount = data.get("discount_minor", getattr(self.instance, "discount_minor", 0))
            tax = data.get("tax_minor", getattr(self.instance, "tax_minor", 0))

        discount = data.get("discount_minor", getattr(self.instance, "discount_minor", 0))
        if subtotal <= 0:
            raise serializers.ValidationError({"subtotal_minor": "Subtotal must be positive."})
        if subtotal > MAX_SINGLE_AMOUNT_MINOR:
            raise serializers.ValidationError(
                {"subtotal_minor": "Subtotal exceeds the maximum allowed."}
            )
        if discount < 0:
            raise serializers.ValidationError({"discount_minor": "Discount cannot be negative."})
        if tax < 0:
            raise serializers.ValidationError({"tax_minor": "Tax cannot be negative."})
        if tax > MAX_SINGLE_AMOUNT_MINOR:
            raise serializers.ValidationError(
                {"tax_minor": "Tax exceeds the maximum allowed."}
            )
        if discount > subtotal:
            raise serializers.ValidationError(
                {"discount_minor": "Discount cannot exceed subtotal."}
            )

        data["_calculated_total"] = subtotal - discount + tax
        if data["_calculated_total"] > MAX_SINGLE_AMOUNT_MINOR:
            raise serializers.ValidationError(
                "Invoice total exceeds the maximum allowed."
            )
        data["_gst_warning"] = gst_warning
        data["_has_items"] = bool(items_data)
        return data

    def create(self, data):
        total = data.pop("_calculated_total")
        gst_warning = data.pop("_gst_warning", "")
        data.pop("_has_items", False)
        data.pop("_old_schedule_id", None)
        data.pop("_schedule_field_changed", None)
        # Resolve reminder_schedule UUID to FK instance (or None)
        resolved_schedule = data.pop("_resolved_reminder_schedule", ...)
        if resolved_schedule is not ...:
            data["reminder_schedule"] = resolved_schedule
        else:
            # Field was not submitted — remove from data so the model default (None) applies
            data.pop("reminder_schedule", None)
        items_data = data.pop("items", [])
        req = self.context["request"]
        
        try:
            with transaction.atomic():
                invoice = Invoice.objects.create(
                    organization=req.membership.organization,
                    created_by=req.user,
                    total_minor=total,
                    **data,
                )
                invoice._gst_warning = gst_warning
                for idx, item_data in enumerate(items_data):
                    item_data["sort_order"] = idx
                    InvoiceItem.objects.create(
                        organization=invoice.organization,
                        invoice=invoice,
                        **item_data,
                    )
                AuditLog.objects.create(
                    organization=invoice.organization,
                    actor=req.user,
                    action="invoice.created",
                    entity_type="invoice",
                    entity_id=str(invoice.id),
                    summary=f"Created invoice {invoice.invoice_number}",
                )
            return invoice
        except IntegrityError as e:
            # Check if this is a duplicate invoice number error
            if 'unique_invoice_number_per_org' in str(e):
                invoice_number = data.get('invoice_number', 'unknown')
                next_number = get_next_invoice_number(req.membership.organization)
                suggestion = f" Try using '{next_number}' instead." if next_number else ""
                raise serializers.ValidationError({
                    "invoice_number": f"Invoice number '{invoice_number}' already exists in your organization.{suggestion}"
                })
            # Re-raise if it's a different integrity error
            raise

    def update(self, instance, data):
        # VOID is a terminal state: a voided invoice can no longer be edited.
        if instance.status == Invoice.Status.VOID:
            raise serializers.ValidationError(
                "Void invoices cannot be modified. Create a new invoice instead."
            )
        total = data.pop("_calculated_total")
        gst_warning = data.pop("_gst_warning", "")
        has_items = data.pop("_has_items", False)
        items_data = data.pop("items", []) if has_items else None
        old_schedule_id = data.pop("_old_schedule_id", None)
        schedule_field_changed = data.pop("_schedule_field_changed", False)
        # Resolve reminder_schedule UUID to FK instance (or sentinel meaning "not submitted")
        resolved_schedule = data.pop("_resolved_reminder_schedule", ...)
        if resolved_schedule is not ...:
            data["reminder_schedule"] = resolved_schedule
        else:
            data.pop("reminder_schedule", None)
        req = self.context["request"]
        # Guard against changing totals when allocations exist
        active_allocs = instance.allocations.filter(reversed_at__isnull=True)
        if active_allocs.exists() and total != instance.total_minor:
            raise serializers.ValidationError(
                "Reverse existing allocations before changing a paid invoice total."
            )
        if data.get("status") == Invoice.Status.VOID and active_allocs.exists():
            raise serializers.ValidationError(
                "Invoices with active allocations cannot be voided. Reverse allocations first."
            )
        with transaction.atomic():
            for key, value in data.items():
                setattr(instance, key, value)
            instance.total_minor = total
            instance.updated_by = req.user
            instance.save()
            # Replace line items when provided (supports editing GST on an invoice).
            if items_data is not None:
                instance.items.all().delete()
                for idx, item_data in enumerate(items_data):
                    item_data["sort_order"] = idx
                    InvoiceItem.objects.create(
                        organization=instance.organization,
                        invoice=instance,
                        **item_data,
                    )
            instance._gst_warning = gst_warning
            AuditLog.objects.create(
                organization=instance.organization,
                actor=req.user,
                action="invoice.updated",
                entity_type="invoice",
                entity_id=str(instance.id),
                summary=f"Updated invoice {instance.invoice_number}",
            )
            # Audit log for schedule change
            if schedule_field_changed:
                new_no_reminders = instance.no_reminders
                new_schedule = instance.reminder_schedule
                AuditLog.objects.create(
                    organization=instance.organization,
                    actor=req.user,
                    action="invoice.reminder_schedule_changed",
                    entity_type="invoice",
                    entity_id=str(instance.id),
                    summary=(
                        f"Reminder schedule changed on invoice {instance.invoice_number}: "
                        f"no_reminders={new_no_reminders}, "
                        f"schedule={new_schedule.name if new_schedule else 'default'}"
                    ),
                )

        # Trigger reschedule outside the atomic block so the saved state is visible
        if schedule_field_changed:
            from reminders.schedule_tasks import reschedule_invoice_reminders
            reschedule_invoice_reminders(instance, old_schedule_id=old_schedule_id)

        return instance


# ---------------------------------------------------------------------------
# Payment
# ---------------------------------------------------------------------------

class AllocationInputSerializer(serializers.Serializer):
    invoice = serializers.UUIDField()
    amount_minor = serializers.IntegerField(min_value=1)


class AllocationSerializer(serializers.ModelSerializer):
    invoice_number = serializers.CharField(source="invoice.invoice_number", read_only=True)

    class Meta:
        model = PaymentAllocation
        fields = ["id", "invoice", "invoice_number", "amount_minor", "created_at", "reversed_at"]


class PaymentSerializer(serializers.ModelSerializer):
    allocations_input = AllocationInputSerializer(many=True, write_only=True, required=False)
    allocations = AllocationSerializer(many=True, read_only=True)
    unallocated_minor = serializers.SerializerMethodField()

    class Meta:
        model = Payment
        fields = [
            "id", "customer", "payment_date", "amount_minor", "currency",
            "method", "reference", "notes", "status",
            "idempotency_key",
            "allocations_input", "allocations", "unallocated_minor", "created_at",
        ]
        read_only_fields = ["id", "status", "created_at"]
        extra_kwargs = {"idempotency_key": {"write_only": True, "required": False, "allow_blank": True}}

    def get_unallocated_minor(self, obj):
        allocated = sum(
            a.amount_minor for a in obj.allocations.all() if a.reversed_at is None
        )
        return max(0, obj.amount_minor - allocated)

    def validate(self, data):
        req = self.context["request"]
        org = req.membership.organization
        customer = data.get("customer", getattr(self.instance, "customer", None))

        if customer and customer.organization_id != org.id:
            raise serializers.ValidationError(
                {"customer": "Customer is outside the active organization."}
            )
        amount = data.get("amount_minor", getattr(self.instance, "amount_minor", 0))
        if amount <= 0:
            raise serializers.ValidationError(
                {"amount_minor": "Payment amount must be positive."}
            )
        if amount > MAX_SINGLE_AMOUNT_MINOR:
            raise serializers.ValidationError(
                {"amount_minor": (
                    f"Payment amount exceeds the maximum allowed "
                    f"(₹{MAX_SINGLE_AMOUNT_MINOR / 100:,.0f})."
                )}
            )

        # ── Idempotency key enforcement (org-scoped) ─────────────────────
        # A reused idempotency key must never create a second payment.
        # - identical details -> return the existing payment (safe retry)
        # - different details -> reject with 400 (conflicting retry)
        idem_key = (data.get("idempotency_key") or "").strip()
        if idem_key:
            existing_key = Payment.objects.filter(
                organization=org, idempotency_key=idem_key
            ).exclude(pk=getattr(self.instance, "pk", None)).first()
            if existing_key:
                same_details = (
                    existing_key.customer_id == (customer.id if customer else None)
                    and existing_key.amount_minor == amount
                    and str(existing_key.payment_date) == str(data.get("payment_date", existing_key.payment_date))
                    and (data.get("reference") or "") == existing_key.reference
                    and (data.get("method") or existing_key.method) == existing_key.method
                )
                if same_details:
                    data["_idempotent_existing"] = existing_key
                else:
                    raise serializers.ValidationError(
                        {"idempotency_key": (
                            "A payment with this idempotency key already exists "
                            "with different details. Use a new key."
                        )}
                    )
        currency = data.get("currency", getattr(self.instance, "currency", org.default_currency))
        if currency != org.default_currency:
            raise serializers.ValidationError(
                {"currency": f"Payment currency must match the organization default ({org.default_currency})."}
            )

        # Duplicate reference warning (non-blocking)
        ref = data.get("reference", "")
        if ref:
            exists = Payment.objects.filter(
                organization=org, customer=customer, reference=ref
            ).exclude(pk=getattr(self.instance, "pk", None)).exists()
            if exists:
                data["_duplicate_ref_warning"] = (
                    f"A payment with reference '{ref}' already exists for this customer."
                )

        # Exact-duplicate guard: same customer/amount/currency/date/reference
        # with a *different* idempotency key is a likely double-entry error.
        # Reject it explicitly so callers notice; they can use the same key
        # for a genuine safe-retry.
        payment_date = data.get("payment_date")
        idem_key_provided = (data.get("idempotency_key") or "").strip()
        if ref and payment_date and customer:
            existing_qs = Payment.objects.filter(
                organization=org,
                customer=customer,
                amount_minor=amount,
                currency=currency,
                payment_date=payment_date,
                reference=ref,
            ).exclude(pk=getattr(self.instance, "pk", None))
            existing_exact = existing_qs.first()
            if existing_exact:
                if idem_key_provided and idem_key_provided == (existing_exact.idempotency_key or ""):
                    # Genuine safe retry with the same key — return as-is
                    data["_idempotent_existing"] = existing_exact
                else:
                    raise serializers.ValidationError(
                        "A payment with identical customer, amount, date and "
                        "reference already exists. If this is a retry, use the "
                        "same idempotency key as the original request."
                    )

        allocations = data.get("allocations_input", [])
        alloc_total = sum(x["amount_minor"] for x in allocations)
        if alloc_total > amount:
            raise serializers.ValidationError(
                f"Total allocation of ₹{alloc_total / 100:,.2f} exceeds "
                f"payment amount of ₹{amount / 100:,.2f}."
            )
        seen_invoices = set()
        for item in allocations:
            if item["invoice"] in seen_invoices:
                raise serializers.ValidationError("Duplicate invoice in allocations.")
            seen_invoices.add(item["invoice"])
            inv = Invoice.objects.filter(
                id=item["invoice"],
                organization=org,
                customer=customer,
                status=Invoice.Status.ISSUED,
            ).prefetch_related("allocations").first()
            if not inv:
                raise serializers.ValidationError(
                    f"Invoice {item['invoice']} must be issued, belong to this "
                    "customer and organization."
                )
            active_paid = sum(
                a.amount_minor for a in inv.allocations.all() if a.reversed_at is None
            )
            if item["amount_minor"] > inv.total_minor - active_paid:
                raise serializers.ValidationError(
                    f"Allocation of ₹{item['amount_minor'] / 100:,.2f} exceeds "
                    f"invoice {inv.invoice_number} outstanding balance of "
                    f"₹{(inv.total_minor - active_paid) / 100:,.2f}."
                )
        return data

    @transaction.atomic
    def create(self, data):
        # Idempotency — return existing payment if exact match
        existing = data.pop("_idempotent_existing", None)
        if existing:
            return existing
        data.pop("_duplicate_ref_warning", None)
        allocations = data.pop("allocations_input", [])
        req = self.context["request"]
        try:
            payment = Payment.objects.create(
                organization=req.membership.organization,
                recorded_by=req.user,
                **data,
            )
        except IntegrityError as e:
            # Two concurrent POSTs with the same idempotency key can both
            # pass validation; the unique constraint makes the second one
            # fail here. Return the winner instead of a 500.
            if "unique_idempotency_key_per_org" in str(e):
                existing = Payment.objects.filter(
                    organization=req.membership.organization,
                    idempotency_key=data.get("idempotency_key", ""),
                ).first()
                if existing:
                    return existing
            raise
        for item in allocations:
            # Row-lock the invoice BEFORE re-reading its balance, so two
            # concurrent payments cannot both allocate against the same
            # outstanding balance (double-allocation race).
            inv = Invoice.objects.select_for_update().get(
                id=item["invoice"],
                organization=payment.organization,
            )
            # Re-validate under the lock (the pre-flight check in
            # validate() ran without the lock and may be stale).
            if inv.status != Invoice.Status.ISSUED:
                raise serializers.ValidationError(
                    f"Invoice {inv.invoice_number} is not issued; cannot allocate."
                )
            if inv.customer_id != payment.customer_id:
                raise serializers.ValidationError(
                    f"Invoice {inv.invoice_number} belongs to a different customer."
                )
            if item["amount_minor"] > MAX_SINGLE_AMOUNT_MINOR:
                raise serializers.ValidationError(
                    {"amount_minor": "Allocation amount exceeds the maximum allowed."}
                )
            active_paid = PaymentAllocation.objects.filter(
                invoice=inv, reversed_at__isnull=True
            ).aggregate(total=Sum("amount_minor"))["total"] or 0
            outstanding = inv.total_minor - active_paid
            if item["amount_minor"] > outstanding:
                raise serializers.ValidationError(
                    f"Allocation of ₹{item['amount_minor'] / 100:,.2f} exceeds "
                    f"invoice {inv.invoice_number} outstanding balance of "
                    f"₹{outstanding / 100:,.2f}."
                )
            PaymentAllocation.objects.create(
                organization=payment.organization,
                payment=payment,
                invoice=inv,
                amount_minor=item["amount_minor"],
                created_by=req.user,
            )
        AuditLog.objects.create(
            organization=payment.organization,
            actor=req.user,
            action="payment.recorded",
            entity_type="payment",
            entity_id=str(payment.id),
            summary=f"Recorded payment of ₹{payment.amount_minor / 100:.2f}",
        )
        return payment


# ---------------------------------------------------------------------------
# AuditLog
# ---------------------------------------------------------------------------

class AuditSerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = [
            "id", "action", "entity_type", "entity_id",
            "summary", "actor_name", "request_id", "created_at",
        ]

    def get_actor_name(self, obj):
        if obj.actor:
            return obj.actor.get_full_name() or obj.actor.email
        return "System"
