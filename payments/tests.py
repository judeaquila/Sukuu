"""Payment-flow tests: paid checkout, coupons, callback, webhook, free enroll.

Run with: .venv\\Scripts\\python manage.py test payments -v 2

Paystack's network calls are mocked here; the webhook is exercised through
the real HTTP endpoint with an HMAC-SHA512 signature computed from the
configured secret key, exactly as Paystack signs it.
"""

import hashlib
import hmac
import json
from unittest.mock import Mock, patch

from django.conf import settings
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from courses.models import Course, Enrollment, Lesson, Module
from payments.forms import PayoutAccountForm
from payments.models import Coupon, PayoutAccount, Transaction, Withdrawal
from payments.paystack import PaystackVerificationError
from payments.services import (
    creator_earnings_totals,
    ensure_paystack_recipient,
)

TEST_SECRET = "sk_test_payment-flow_secret"


@override_settings(PAYSTACK_SECRET_KEY=TEST_SECRET, PAYSTACK_PUBLIC_KEY="pk_test_public")
class PaymentFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.creator = User.objects.create_user(
            email="creator@test.gh", password="pw", full_name="Creator One",
            role=User.Role.CREATOR,
        )
        cls.student = User.objects.create_user(
            email="student@test.gh", password="pw", full_name="Student One",
        )
        cls.paid = Course.objects.create(
            creator=cls.creator, title="Paid Course", summary="s", price="100.00",
            status=Course.Status.PUBLISHED,
        )
        paid_module = Module.objects.create(course=cls.paid, title="M1")
        cls.paid_lesson = Lesson.objects.create(
            module=paid_module, title="L1", slug="paid-lesson", video_url="https://example.com/v",
        )
        cls.free = Course.objects.create(
            creator=cls.creator, title="Free Course", summary="s", price="0.00",
            status=Course.Status.PUBLISHED,
        )
        free_module = Module.objects.create(course=cls.free, title="FM1")
        cls.free_lesson = Lesson.objects.create(
            module=free_module, title="FL1", slug="free-lesson", video_url="https://example.com/v",
        )
        cls.coupon = Coupon.objects.create(
            creator=cls.creator, course=cls.paid, code="save20",
            kind=Coupon.Kind.PERCENT, value=20,
        )

    def setUp(self):
        self.client.force_login(self.student)

    # ------------------------------------------------------------------ helpers

    def _checkout(self, slug=None, coupon=None):
        data = {"coupon": coupon} if coupon else {}
        return self.client.post(
            reverse("payments:course_checkout", args=[slug or self.paid.slug]), data
        )

    def _pending_transaction(self, *, coupon=None, amount_minor=10000):
        """Create a PENDING transaction directly (isolates callback/webhook tests)."""
        coupon_obj = None
        discount = 0
        if coupon:
            coupon_obj = self.coupon
            discount = 10000 - amount_minor
        return Transaction.objects.create(
            user=self.student, course=self.paid, reference="OLTSCH-TESTREF0001",
            email=self.student.email, full_name=self.student.full_name,
            amount_minor=amount_minor, discount_minor=discount, coupon=coupon_obj,
            currency="GHS", status=Transaction.Status.PENDING,
        )

    def _webhook_payload(self, reference, amount_minor, status="success"):
        return {
            "event": "charge.success",
            "data": {
                "id": 998877,
                "reference": reference,
                "amount": amount_minor,
                "status": status,
                "channel": "mobile_money",
                "currency": "GHS",
            },
        }

    def _post_webhook(self, payload, secret=TEST_SECRET):
        body = json.dumps(payload).encode("utf-8")
        signature = hmac.new(secret.encode(), body, hashlib.sha512).hexdigest()
        return self.client.post(
            reverse("payments:webhook"),
            data=body,
            content_type="application/json",
            HTTP_X_PAYSTACK_SIGNATURE=signature,
        )

    # ---------------------------------------------------------- checkout & coupons

    def test_anonymous_checkout_redirects_to_login(self):
        self.client.logout()
        response = self._checkout()
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response.url)
        self.assertEqual(Transaction.objects.count(), 0)

    def test_paid_checkout_creates_pending_transaction_and_shows_modal(self):
        response = self._checkout()
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "payments/pay_modal.html")

        tx = Transaction.objects.get()
        self.assertEqual(tx.status, Transaction.Status.PENDING)
        self.assertEqual(tx.amount_minor, 10000)
        self.assertEqual(tx.discount_minor, 0)
        self.assertEqual(tx.currency, "GHS")
        self.assertTrue(tx.reference.startswith("OLTSCH-"))
        self.assertEqual(response.context["transaction"].pk, tx.pk)
        self.assertEqual(response.context["amount_value"], 10000)
        self.assertContains(response, tx.reference)
        self.assertContains(response, "GH₵100.00")
        self.assertContains(response, "PaystackPop.setup")
        self.assertFalse(Enrollment.objects.filter(user=self.student, course=self.paid).exists())

    def test_checkout_with_valid_coupon_applies_discount(self):
        response = self._checkout(coupon="save20")
        self.assertEqual(response.status_code, 200)
        tx = Transaction.objects.get()
        self.assertEqual(tx.amount_minor, 8000)
        self.assertEqual(tx.discount_minor, 2000)
        self.assertEqual(tx.coupon_id, self.coupon.pk)
        self.assertContains(response, "GH₵80.00")
        self.assertContains(response, "You save GH₵20.00")
        self.coupon.refresh_from_db()
        self.assertEqual(self.coupon.times_used, 0)

    def test_checkout_with_unknown_coupon_redirects_with_error(self):
        response = self.client.post(
            reverse("payments:course_checkout", args=[self.paid.slug]),
            {"coupon": "NOPE"},
            follow=True,
        )
        self.assertRedirects(response, reverse("courses:course_detail", args=[self.paid.slug]))
        self.assertEqual(Transaction.objects.count(), 0)
        self.assertTrue(any("doesn't exist" in str(m) for m in response.context["messages"]))

    def test_checkout_with_coupon_reducing_below_one_cedi_is_rejected(self):
        Coupon.objects.create(
            creator=self.creator, course=self.paid, code="almostfree",
            kind=Coupon.Kind.AMOUNT, value=9950,  # leaves GH₵0.50
        )
        response = self.client.post(
            reverse("payments:course_checkout", args=[self.paid.slug]),
            {"coupon": "almostfree"},
            follow=True,
        )
        self.assertEqual(Transaction.objects.count(), 0)
        self.assertTrue(any("too large" in str(m) for m in response.context["messages"]))

    def test_checkout_when_already_enrolled_redirects_to_my_learning(self):
        Enrollment.objects.create(user=self.student, course=self.paid, is_active=True)
        response = self._checkout()
        self.assertRedirects(response, reverse("accounts:my_learning"))
        self.assertEqual(Transaction.objects.count(), 0)

    def test_paid_checkout_requires_post(self):
        response = self.client.get(reverse("payments:course_checkout", args=[self.paid.slug]))
        self.assertRedirects(response, reverse("courses:course_detail", args=[self.paid.slug]))
        self.assertEqual(Transaction.objects.count(), 0)

    # --------------------------------------------------------------- free enrolment

    def test_course_page_posts_free_enroll_to_courses_enroll_view(self):
        response = self.client.get(reverse("courses:course_detail", args=[self.free.slug]))
        self.assertContains(response, f'action="{reverse("courses:enroll", args=[self.free.slug])}"')
        self.assertNotContains(response, f'action="{reverse("payments:course_checkout", args=[self.free.slug])}"')

    def test_free_enroll_grants_instant_access_without_transaction(self):
        response = self.client.post(reverse("courses:enroll", args=[self.free.slug]))
        self.assertRedirects(response, self.free_lesson.get_absolute_url())
        enrollment = Enrollment.objects.get(user=self.student, course=self.free)
        self.assertTrue(enrollment.is_active)
        self.assertEqual(enrollment.source, "free")
        self.assertEqual(Transaction.objects.count(), 0)

        lesson = self.client.get(self.free_lesson.get_absolute_url())
        self.assertEqual(lesson.status_code, 200)

    def test_paid_enroll_delegates_to_checkout_modal(self):
        response = self.client.post(reverse("courses:enroll", args=[self.paid.slug]))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "payments/pay_modal.html")
        self.assertEqual(Transaction.objects.filter(status=Transaction.Status.PENDING).count(), 1)

    def test_paid_lesson_stays_locked_until_payment_succeeds(self):
        lesson_url = self.paid_lesson.get_absolute_url()
        locked = self.client.get(lesson_url)
        self.assertRedirects(locked, reverse("courses:course_detail", args=[self.paid.slug]))

        self._pending_transaction()
        still_locked = self.client.get(lesson_url)
        self.assertRedirects(still_locked, reverse("courses:course_detail", args=[self.paid.slug]))

    # ---------------------------------------------------------------- callback

    def test_callback_success_verifies_grants_access_and_counts_coupon(self):
        tx = self._pending_transaction(coupon=True, amount_minor=8000)
        paystack_data = {
            "status": "success", "amount": 8000, "id": 4242,
            "channel": "mobile_money", "reference": tx.reference,
        }
        with patch("payments.paystack.PaystackAPI.verify", return_value=paystack_data) as verify:
            response = self.client.get(reverse("payments:callback"), {"reference": tx.reference})
        verify.assert_called_once_with(tx.reference)

        self.assertRedirects(response, reverse("courses:course_detail", args=[self.paid.slug]))
        tx.refresh_from_db()
        self.assertEqual(tx.status, Transaction.Status.SUCCESS)
        self.assertEqual(tx.paystack_id, "4242")
        self.assertEqual(tx.payment_channel, "mobile_money")
        # 10% platform commission on GH₵80
        self.assertEqual(tx.platform_fee_minor, 800)
        self.assertEqual(tx.creator_earnings, 72.0)

        enrollment = Enrollment.objects.get(user=self.student, course=self.paid)
        self.assertTrue(enrollment.is_active)
        self.assertEqual(enrollment.source, "paystack")
        self.coupon.refresh_from_db()
        self.assertEqual(self.coupon.times_used, 1)

        totals = creator_earnings_totals(self.creator)
        self.assertEqual(totals, {"gross_minor": 8000, "fee_minor": 800, "earnings_minor": 7200})

        # The lesson is now unlocked and the course is listed in "My Learning".
        self.assertEqual(self.client.get(self.paid_lesson.get_absolute_url()).status_code, 200)
        my_learning = self.client.get(reverse("accounts:my_learning"))
        self.assertContains(my_learning, "Paid Course")

    def test_callback_replay_is_idempotent_and_skips_verify(self):
        tx = self._pending_transaction(coupon=True, amount_minor=8000)
        paystack_data = {"status": "success", "amount": 8000, "id": 1, "channel": "card"}
        with patch("payments.paystack.PaystackAPI.verify", return_value=paystack_data):
            self.client.get(reverse("payments:callback"), {"reference": tx.reference})

        with patch("payments.paystack.PaystackAPI.verify") as verify:
            response = self.client.get(reverse("payments:callback"), {"reference": tx.reference})
        verify.assert_not_called()
        self.assertRedirects(response, reverse("courses:course_detail", args=[self.paid.slug]))
        self.coupon.refresh_from_db()
        self.assertEqual(self.coupon.times_used, 1)
        self.assertEqual(Enrollment.objects.filter(user=self.student, course=self.paid).count(), 1)

    def test_callback_failed_marks_transaction_failed_without_access(self):
        tx = self._pending_transaction()
        paystack_data = {"status": "failed", "amount": 10000, "id": 2, "channel": "card"}
        with patch("payments.paystack.PaystackAPI.verify", return_value=paystack_data):
            response = self.client.get(
                reverse("payments:callback"), {"reference": tx.reference}, follow=True
            )
        tx.refresh_from_db()
        self.assertEqual(tx.status, Transaction.Status.FAILED)
        self.assertFalse(Enrollment.objects.filter(user=self.student, course=self.paid).exists())
        self.assertTrue(any("Payment failed" in str(m) for m in response.context["messages"]))

    def test_callback_amount_mismatch_fails_and_does_not_grant_access(self):
        tx = self._pending_transaction(coupon=True, amount_minor=8000)
        paystack_data = {"status": "success", "amount": 100, "id": 3, "channel": "card"}
        with patch("payments.paystack.PaystackAPI.verify", return_value=paystack_data):
            self.client.get(reverse("payments:callback"), {"reference": tx.reference})
        tx.refresh_from_db()
        self.assertEqual(tx.status, Transaction.Status.FAILED)
        self.assertFalse(Enrollment.objects.filter(user=self.student, course=self.paid).exists())
        self.coupon.refresh_from_db()
        self.assertEqual(self.coupon.times_used, 0)

    def test_callback_verify_error_keeps_transaction_pending(self):
        tx = self._pending_transaction()
        with patch(
            "payments.paystack.PaystackAPI.verify",
            side_effect=PaystackVerificationError("not found"),
        ):
            response = self.client.get(
                reverse("payments:callback"), {"reference": tx.reference}, follow=True
            )
        tx.refresh_from_db()
        self.assertEqual(tx.status, Transaction.Status.PENDING)
        self.assertFalse(Enrollment.objects.filter(user=self.student, course=self.paid).exists())
        self.assertTrue(any("could not confirm" in str(m) for m in response.context["messages"]))

    def test_callback_missing_reference_returns_400(self):
        self.assertEqual(self.client.get(reverse("payments:callback")).status_code, 400)

    # ----------------------------------------------------------------- webhook

    def test_webhook_rejects_invalid_signature(self):
        tx = self._pending_transaction()
        payload = self._webhook_payload(tx.reference, 10000)
        response = self._post_webhook(payload, secret="wrong-secret")
        self.assertEqual(response.status_code, 403)
        tx.refresh_from_db()
        self.assertEqual(tx.status, Transaction.Status.PENDING)
        self.assertFalse(Enrollment.objects.filter(user=self.student, course=self.paid).exists())

    def test_webhook_charge_success_grants_access_and_is_idempotent(self):
        tx = self._pending_transaction(coupon=True, amount_minor=8000)
        payload = self._webhook_payload(tx.reference, 8000)

        response = self._post_webhook(payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"ok")

        tx.refresh_from_db()
        self.assertEqual(tx.status, Transaction.Status.SUCCESS)
        self.assertEqual(tx.payment_channel, "mobile_money")
        self.assertEqual(tx.platform_fee_minor, 800)
        enrollment = Enrollment.objects.get(user=self.student, course=self.paid)
        self.assertTrue(enrollment.is_active)
        self.assertEqual(enrollment.source, "paystack")
        self.coupon.refresh_from_db()
        self.assertEqual(self.coupon.times_used, 1)

        # Paystack retries webhooks — a duplicate must not double-count.
        replay = self._post_webhook(payload)
        self.assertEqual(replay.status_code, 200)
        self.coupon.refresh_from_db()
        self.assertEqual(self.coupon.times_used, 1)
        self.assertEqual(Enrollment.objects.filter(user=self.student, course=self.paid).count(), 1)

    def test_webhook_amount_mismatch_fails_transaction(self):
        tx = self._pending_transaction()
        response = self._post_webhook(self._webhook_payload(tx.reference, 500))
        self.assertEqual(response.status_code, 200)
        tx.refresh_from_db()
        self.assertEqual(tx.status, Transaction.Status.FAILED)
        self.assertFalse(Enrollment.objects.filter(user=self.student, course=self.paid).exists())

    def test_webhook_unknown_reference_is_acknowledged(self):
        response = self._post_webhook(self._webhook_payload("OLTSCH-DOESNOTEXIST", 10000))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Transaction.objects.count(), 0)

    def test_webhook_missing_signature_is_forbidden(self):
        response = self.client.post(
            reverse("payments:webhook"),
            data=json.dumps(self._webhook_payload("OLTSCH-X", 10000)),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)

    # ------------------------------------------------------------ status pages

    def test_checkout_pending_page_shows_transaction_state(self):
        tx = self._pending_transaction()
        response = self.client.get(
            reverse("payments:checkout_pending", args=[tx.reference])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, tx.reference)
        self.assertContains(response, "pending")
        self.assertContains(response, "GH₵100.00")

    def test_tampered_amount_in_webhook_does_not_affect_other_transactions(self):
        tx1 = self._pending_transaction()
        tx2 = Transaction.objects.create(
            user=self.student, course=self.paid, reference="OLTSCH-TESTREF0002",
            email=self.student.email, amount_minor=10000, status=Transaction.Status.PENDING,
        )
        self._post_webhook(self._webhook_payload(tx1.reference, 10000))
        tx1.refresh_from_db()
        tx2.refresh_from_db()
        self.assertEqual(tx1.status, Transaction.Status.SUCCESS)
        self.assertEqual(tx2.status, Transaction.Status.PENDING)


