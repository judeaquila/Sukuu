import re

from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe
from django.utils.text import normalize_newlines

from community.utils import chat_day_label

register = template.Library()

_URL_RE = re.compile(r"(https?://[^\s<>\"']+|www\.[^\s<>\"']+)", re.IGNORECASE)


@register.filter
def chat_day(value):
    """Render a message timestamp as Today / Yesterday / short date."""
    return chat_day_label(value)


@register.filter
def is_same_user(user_id, other_id):
    """Template helper: compare two user ids (e.g. message.author_id and user.id)."""
    return user_id == other_id


@register.filter
def chat_text(value):
    """Escape a chat message, linkify http(s)/www URLs and keep line breaks."""
    text = normalize_newlines(value or "")
    parts = []
    position = 0
    for match in _URL_RE.finditer(text):
        start, end = match.span()
        url = match.group(0)
        trailing = ""
        while url and url[-1] in ".,;:!?":
            trailing = url[-1] + trailing
            url = url[:-1]
        while url.endswith(")") and url.count("(") < url.count(")"):
            url = url[:-1] + ""
            trailing = ")" + trailing
        parts.append(escape(text[position:start]))
        if url:
            href = url if url.lower().startswith(("http://", "https://")) else "https://" + url
            parts.append(
                f'<a href="{escape(href)}" target="_blank" rel="noopener noreferrer nofollow" '
                f'class="font-semibold underline decoration-1 underline-offset-2">'
                f"{escape(url)}</a>"
            )
        parts.append(escape(trailing))
        position = end
    parts.append(escape(text[position:]))
    return mark_safe("".join(parts).replace("\n", "<br>"))
