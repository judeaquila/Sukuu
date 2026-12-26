"""Staff-only admin console: platform management with KPIs, charts, Excel
exports and confirmed CRUD actions (Tailwind modals).

Every view is wrapped in `staff_required`; destructive actions are POST-only
and rendered through the shared confirm modal on the client.
"""

import logging
from datetime import timedelta
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.views import redirect_to_login
from django.db.models import Avg, Count, Q, Sum
from django.db.models.functions import TruncMonth, TruncWeek
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import CreatorProfile, Testimonial
from courses.models import Course, Enrollment, Review
from payments.models import Transaction, Withdrawal
from payments.services import (
    attempt_paystack_transfer,
    notify_withdrawal_status,
    requery_processing_withdrawals,
)

logger = logging.getLogger(__name__)

User = get_user_model()


def staff_required(view):
    """Staff-only access.

    Anonymous users go to login; authenticated non-staff users get bounced to
    the marketplace with a message (never back to login — that would loop,
    since the login page redirects authenticated users to their ?next=).
    """

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not request.user.is_staff:
            messages.error(request, "You don't have access to the admin console.")
            return redirect("/")
        return view(request, *args, **kwargs)

    return wrapped


# ---------------------------------------------------------------------------
# Overview
# ---------------------------------------------------------------------------


def _month_starts(count):
    """The first day of the last `count` months, oldest first."""
    today = timezone.localdate().replace(day=1)
    starts = []
    cursor = today
    for _ in range(count):
        starts.append(cursor)
        cursor = (cursor - timedelta(days=1)).replace(day=1)
    return list(reversed(starts))


def _week_starts(count):
    """The last `count` Mondays (inclusive of the current week), oldest first."""
    today = timezone.localdate()
    this_week = today - timedelta(days=today.weekday())
    return [this_week - timedelta(weeks=i) for i in range(count - 1, -1, -1)]


@staff_required
def overview(request):
    now = timezone.now()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    users = User.objects.aggregate(
        total=Count("id"),
        students=Count("id", filter=Q(role=User.Role.STUDENT)),
        creators=Count("id", filter=Q(role=User.Role.CREATOR)),
        new30=Count("id", filter=Q(date_joined__gte=now - timedelta(days=30))),
    )
    courses = Course.objects.aggregate(
        total=Count("id"),
        published=Count("id", filter=Q(status=Course.Status.PUBLISHED)),
    )
    enrollments_active = Enrollment.objects.filter(is_active=True).count()

    sales = Transaction.objects.filter(status=Transaction.Status.SUCCESS).aggregate(
        gross=Sum("amount_minor") or 0,
        fees=Sum("platform_fee_minor") or 0,
        count=Count("id"),
    )
    month_sales = Transaction.objects.filter(
        status=Transaction.Status.SUCCESS, created__gte=month_start
    ).aggregate(gross=Sum("amount_minor") or 0, count=Count("id"))

    payout_stats = Withdrawal.objects.aggregate(
        requested_c=Count("id", filter=Q(status=Withdrawal.Status.REQUESTED)),
        requested_v=Sum("amount_minor", filter=Q(status=Withdrawal.Status.REQUESTED)) or 0,
        processing_c=Count("id", filter=Q(status=Withdrawal.Status.PROCESSING)),
        processing_v=Sum("amount_minor", filter=Q(status=Withdrawal.Status.PROCESSING)) or 0,
        paid_v=Sum("amount_minor", filter=Q(status=Withdrawal.Status.PAID)) or 0,
    )

    # --- chart data -------------------------------------------------------
    months = _month_starts(6)
    rev_rows = (
        Transaction.objects.filter(
            status=Transaction.Status.SUCCESS, created__gte=months[0]
        )
        .annotate(m=TruncMonth("created"))
        .values("m")
        .annotate(v=Sum("amount_minor"))
    )
    rev_by_month = {r["m"].date(): r["v"] or 0 for r in rev_rows}
    revenue_series = {
        "labels": [m.strftime("%b %Y") for m in months],
        "values": [rev_by_month.get(m, 0) / 100 for m in months],
    }

    weeks = _week_starts(12)
    signup_rows = (
        User.objects.filter(date_joined__gte=weeks[0])
        .annotate(w=TruncWeek("date_joined"))
        .values("w")
        .annotate(c=Count("id"))
    )
    signups_by_week = {r["w"].date(): r["c"] for r in signup_rows}
    signup_series = {
        "labels": [w.strftime("%d %b") for w in weeks],
        "values": [signups_by_week.get(w, 0) for w in weeks],
    }

    cat_rows = (
        Transaction.objects.filter(status=Transaction.Status.SUCCESS)
        .values("course__category")
        .annotate(v=Sum("amount_minor"), n=Count("id"))
        .order_by("-v")
    )
    category_series = {
        "labels": [Course.Category(r["course__category"]).label for r in cat_rows],
        "values": [r["v"] / 100 for r in cat_rows],
    }

    top_rows = (
        Transaction.objects.filter(status=Transaction.Status.SUCCESS)
        .values("course__title")
        .annotate(v=Sum("amount_minor"), n=Count("id"))
        .order_by("-v")[:5]
    )
    top_courses = list(top_rows)

    recent_transactions = Transaction.objects.select_related("user", "course")[:8]
    pending_payouts = (
        Withdrawal.objects.filter(status=Withdrawal.Status.REQUESTED)
        .select_related("user")
        .order_by("created")[:8]
    )

    return render(
        request,
        "console/overview.html",
        {
            "users": users,
            "courses": courses,
            "enrollments_active": enrollments_active,
            "sales": sales,
            "month_sales": month_sales,
            "payout_stats": payout_stats,
            "revenue_series": revenue_series,
            "signup_series": signup_series,
            "category_series": category_series,
            "top_courses": top_courses,
            "recent_transactions": recent_transactions,
            "pending_payouts": pending_payouts,
            "revenue_json": revenue_series,
            "signup_json": signup_series,
            "category_json": category_series,
        },
    )


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------


