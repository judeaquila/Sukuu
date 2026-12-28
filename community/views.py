import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Max, OuterRef, Q, Subquery
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from courses.models import Enrollment, enrollment_for

from .forms import MessageForm
from .gifs import search_gifs
from .models import Community, Message, Notification
from .notifications import mark_community_notifications_read, notify_community_message
from .utils import chat_day_label, message_excerpt, user_display_name

logger = logging.getLogger(__name__)

PERMISSION_DENIED = "Enroll in the course to join the community."


def _access(request, course_slug, community=None):
    """Return (course, community, is_creator) or None when user can't enter."""
    from courses.models import Course

    if not request.user.is_authenticated:
        return None
    course = get_object_or_404(Course, slug=course_slug)
    is_creator = request.user == course.creator or request.user.is_staff
    enrollment = enrollment_for(request.user, course)
    if not (is_creator or enrollment):
        return None
    if community is None:
        community = Community.objects.filter(course=course).first()
        if community is None:
            community = Community.objects.create(
                course=course,
                name=f"{course.title} — Community",
                description=course.summary,
            )
    return course, community, is_creator


def _denied(request, course_slug):
    messages.info(request, PERMISSION_DENIED)
    return redirect("courses:course_detail", course_slug)


def _wants_json(request):
    return (
        request.headers.get("x-requested-with") == "XMLHttpRequest"
        or "application/json" in request.headers.get("accept", "")
    )


def _denied_or_json(request, course_slug):
    if _wants_json(request):
        return JsonResponse({"ok": False, "error": PERMISSION_DENIED}, status=403)
    return _denied(request, course_slug)


def _messages_queryset(community):
    return (
        community.messages.select_related(
            "author", "reply_to", "reply_to__author", "review", "community__course"
        )
        .annotate(like_total=Count("likes", distinct=True))
    )


def _liked_ids(user, community):
    if not user.is_authenticated:
        return set()
    return set(
        Message.objects.filter(community=community, likes=user).values_list("id", flat=True)
    )


def _first_error(form):
    _field, errors = next(iter(form.errors.items()))
    return errors[0]


def _message_payload(message, request, course, is_creator, liked_ids):
    html = render_to_string(
        "community/_message.html",
        {
            "message": message,
            "user": request.user,
            "course": course,
            "is_creator": is_creator,
            "liked_ids": liked_ids,
        },
        request=request,
    )
    local_created = timezone.localtime(message.created)
    return {
        "id": message.pk,
        "html": html.strip(),
        "day": local_created.strftime("%Y-%m-%d"),
        "day_label": chat_day_label(message.created),
        "created": local_created.isoformat(),
    }


def community(request, course_slug):
    access = _access(request, course_slug)
    if access is None:
        return _denied(request, course_slug)
    course, community, is_creator = access
    mark_community_notifications_read(request.user, community)
    message_list = list(_messages_queryset(community))
    members_count = (
        Enrollment.objects.filter(course=course, is_active=True)
        .values("user_id").distinct().count()
        + 1  # the course creator
    )
    return render(
        request,
        "community/community.html",
        {
            "course": course,
            "community": community,
            "chat_messages": message_list,
            "liked_ids": _liked_ids(request.user, community),
            "is_creator": is_creator,
            "members_count": members_count,
            "last_message_id": max((m.pk for m in message_list), default=0),
        },
    )


@login_required
@require_POST
def message_send(request, course_slug):
    access = _access(request, course_slug)
    if access is None:
        return _denied_or_json(request, course_slug)
    course, community, is_creator = access
    form = MessageForm(request.POST, request.FILES, community=community)
    if not form.is_valid():
        error = _first_error(form)
        if _wants_json(request):
            return JsonResponse({"ok": False, "error": error}, status=400)
        messages.error(request, error)
        return redirect("community:community", course.slug)
    message = form.save(commit=False)
    message.author = request.user
    message.save()
    try:
        notify_community_message(message)
    except Exception:
        logger.exception("Could not create community notifications for message %s", message.pk)
    message = _messages_queryset(community).get(pk=message.pk)
    if _wants_json(request):
        payload = _message_payload(
            message, request, course, is_creator, _liked_ids(request.user, community)
        )
        return JsonResponse({"ok": True, "message": payload, "last_id": message.pk})
    return redirect(message.get_absolute_url())


