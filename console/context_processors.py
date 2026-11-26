"""Adds pending-action badge counts for the console sidebar."""

from django.conf import settings

from accounts.models import Testimonial
from payments.models import Withdrawal


def console_stats(request):
    if not (request.user.is_authenticated and request.user.is_staff):
        return {}
    return {
        "pending_payout_count": Withdrawal.objects.filter(
            status=Withdrawal.Status.REQUESTED
        ).count(),
        "pending_testimonial_count": Testimonial.objects.filter(
            status=Testimonial.Status.PENDING
        ).count(),
        "paystack_transfers_enabled": bool(settings.PAYSTACK_SECRET_KEY),
    }