@staff_required
def users(request):
    q = (request.GET.get("q") or "").strip()
    role = request.GET.get("role") or ""
    qs = (
        User.objects.annotate(
            enrollment_count=Count(
                "enrollments", filter=Q(enrollments__is_active=True), distinct=True
            ),
            course_count=Count("courses", distinct=True),
        )
        .prefetch_related("enrollments", "courses")
        .order_by("-date_joined")
    )
    if q:
        qs = qs.filter(Q(email__icontains=q) | Q(full_name__icontains=q))
    if role in (User.Role.STUDENT, User.Role.CREATOR):
        qs = qs.filter(role=role)

    return render(request, "console/users.html", {"user_list": qs, "q": q, "role": role})


@staff_required
@require_POST
def user_set_role(request, pk):
    user = get_object_or_404(User, pk=pk)
    role = request.POST.get("role")
    if user.is_superuser:
        messages.error(request, "Superusers can't be changed here.")
    elif role == User.Role.CREATOR:
        user.role = User.Role.CREATOR
        user.save(update_fields=["role"])
        CreatorProfile.objects.get_or_create(user=user)
        messages.success(request, f"{user.email} is now a creator.")
    elif role == User.Role.STUDENT:
        user.role = User.Role.STUDENT
        user.save(update_fields=["role"])
        messages.success(request, f"{user.email} is now a student (their profile is kept).")
    else:
        messages.error(request, "Unknown role.")
    return redirect("console:users")


@staff_required
@require_POST
def user_toggle_active(request, pk):
    user = get_object_or_404(User, pk=pk)
    if user.is_superuser:
        messages.error(request, "Superusers can't be deactivated here.")
    else:
        user.is_active = not user.is_active
        user.save(update_fields=["is_active"])
        verb = "reactivated" if user.is_active else "deactivated (they can no longer log in)"
        messages.success(request, f"{user.email} {verb}.")
    return redirect("console:users")


