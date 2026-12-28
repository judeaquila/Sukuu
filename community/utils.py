from datetime import timedelta

from django.utils import timezone


def user_display_name(user):
    """Best human-friendly name for a user (full name, email, or fallback)."""
    if not user:
        return "Someone"
    return getattr(user, "full_name", "") or getattr(user, "email", "") or "Someone"


def message_excerpt(message, limit=160):
    """A short plain-text preview of a chat message for lists/notifications."""
    if not message:
        return ""
    title = (getattr(message, "title", "") or "").strip()
    body = " ".join((getattr(message, "body", "") or "").split())
    if title and body:
        text = f"{title} — {body}"
    elif title:
        text = title
    elif body:
        text = body
    else:
        kind = getattr(message, "kind", "text")
        if kind == "gif":
            text = "Sent a GIF"
        elif kind == "image":
            text = "Sent a photo"
        elif kind == "video":
            text = "Sent a video"
        elif kind == "audio":
            text = "Sent an audio clip"
        elif kind == "file":
            text = f"Sent a file: {message.attachment_filename}"
        else:
            text = ""
    text = " ".join(text.split())
    if len(text) > limit:
        return text[: limit - 1].rstrip() + "…"
    return text


def chat_day_label(value):
    """Human label for a chat day separator: Today, Yesterday or a short date."""
    if not value:
        return ""
    local = timezone.localtime(value)
    today = timezone.localdate()
    day = local.date()
    if day == today:
        return "Today"
    if day == today - timedelta(days=1):
        return "Yesterday"
    if day.year == today.year:
        return local.strftime("%a %d %b")
    return local.strftime("%d %b %Y")
