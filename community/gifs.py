"""GIF picker library.

GIPHY powers live search when ``GIPHY_API_KEY`` is configured in the
environment. Without a key (or if GIPHY is unreachable) the picker falls back
to a bundled pack of locally hosted animated reaction GIFs so the feature
always works.
"""

import logging
from urllib.parse import urlparse

import requests
from django.conf import settings
from django.core.cache import cache
from django.templatetags.static import static

logger = logging.getLogger(__name__)

GIPHY_CACHE_SECONDS = 300
GIPHY_TIMEOUT_SECONDS = 4

# Bundled reaction GIFs (generated stickers) served from /static/img/community-gifs/.
LOCAL_GIFS = [
    {"id": "lol", "title": "LOL", "file": "img/community-gifs/lol.gif", "tags": "lol laugh laughing funny joke haha"},
    {"id": "wow", "title": "Wow!", "file": "img/community-gifs/wow.gif", "tags": "wow surprised shock omg amazed"},
    {"id": "love", "title": "Love", "file": "img/community-gifs/love.gif", "tags": "love heart like valentine"},
    {"id": "fire", "title": "Fire", "file": "img/community-gifs/fire.gif", "tags": "fire hot lit amazing"},
    {"id": "nice", "title": "Nice", "file": "img/community-gifs/nice.gif", "tags": "nice thumbs up good yes okay"},
    {"id": "congrats", "title": "Congrats", "file": "img/community-gifs/congrats.gif", "tags": "congrats congratulations party celebrate well done"},
    {"id": "thanks", "title": "Thanks", "file": "img/community-gifs/thanks.gif", "tags": "thanks thank you please grateful"},
    {"id": "bravo", "title": "Bravo!", "file": "img/community-gifs/bravo.gif", "tags": "bravo clap applause well done"},
    {"id": "think", "title": "Hmmm", "file": "img/community-gifs/think.gif", "tags": "think hmm thinking question unsure"},
    {"id": "go", "title": "Let's go", "file": "img/community-gifs/go.gif", "tags": "go rocket lets go launch excited"},
    {"id": "hi", "title": "Hi there", "file": "img/community-gifs/hi.gif", "tags": "hi hello wave welcome hey"},
    {"id": "strong", "title": "You got this", "file": "img/community-gifs/strong.gif", "tags": "strong power you got this motivate encouragement"},
]


def local_gif_url(gif):
    return static(gif["file"])


def local_gif_results(query=""):
    terms = [t for t in (query or "").lower().split() if t]
    results = []
    for gif in LOCAL_GIFS:
        haystack = f"{gif['title']} {gif['tags']}".lower()
        if terms and not all(term in haystack for term in terms):
            continue
        url = local_gif_url(gif)
        results.append({
            "id": gif["id"],
            "title": gif["title"],
            "url": url,
            "preview": url,
        })
    return results


def is_allowed_gif_url(value):
    """Only bundled GIFs and HTTPS media URLs from GIPHY may be stored."""
    value = (value or "").strip()
    if not value:
        return False
    if value in {local_gif_url(gif) for gif in LOCAL_GIFS}:
        return True
    try:
        parsed = urlparse(value)
    except ValueError:
        return False
    if parsed.scheme != "https":
        return False
    if parsed.username or parsed.password or parsed.port:
        return False
    host = (parsed.hostname or "").lower()
    if not (host == "giphy.com" or host.endswith(".giphy.com")):
        return False
    return parsed.path.lower().endswith((".gif", ".webp"))


def _giphy_search(query):
    """Return GIPHY results, or None when GIPHY is unavailable."""
    api_key = getattr(settings, "GIPHY_API_KEY", "")
    if not api_key:
        return None
    endpoint = "search" if query else "trending"
    cache_key = f"community:giphy:{endpoint}:{query.lower()}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached
    params = {"api_key": api_key, "limit": 24, "rating": "pg", "lang": "en"}
    if query:
        params["q"] = query
    try:
        response = requests.get(
            f"{settings.GIPHY_API_BASE}/{endpoint}",
            params=params,
            timeout=GIPHY_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError):
        logger.warning("GIPHY GIF lookup failed", exc_info=True)
        return None

    results = []
    for item in payload.get("data") or []:
        images = item.get("images") or {}
        full = (
            (images.get("fixed_height") or {}).get("url")
            or (images.get("downsized_medium") or {}).get("url")
            or (images.get("original") or {}).get("url")
            or ""
        )
        small = (images.get("fixed_height_small") or {}).get("url") or full
        if not is_allowed_gif_url(full):
            continue
        results.append({
            "id": item.get("id", ""),
            "title": (item.get("title") or "GIF").strip()[:80],
            "url": full,
            "preview": small if is_allowed_gif_url(small) else full,
        })
    cache.set(cache_key, results, GIPHY_CACHE_SECONDS)
    return results


def search_gifs(query=""):
    """Return (results, provider) where provider is 'giphy' or 'local'."""
    query = (query or "").strip()[:80]
    giphy_results = _giphy_search(query)
    if giphy_results is not None:
        return giphy_results, "giphy"
    return local_gif_results(query), "local"