@staff_required
@require_POST
def user_delete(request, pk):
    user = get_object_or_404(User, pk=pk)
    if user == request.user:
        messages.error(request, "You can't delete your own account.")
    elif user.is_superuser:
        messages.error(request, "Superusers can only be deleted in Django admin.")
    else:
        email = user.email
        user.delete()
        messages.success(request, f"{email} and all their data were deleted.")
    return redirect("console:users")


# ---------------------------------------------------------------------------
# Courses
# ---------------------------------------------------------------------------


@staff_required
def courses(request):
    q = (request.GET.get("q") or "").strip()
    status = request.GET.get("status") or ""
    qs = (
        Course.objects.select_related("creator")
        .annotate(
            students=Count("enrollments", filter=Q(enrollments__is_active=True), distinct=True),
            rating=Avg("reviews__rating"),
        )
        .order_by("-created")
    )
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(creator__email__icontains=q))
    # URL uses lowercase keys (?status=published|draft); map to the choice values.
    status_map = {
        "published": Course.Status.PUBLISHED,
        "draft": Course.Status.DRAFT,
    }
    status_key = status.lower()
    if status_key in status_map:
        qs = qs.filter(status=status_map[status_key])
    else:
        status_key = ""

    return render(
        request, "console/courses.html", {"course_list": qs, "q": q, "status": status_key}
    )


@staff_required
@require_POST
def course_set_status(request, pk):
    course = get_object_or_404(Course, pk=pk)
    # The buttons post lowercase keys ("published"/"draft"); accept either form.
    to = (request.POST.get("to") or "").lower()
    if to == "published":
        course.status = Course.Status.PUBLISHED
        messages.success(request, f"“{course.title}” is now published.")
    elif to == "draft":
        course.status = Course.Status.DRAFT
        messages.success(request, f"“{course.title}” was unpublished (back to draft).")
    else:
        messages.error(request, "Unknown status.")
    course.save(update_fields=["status"])
    return redirect("console:courses")


@staff_required
@require_POST
def course_delete(request, pk):
    course = get_object_or_404(Course, pk=pk)
    title = course.title
    course.delete()
    messages.success(request, f"“{title}” and all its content were deleted.")
    return redirect("console:courses")


# ---------------------------------------------------------------------------
# Payout requests
# ---------------------------------------------------------------------------


PAYOUT_TAB_STATUSES = {
    "requested": Withdrawal.Status.REQUESTED,
    "processing": Withdrawal.Status.PROCESSING,
    "paid": Withdrawal.Status.PAID,
    "rejected": Withdrawal.Status.REJECTED,
}


@staff_required
def payouts(request):
    # URL/template tabs use lowercase keys; the model stores capitalised
    # choice values (Requested, Processing, Paid, Rejected).
    status_key = (request.GET.get("status") or "").lower()
    if status_key not in PAYOUT_TAB_STATUSES:
        status_key = ""
    # Safety net: ask Paystack about any transfer stuck in processing so the
    # page reflects reality even if a webhook was missed (also runs via cron
    # through `manage.py payout_requery`).
    try:
        requery_processing_withdrawals()
    except Exception:
        logger.exception("Payout requery failed during console page load")
    qs = Withdrawal.objects.select_related("user", "payout_account").order_by("-created")
    if status_key:
        qs = qs.filter(status=PAYOUT_TAB_STATUSES[status_key])

    tabs = {
        key: Withdrawal.objects.filter(status=code).count()
        for key, code in PAYOUT_TAB_STATUSES.items()
    }
    return render(
        request,
        "console/payouts.html",
        {"payouts": qs, "status": status_key, "tabs": tabs},
    )


