from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .models import Notification
from .notifications import notification_feed_items, notification_menu_context


def _wants_json(request):
    return (
        request.headers.get("x-requested-with") == "XMLHttpRequest"
        or "application/json" in request.headers.get("accept", "")
    )


def _menu_payload(request):
    """Render the dropdown partial plus JSON metadata for the bell polling."""
    context = notification_menu_context(request.user)
    html = render_to_string("community/_notification_items.html", context)
    return {
        "ok": True,
        "unread_count": context["unread_notification_count"],
        "latest_id": context["latest_notification_id"],
        "html": html.strip(),
        "notifications": notification_feed_items(context["recent_notifications"]),
    }


@login_required
@require_GET
def notifications_list(request):
    unread_only = request.GET.get("filter") == "unread"
    all_notifications = Notification.objects.filter(recipient=request.user)
    unread_count = all_notifications.filter(is_read=False).count()
    queryset = all_notifications.select_related(
        "actor",
        "community",
        "community__course",
        "message",
        "message__community",
        "message__community__course",
    ).order_by("-created", "-id")
    if unread_only:
        queryset = queryset.filter(is_read=False)
    paginator = Paginator(queryset, 25)
    page_obj = paginator.get_page(request.GET.get("page"))
    return render(
        request,
        "community/notifications.html",
        {
            "page_obj": page_obj,
            "notification_list": page_obj.object_list,
            "unread_only": unread_only,
            "notification_unread_count": unread_count,
            "total_notifications": all_notifications.count(),
        },
    )


@login_required
@require_GET
def notification_feed(request):
    return JsonResponse(_menu_payload(request))


@login_required
@require_POST
def notification_read_all(request):
    Notification.objects.filter(recipient=request.user, is_read=False).update(
        is_read=True, read_at=timezone.now()
    )
    if _wants_json(request):
        return JsonResponse(_menu_payload(request))
    return redirect("community:notifications")


@login_required
@require_POST
def notification_read(request, pk):
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    if not notification.is_read:
        notification.is_read = True
        notification.read_at = timezone.now()
        notification.save(update_fields=["is_read", "read_at"])
    if _wants_json(request):
        payload = _menu_payload(request)
        payload["id"] = notification.pk
        return JsonResponse(payload)
    return redirect("community:notifications")