@login_required
@require_GET
def message_poll(request, course_slug):
    access = _access(request, course_slug)
    if access is None:
        return _denied_or_json(request, course_slug)
    course, community, is_creator = access
    mark_community_notifications_read(request.user, community)
    try:
        after = max(0, int(request.GET.get("after", "0")))
    except (TypeError, ValueError):
        after = 0
    new_messages = list(
        _messages_queryset(community).filter(pk__gt=after).order_by("created", "id")[:200]
    )
    liked_ids = _liked_ids(request.user, community)
    payloads = [
        _message_payload(msg, request, course, is_creator, liked_ids)
        for msg in new_messages
    ]
    return JsonResponse(
        {
            "ok": True,
            "messages": payloads,
            "last_id": payloads[-1]["id"] if payloads else after,
        }
    )


@login_required
@require_POST
def message_toggle_like(request, course_slug, message_id):
    access = _access(request, course_slug)
    if access is None:
        return _denied_or_json(request, course_slug)
    course, community, _is_creator = access
    message = get_object_or_404(Message, community=community, pk=message_id)
    if message.likes.filter(pk=request.user.pk).exists():
        message.likes.remove(request.user)
        liked = False
    else:
        message.likes.add(request.user)
        liked = True
    count = message.likes.count()
    if _wants_json(request):
        return JsonResponse({"ok": True, "liked": liked, "count": count})
    return redirect(f"{reverse('community:community', args=[course.slug])}#message-{message.pk}")


@login_required
@require_POST
def message_toggle_pin(request, course_slug, message_id):
    access = _access(request, course_slug)
    if access is None:
        return _denied_or_json(request, course_slug)
    course, community, is_creator = access
    if not is_creator:
        if _wants_json(request):
            return JsonResponse(
                {"ok": False, "error": "Only the course creator can pin messages."}, status=403
            )
        return _denied(request, course_slug)
    message = get_object_or_404(Message, community=community, pk=message_id)
    message.is_pinned = not message.is_pinned
    message.save(update_fields=["is_pinned"])
    if _wants_json(request):
        return JsonResponse({"ok": True, "pinned": message.is_pinned})
    return redirect(f"{reverse('community:community', args=[course.slug])}#message-{message.pk}")


@login_required
@require_POST
def message_delete(request, course_slug, message_id):
    access = _access(request, course_slug)
    if access is None:
        return _denied_or_json(request, course_slug)
    course, community, is_creator = access
    message = get_object_or_404(Message, community=community, pk=message_id)
    if message.review:
        if _wants_json(request):
            return JsonResponse(
                {"ok": False, "error": "Review messages are managed from the course page."},
                status=403,
            )
        messages.warning(request, "Review messages are managed from the course page.")
        return redirect(message.get_absolute_url())
    if not (is_creator or message.author_id == request.user.id):
        if _wants_json(request):
            return JsonResponse(
                {"ok": False, "error": "You can only delete your own messages."}, status=403
            )
        return _denied(request, course_slug)
    if message.attachment:
        message.attachment.delete(save=False)
    message.delete()
    if _wants_json(request):
        return JsonResponse({"ok": True, "id": message_id})
    return redirect("community:community", course.slug)


@login_required
@require_GET
def gif_search(request, course_slug):
    access = _access(request, course_slug)
    if access is None:
        return JsonResponse({"ok": False, "error": PERMISSION_DENIED, "results": []}, status=403)
    results, provider = search_gifs(request.GET.get("q", ""))
    return JsonResponse({"ok": True, "results": results, "provider": provider})


