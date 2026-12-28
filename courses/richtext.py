"""Rich-text helpers for creator-authored content (course descriptions, lesson notes).

Creators format text with the CKEditor toolbar, which submits HTML. Everything is
sanitized through an allow-list on save *and* on render, so the templates can
safely output the result. Older plain-text content (with line breaks, "- " bullets
and "1. " numbered points) is converted to the same clean HTML structure.
"""

import html
import re

import nh3

# Formatting the CKEditor toolbar can produce (plus a few harmless aliases).
ALLOWED_TAGS = {
    "p", "br",
    "h2", "h3", "h4",
    "strong", "b", "em", "i", "u", "s",
    "ul", "ol", "li",
    "blockquote", "a", "code", "pre", "hr",
}
ALLOWED_ATTRIBUTES = {
    "a": {"href", "title", "target"},
}
# Tags whose *contents* must be dropped, not just the tag itself.
DROP_CONTENT_TAGS = {"script", "style", "iframe", "object", "embed", "noscript", "template"}
URL_SCHEMES = {"http", "https", "mailto", "tel"}

_HTML_TAG_RE = re.compile(
    r"</?(?:p|br|div|h[1-6]|ul|ol|li|blockquote|strong|em|b|i|u|s|a|code|pre|hr)\b[^>]*>",
    re.I,
)
_BULLET_RE = re.compile(r"^\s*[-*•]\s+(.*)$")
_NUMBER_RE = re.compile(r"^\s*\d+[.)]\s+(.*)$")
_BLANK_CHECK_RE = re.compile(r"<[^>]*>|&nbsp;|\u00a0|\s+")


def looks_like_html(value):
    """True when the text already contains supported block/inline HTML tags."""
    return bool(_HTML_TAG_RE.search(value or ""))


def plain_text_to_html(value):
    """Turn legacy plain text into paragraphs, <br> lines and real lists."""
    text = (value or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return ""

    blocks = []
    paragraph = []
    list_type = None
    list_items = []

    def flush_paragraph():
        nonlocal paragraph
        if paragraph:
            lines = "<br>".join(html.escape(line.strip(), quote=False) for line in paragraph)
            blocks.append(f"<p>{lines}</p>")
            paragraph = []

    def flush_list():
        nonlocal list_type, list_items
        if list_type and list_items:
            items = "".join(
                f"<li>{html.escape(item, quote=False)}</li>" for item in list_items
            )
            blocks.append(f"<{list_type}>{items}</{list_type}>")
        list_type = None
        list_items = []

    for raw_line in text.split("\n"):
        line = raw_line.rstrip()
        if not line.strip():
            flush_paragraph()
            flush_list()
            continue

        bullet = _BULLET_RE.match(line)
        number = _NUMBER_RE.match(line)
        if bullet or number:
            flush_paragraph()
            kind = "ul" if bullet else "ol"
            if list_type != kind:
                flush_list()
                list_type = kind
            list_items.append((bullet or number).group(1).strip())
        elif list_type:
            # A plain line directly under a bullet continues that item.
            list_items[-1] = f"{list_items[-1]} {line.strip()}"
        else:
            paragraph.append(line.strip())

    flush_paragraph()
    flush_list()
    return "\n".join(blocks)


def clean_rich_text(value):
    """Return safe HTML for a rich-text field, or '' when there is nothing to show.

    Plain text is upgraded to HTML first so legacy content and pasted text keep
    their line breaks and simple lists. Disallowed markup is stripped while its
    readable text is kept; scripts/styles and their contents are removed entirely.
    """
    raw = (value or "").strip()
    if not raw:
        return ""
    if not looks_like_html(raw):
        raw = plain_text_to_html(raw)
    cleaned = nh3.clean(
        raw,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        clean_content_tags=DROP_CONTENT_TAGS,
        url_schemes=URL_SCHEMES,
        link_rel="noopener noreferrer nofollow",
        strip_comments=True,
    ).strip()
    if not _BLANK_CHECK_RE.sub("", cleaned):
        return ""
    return cleaned