@staff_required
@require_POST
def payout_action(request, pk):
    """Approve / mark paid / reject a payout request (guards the workflow)."""
    withdrawal = get_object_or_404(Withdrawal, pk=pk)
    action = request.POST.get("action")
    note = (request.POST.get("note") or "").strip()
    reference = (request.POST.get("external_reference") or "").strip()
    paid_via = request.POST.get("paid_via") or Withdrawal.PaidVia.MANUAL
    amount = withdrawal.amount

    if withdrawal.status in (Withdrawal.Status.PAID, Withdrawal.Status.REJECTED):
        messages.error(request, f"Payout #{withdrawal.id} is already settled.")
        return redirect("console:payouts")

    if action == "approve":
        can_transfer = (
            bool(settings.PAYSTACK_SECRET_KEY)
            and withdrawal.payout_account is not None
            and bool(withdrawal.payout_account.recipient_code)
        )
        if can_transfer:
            # Automatic path: initiate a real Paystack transfer to the linked
            # account. The withdrawal stays PROCESSING until Paystack confirms
            # (webhook transfer.success/failed/reversed or the requery job).
            withdrawal.status = Withdrawal.Status.PROCESSING
            if note:
                withdrawal.note = note
            withdrawal.save(update_fields=["status", "note"])
            ok, message = attempt_paystack_transfer(withdrawal)
            withdrawal.refresh_from_db()
            if withdrawal.status == Withdrawal.Status.PAID:
                messages.success(request, f"Payout of {amount} settled instantly — {message}")
            elif withdrawal.status == Withdrawal.Status.REJECTED:
                messages.error(request, f"Paystack reported the transfer {message.lower()}. Funds returned to the creator's balance.")
            elif ok:
                messages.success(request, f"Payout of {amount} approved — {message} You'll be notified when Paystack confirms.")
            else:
                # Transfer could not start: revert to Requested so the admin can
                # retry or settle it manually without a misleading state.
                withdrawal.status = Withdrawal.Status.REQUESTED
                withdrawal.external_reference = ""
                withdrawal.paid_via = Withdrawal.PaidVia.MANUAL
                withdrawal.save(update_fields=["status", "external_reference", "paid_via"])
                messages.error(
                    request,
                    f"Paystack transfer could not be started ({message}). "
                    "The request is back to Requested — retry or mark it paid manually.",
                )
        else:
            withdrawal.status = Withdrawal.Status.PROCESSING
            if note:
                withdrawal.note = note
            withdrawal.save(update_fields=["status", "note"])
            notify_withdrawal_status(withdrawal)
            messages.success(
                request,
                f"Payout of {amount} marked as processing — settle it manually and then Mark as paid.",
            )
    elif action == "mark_paid":
        withdrawal.status = Withdrawal.Status.PAID
        withdrawal.paid_via = (
            paid_via if paid_via in Withdrawal.PaidVia.values else Withdrawal.PaidVia.MANUAL
        )
        withdrawal.external_reference = reference or withdrawal.external_reference
        if note:
            withdrawal.note = note
        withdrawal.processed_at = timezone.now()
        withdrawal.save(
            update_fields=["status", "paid_via", "external_reference", "note", "processed_at"]
        )
        notify_withdrawal_status(withdrawal)
        messages.success(request, f"Payout of {amount} marked as paid.")
    elif action == "reject":
        withdrawal.status = Withdrawal.Status.REJECTED
        withdrawal.note = note or withdrawal.note
        withdrawal.processed_at = timezone.now()
        withdrawal.save(update_fields=["status", "note", "processed_at"])
        notify_withdrawal_status(withdrawal)
        messages.success(request, f"Payout of {amount} rejected — funds returned to balance.")
    else:
        messages.error(request, "Unknown action.")
    return redirect("console:payouts")


