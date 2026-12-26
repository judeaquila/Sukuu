"""Normalise legacy lowercase choice values on payment models.

Migration 0007 changed the choice *values* for PayoutAccount.kind,
Withdrawal.status/paid_via/kind and Coupon.kind from lowercase to capitalised
labels but rows created before it kept the old values. That broke payout
account recipient creation (kind matched against "Momo"/"Bank"), payout
balance/history filtering (status matched against "Paid"/"Rejected") and
coupon maths (kind matched against "Percent"/"Amount").

This data migration rewrites the legacy values in place.
"""

from django.db import migrations

KIND_MAP = {"momo": "Momo", "bank": "Bank"}
WITHDRAWAL_STATUS_MAP = {
    "requested": "Requested",
    "processing": "Processing",
    "paid": "Paid",
    "rejected": "Rejected",
}
PAID_VIA_MAP = {"manual": "Manual", "paystack": "Paystack"}
COUPON_KIND_MAP = {"percent": "Percent", "amount": "Amount"}


def _normalise(model, field, mapping):
    for old, new in mapping.items():
        model.objects.filter(**{field: old}).update(**{field: new})


def forwards(apps, schema_editor):
    PayoutAccount = apps.get_model("payments", "PayoutAccount")
    Withdrawal = apps.get_model("payments", "Withdrawal")
    Coupon = apps.get_model("payments", "Coupon")

    _normalise(PayoutAccount, "kind", KIND_MAP)
    _normalise(Withdrawal, "kind", KIND_MAP)
    _normalise(Withdrawal, "status", WITHDRAWAL_STATUS_MAP)
    _normalise(Withdrawal, "paid_via", PAID_VIA_MAP)
    _normalise(Coupon, "kind", COUPON_KIND_MAP)


class Migration(migrations.Migration):
    dependencies = [
        ("payments", "0007_alter_coupon_kind_alter_payoutaccount_account_name_and_more"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
