"""
One-off audit script: find email/phone duplicates within same org.
Run from backend/ with venv activated:
  python audit_data.py
"""
import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from core.models import Customer
from django.db.models import Count


def main():
    print("=== EMAIL DUPLICATES WITHIN SAME ORG ===")
    dupes = (
        Customer.objects
        .exclude(email="")
        .values("organization_id", "email")
        .annotate(cnt=Count("id"))
        .filter(cnt__gt=1)
    )
    if not dupes:
        print("  None found")
    for d in dupes:
        rows = Customer.objects.filter(organization_id=d["organization_id"], email__iexact=d["email"])
        print(f"  Org {d['organization_id']} | email={d['email']!r} | count={d['cnt']}")
        for r in rows:
            print(f"    id={r.id} name={r.name!r}")

    print()
    print("=== PHONE DUPLICATES WITHIN SAME ORG ===")
    dupes2 = (
        Customer.objects
        .exclude(phone="")
        .values("organization_id", "phone")
        .annotate(cnt=Count("id"))
        .filter(cnt__gt=1)
    )
    if not dupes2:
        print("  None found")
    for d in dupes2:
        rows = Customer.objects.filter(organization_id=d["organization_id"], phone=d["phone"])
        print(f"  Org {d['organization_id']} | phone={d['phone']!r} | count={d['cnt']}")
        for r in rows:
            print(f"    id={r.id} name={r.name!r}")


if __name__ == "__main__":
    main()