@staff_required
@require_POST
def payout_retry(request, pk):
    """Re-attempt the Paystack transfer for a PROCESSING withdrawal.

    Uses the same transfer reference as the first attempt, so per the Paystack
    docs this can never double-credit the creator.
    """
    withdrawal = get_object_or_404(
        Withdrawal.objects.select_related("user", "payout_account"), pk=pk
    )
    amount = withdrawal.amount
    if withdrawal.status != Withdrawal.Status.PROCESSING:
        messages.error(request, "Only payouts currently processing can be retried.")
        return redirect("console:payouts")
    if not (
        withdrawal.payout_account and withdrawal.payout_account.recipient_code
    ):
        messages.error(request, "This payout has no Paystack recipient — settle it manually.")
        return redirect("console:payouts")

    ok, message = attempt_paystack_transfer(withdrawal)
    withdrawal.refresh_from_db()
    if withdrawal.status == Withdrawal.Status.PAID:
        messages.success(request, f"Payout of {amount} settled instantly — {message}")
    elif withdrawal.status == Withdrawal.Status.REJECTED:
        messages.error(request, f"Paystack reported the transfer {message.lower()}. Funds returned to the creator's balance.")
    elif ok:
        messages.success(request, f"Transfer re-initiated — {message}")
    else:
        messages.error(request, f"Retry failed: {message}")
    return redirect("console:payouts")


# ---------------------------------------------------------------------------
# Sales / transactions
# ---------------------------------------------------------------------------


@staff_required
def sales(request):
    q = (request.GET.get("q") or "").strip()
    status = request.GET.get("status") or ""
    qs = Transaction.objects.select_related("user", "course").order_by("-created")
    if q:
        qs = qs.filter(
            Q(reference__icontains=q)
            | Q(email__icontains=q)
            | Q(course__title__icontains=q)
        )
    if status:
        qs = qs.filter(status=status)
    return render(
        request, "console/sales.html", {"transactions": qs, "q": q, "status": status}
    )


# ---------------------------------------------------------------------------
# Testimonials moderation
# ---------------------------------------------------------------------------


@staff_required
def testimonials(request):
    status = request.GET.get("status") or ""
    qs = Testimonial.objects.select_related("user").order_by("-updated")
    if status:
        qs = qs.filter(status=status)
    tabs = {code: Testimonial.objects.filter(status=code).count() for code, _ in Testimonial.Status.choices}
    return render(
        request,
        "console/testimonials.html",
        {"testimonials": qs, "status": status, "tabs": tabs},
    )


@staff_required
@require_POST
def testimonial_action(request, pk):
    """Approve / reject / delete a testimonial submission."""
    testimonial_obj = get_object_or_404(Testimonial.objects.select_related("user"), pk=pk)
    action = request.POST.get("action")
    note = (request.POST.get("note") or "").strip()[:300]

    if action == "approve":
        testimonial_obj.status = Testimonial.Status.APPROVED
        if note:
            testimonial_obj.staff_note = note
        testimonial_obj.save(update_fields=["status", "staff_note", "updated"])
        messages.success(
            request, f"Testimonial by {testimonial_obj.user.email} is now live on the landing page."
        )
    elif action == "reject":
        testimonial_obj.status = Testimonial.Status.REJECTED
        testimonial_obj.staff_note = note
        testimonial_obj.save(update_fields=["status", "staff_note", "updated"])
        messages.success(
            request,
            f"Testimonial by {testimonial_obj.user.email} rejected — they can edit and resubmit.",
        )
    elif action == "delete":
        email = testimonial_obj.user.email
        testimonial_obj.delete()
        messages.success(request, f"Testimonial by {email} deleted.")
    else:
        messages.error(request, "Unknown action.")
    return redirect("console:testimonials")


# ---------------------------------------------------------------------------
# Reviews moderation
# ---------------------------------------------------------------------------


@staff_required
def reviews(request):
    qs = Review.objects.select_related("course", "user").order_by("-created")
    return render(request, "console/reviews.html", {"reviews": qs})


@staff_required
@require_POST
def review_toggle_feature(request, pk):
    review = get_object_or_404(Review, pk=pk)
    review.is_featured = not review.is_featured
    review.save(update_fields=["is_featured"])
    verb = "pinned to" if review.is_featured else "unpinned from"
    messages.success(request, f"Review {verb} “{review.course.title}”.")
    return redirect("console:reviews")


@staff_required
@require_POST
def review_delete(request, pk):
    review = get_object_or_404(Review, pk=pk)
    review.delete()
    messages.success(request, "The review was deleted (its community mirror is removed too).")
    return redirect("console:reviews")
