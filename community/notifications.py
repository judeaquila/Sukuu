"""Community notification helpers: creation, read tracking and menu context."""

from django.contrib.humanize.templatetags.humanize import naturaltime
from django.db.models import Max
from django.utils import timezone

from courses.models import Enrollment

from .models import Notification
from .utils import message_excerpt


def notify_community_message(message):
    """Alert every other member of a community that a new message was sent.

    Members are active enrollees on the community's course plus the course
    creator. The sender is never notified, and review mirrors are skipped
    because those are handled as course reviews rather than chat activity.
    """
    if message is None or message.review_id:
        return 0
    community = message.community
    course_id = community.course_id
    recipient_ids = set(
        Enrollment.objects.filter(
            course_id=course_id, is_active=True, user__is_active=True
        ).values_list("user_id", flat=True)
    )
    creator_id = community.course.creator_id
    if creator_id:
        recipient_ids.add(creator_id)
    recipient_ids.discard(message.author_id)
    if not recipient_ids:
        return 0

    excerpt = message_excerpt(message, 200)
    Notification.objects.bulk_create(
        [
            Notification(
                recipient_id=recipient_id,
                actor_id=message.author_id,
                kind=Notification.Kind.COMMUNITY_MESSAGE,
                community=community,
                message=message,
                excerpt=excerpt,
            )
            for recipient_id in recipient_ids
        ]
    )
    return len(recipient_ids)


def mark_community_notifications_read(user, community):
    """Mark all of a user's notifications for one community as read."""
    if not user.is_authenticated or community is None:
        return 0
    return Notification.objects.filter(
        recipient=user, community=community, is_read=False
    ).update(is_read=True, read_at=timezone.now())


def _recent_notifications(queryset, limit=8):
    return list(
        queryset.select_related(
            "actor",
            "community",
            "community__course",
            "message",
            "message__community",
            "message__community__course",
        ).order_by("-created", "-id")[:limit]
    )


def notification_menu_context(user, recent_limit=8):
    """Context used by the header bell dropdown and notifications feed."""
    if not user.is_authenticated:
        return {
            "unread_notification_count": 0,
            "recent_notifications": [],
            "latest_notification_id": 0,
        }
    queryset = Notification.objects.filter(recipient=user)
    return {
        "unread_notification_count": queryset.filter(is_read=False).count(),
        "recent_notifications": _recent_notifications(queryset, recent_limit),
        "latest_notification_id": queryset.aggregate(latest=Max("id"))["latest"] or 0,
    }


def notification_feed_items(notifications, limit=6):
    """Small JSON-friendly list used for live toast alerts in the browser."""
    items = []
    for notification in notifications[:limit]:
        slug = ""
        if notification.community_id and notification.community.course_id:
            slug = notification.community.course.slug
        items.append(
            {
                "id": notification.id,
                "actor": notification.actor_display,
                "community": notification.community_name,
                "community_slug": slug,
                "excerpt": notification.excerpt,
                "url": notification.get_absolute_url(),
                "unread": not notification.is_read,
                "created": naturaltime(notification.created),
            }
        )
    return items