@override_settings(PAYSTACK_SECRET_KEY=TEST_SECRET, PAYSTACK_PUBLIC_KEY="pk_test_public")
class PayoutAndConsoleCasingTests(TestCase):
    """Regression tests for the capitalised choice values ("Momo", "Bank",
    "Requested", "Paid", "Published"...) — templates, forms, services and
    console views must all agree on the same casing."""

    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_superuser(
            email="staff@test.gh", password="pw", full_name="Staff", role=User.Role.CREATOR
        )
        cls.requester = User.objects.create_user(
            email="requester@test.gh", password="pw", role=User.Role.CREATOR
        )
        cls.paid_creator = User.objects.create_user(
            email="paid@test.gh", password="pw", role=User.Role.CREATOR
        )
        cls.momo_account = PayoutAccount.objects.create(
            user=cls.requester, kind=PayoutAccount.Kind.MOMO, provider_code="MTN",
            provider_name="MTN Mobile Money", account_number="0551234987",
            account_name="Requester One",
        )
        cls.bank_account = PayoutAccount.objects.create(
            user=cls.paid_creator, kind=PayoutAccount.Kind.BANK, provider_code="GH010100",
            provider_name="GCB Bank", account_number="1234567890",
            account_name="Paid Creator",
        )
        cls.requested = Withdrawal.objects.create(
            user=cls.requester, amount_minor=6000, payout_account=cls.momo_account,
            status=Withdrawal.Status.REQUESTED,
        )
        cls.requested.snapshot_account()
        cls.requested.save()
        cls.paid = Withdrawal.objects.create(
            user=cls.paid_creator, amount_minor=10000, payout_account=cls.bank_account,
            status=Withdrawal.Status.PAID, paid_via=Withdrawal.PaidVia.PAYSTACK,
        )
        cls.paid.snapshot_account()
        cls.paid.save()
        cls.published = Course.objects.create(
            creator=cls.paid_creator, title="Published Course", summary="s",
            price="50.00", status=Course.Status.PUBLISHED,
        )
        cls.draft = Course.objects.create(
            creator=cls.paid_creator, title="Draft Course", summary="s",
            price="40.00", status=Course.Status.DRAFT,
        )

    def setUp(self):
        self.client.force_login(self.staff)

    # ------------------------------------------------------------------ forms

    def test_payout_account_form_accepts_capitalised_kind_with_matching_provider(self):
        momo = [{"code": "MTN", "name": "MTN Mobile Money"}]
        banks = [{"code": "GH010100", "name": "GCB Bank"}]
        valid = PayoutAccountForm(
            data={
                "kind": "Momo", "provider_code": "MTN",
                "account_number": "0551234987", "account_name": "Ama",
            },
            momo=momo, banks=banks,
        )
        self.assertTrue(valid.is_valid(), valid.errors)

        valid_bank = PayoutAccountForm(
            data={
                "kind": "Bank", "provider_code": "GH010100",
                "account_number": "1234567890", "account_name": "Ama",
            },
            momo=momo, banks=banks,
        )
        self.assertTrue(valid_bank.is_valid(), valid_bank.errors)

        mismatched = PayoutAccountForm(
            data={
                "kind": "Momo", "provider_code": "GH010100",
                "account_number": "0551234987", "account_name": "Ama",
            },
            momo=momo, banks=banks,
        )
        self.assertFalse(mismatched.is_valid())

    # --------------------------------------------------------------- services

    def _fake_recipient_response(self, code="RCP_1"):
        resp = Mock()
        resp.status_code = 200
        resp.json.return_value = {
            "status": True,
            "data": {"recipient_code": code, "details": {"account_name": "Resolved Name"}},
        }
        return resp

    def test_ensure_paystack_recipient_sends_mobile_money_type_for_momo_account(self):
        with patch(
            "payments.paystack.requests.post",
            return_value=self._fake_recipient_response("RCP_MOMO"),
        ) as post:
            code, error = ensure_paystack_recipient(self.momo_account)
        self.assertEqual(code, "RCP_MOMO")
        self.assertIsNone(error)
        self.assertEqual(post.call_args.kwargs["json"]["type"], "mobile_money")

    def test_ensure_paystack_recipient_sends_ghipss_type_for_bank_account(self):
        with patch(
            "payments.paystack.requests.post",
            return_value=self._fake_recipient_response("RCP_BANK"),
        ) as post:
            code, error = ensure_paystack_recipient(self.bank_account)
        self.assertEqual(code, "RCP_BANK")
        self.assertIsNone(error)
        self.assertEqual(post.call_args.kwargs["json"]["type"], "ghipss")

    # ---------------------------------------------------------------- console

    @patch("console.views.requery_processing_withdrawals", return_value=[])
    def test_console_payouts_renders_and_filters_by_lowercase_status(self, _requery):
        index = self.client.get(reverse("console:payouts"))
        self.assertEqual(index.status_code, 200)
        self.assertContains(index, "requester@test.gh")
        self.assertContains(index, "paid@test.gh")

        requested = self.client.get(reverse("console:payouts") + "?status=requested")
        self.assertEqual(requested.status_code, 200)
        self.assertContains(requested, "requester@test.gh")
        self.assertNotContains(requested, "paid@test.gh")

        paid = self.client.get(reverse("console:payouts") + "?status=paid")
        self.assertEqual(paid.status_code, 200)
        self.assertContains(paid, "paid@test.gh")
        self.assertNotContains(paid, "requester@test.gh")

    @patch("console.views.requery_processing_withdrawals", return_value=[])
    def test_console_payout_mark_paid_stores_capitalised_paid_via(self, _requery):
        self.paid.delete()
        response = self.client.post(
            reverse("console:payout_action", args=[self.requested.pk]),
            {"action": "mark_paid", "paid_via": "Paystack", "external_reference": "TRF-1"},
        )
        self.assertRedirects(response, reverse("console:payouts"))
        self.requested.refresh_from_db()
        self.assertEqual(self.requested.status, Withdrawal.Status.PAID)
        self.assertEqual(self.requested.paid_via, Withdrawal.PaidVia.PAYSTACK)

    def test_console_courses_filters_by_lowercase_status(self):
        published = self.client.get(reverse("console:courses") + "?status=published")
        self.assertEqual(published.status_code, 200)
        self.assertContains(published, "Published Course")
        self.assertNotContains(published, "Draft Course")

        draft = self.client.get(reverse("console:courses") + "?status=draft")
        self.assertEqual(draft.status_code, 200)
        self.assertContains(draft, "Draft Course")
        self.assertNotContains(draft, "Published Course")

    def test_console_course_set_status_accepts_lowercase_keys(self):
        response = self.client.post(
            reverse("console:course_set_status", args=[self.published.pk]), {"to": "draft"}
        )
        self.assertRedirects(response, reverse("console:courses"))
        self.published.refresh_from_db()
        self.assertEqual(self.published.status, Course.Status.DRAFT)

        response = self.client.post(
            reverse("console:course_set_status", args=[self.published.pk]), {"to": "published"}
        )
        self.published.refresh_from_db()
        self.assertEqual(self.published.status, Course.Status.PUBLISHED)

    def test_creator_payout_page_renders_capitalised_statuses(self):
        self.client.force_login(self.requester)
        response = self.client.get(reverse("payments:payouts"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Requested")
        self.assertContains(response, "Cancel")  # only shown for Requested withdrawals
        self.assertContains(response, 'value="Momo"', html=False)
