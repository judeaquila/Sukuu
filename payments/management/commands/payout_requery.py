"""Re-check every payout transfer sitting in PROCESSING with Paystack.

Run periodically (e.g. every 5 minutes via cron / scheduled task) so payouts
settle even when Paystack's transfer.* webhooks are missed or delayed:

    python manage.py payout_requery
"""

from django.core.management.base import BaseCommand

from payments.services import requery_processing_withdrawals


class Command(BaseCommand):
    help = "Ask Paystack for the status of all in-flight payout transfers and settle terminal ones."

    def handle(self, *args, **options):
        settled = requery_processing_withdrawals()
        if settled:
            for withdrawal_id, status in settled:
                self.stdout.write(f"Withdrawal {withdrawal_id} settled -> {status}")
            self.stdout.write(self.style.SUCCESS(f"{len(settled)} payout(s) settled."))
        else:
            self.stdout.write("No in-flight transfers settled (none pending or still processing).")