# ---------------------------------------------------------------------------
# Legacy forum endpoints — kept so old links/bookmarks keep working.
# ---------------------------------------------------------------------------


@login_required
@require_POST
def post_create(request, course_slug):
    access = _access(request, course_slug)
    if access is None:
        return _denied(request, course_slug)
    course, community, _is_creator = access
    title = (request.POST.get("title") or "").strip()[:200]
    body = (request.POST.get("body") or "").strip()[:4000]
    if not (title or body):
        messages.error(request, "Write a message first.")
        return redirect("community:community", course.slug)
    message = Message.objects.create(
        community=community, author=request.user, title=title, body=body
    )
    try:
        notify_community_message(message)
    except Exception:
        logger.exception("Could not create community notifications for message %s", message.pk)
    return redirect(message.get_absolute_url())


def post_detail(request, course_slug, post_id):
    access = _access(request, course_slug)
    if access is None:
        return _denied(request, course_slug)
    _course, community, _is_creator = access
    post = get_object_or_404(Message, community=community, pk=post_id)
    return redirect(post.get_absolute_url())


def post_toggle_like(request, course_slug, post_id):
    return message_toggle_like(request, course_slug, post_id)


def post_toggle_pin(request, course_slug, post_id):
    return message_toggle_pin(request, course_slug, post_id)


@login_required
@require_POST
def comment_create(request, course_slug, post_id):
    access = _access(request, course_slug)
    if access is None:
        return _denied(request, course_slug)
    course, community, _is_creator = access
    post = get_object_or_404(Message, community=community, pk=post_id)
    body = (request.POST.get("body") or "").strip()[:4000]
    if body:
        reply = Message.objects.create(
            community=community, author=request.user, body=body, reply_to=post
        )
        try:
            notify_community_message(reply)
        except Exception:
            logger.exception("Could not create community notifications for message %s", reply.pk)
        return redirect(reply.get_absolute_url())
    return redirect(post.get_absolute_url())


# ---------------------------------------------------------------------------
# Community groups directory
# ---------------------------------------------------------------------------


@login_required
@require_GET
def community_groups(request):
    """Every community group the signed-in user belongs to, with recent
    activity and unread message counts."""
    latest = Message.objects.filter(community=OuterRef("pk")).order_by("-created", "-id")
    communities = list(
        Community.objects.filter(
            Q(course__creator=request.user)
            | Q(
                course__enrollments__user=request.user,
                course__enrollments__is_active=True,
            )
        )
        .distinct()
        .select_related("course", "course__creator")
        .annotate(
            message_count=Count("messages", distinct=True),
            last_message_at=Max("messages__created"),
            last_message_id=Subquery(latest.values("id")[:1]),
        )
    )

    last_ids = [community.last_message_id for community in communities if community.last_message_id]
    last_messages = {
        message.id: message
        for message in Message.objects.filter(pk__in=last_ids).select_related("author")
    }
    unread_by_community = dict(
        Notification.objects.filter(
            recipient=request.user, is_read=False, community__isnull=False
        )
        .values("community_id")
        .annotate(total=Count("id"))
        .values_list("community_id", "total")
    )

    groups = []
    for community in communities:
        last_message = last_messages.get(community.last_message_id)
        groups.append(
            {
                "community": community,
                "course": community.course,
                "last_message": last_message,
                "preview": message_excerpt(last_message, 110) if last_message else "",
                "sender_name": user_display_name(last_message.author) if last_message else "",
                "last_message_at": community.last_message_at,
                "last_activity": community.last_message_at or community.created,
                "message_count": community.message_count,
                "unread_count": unread_by_community.get(community.id, 0),
            }
        )
    groups.sort(key=lambda group: group["last_activity"], reverse=True)

    return render(
        request,
        "community/groups.html",
        {
            "groups": groups,
            "group_count": len(groups),
            "total_unread": sum(group["unread_count"] for group in groups),
        },
    )
