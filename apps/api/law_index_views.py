"""Every law id in one response, for sitemaps and other full-inventory readers.

``GET /api/v1/law-index/`` answers::

    {"count": 30579,
     "generated_at": "2026-11-27T10:00:00Z",
     "laws": [["cpeum", "2026-11-20T08:15:00Z"], ...]}

Each entry is ``[official_id, updated_at]`` (``updated_at`` in UTC, ``null``
if unset), ordered by ``official_id``. Pairs instead of objects keep the body
small; there is no per-row serializer.

Why it exists: ``/laws/`` pages 200 laws at a time, and an anonymous client
gets 10 requests a minute and 100 an hour (``TieredRateThrottle``), so reading
30,000+ laws through it takes over an hour. The web sitemap reads this
endpoint instead, and keeps the paged read as its fallback
(``apps/web/lib/sitemap-laws.ts``).

Cost and limits:

- the rendered JSON body is kept in the Django cache (Redis in production)
  for ``LAW_INDEX_CACHE_SECONDS``, so a cache hit is one cache read and no
  database or JSON work; a miss is one ``values_list`` query;
- the tier throttle is replaced by ``LawIndexThrottle``: ``LAW_INDEX_RATE``
  per client IP, whoever the caller is. A whole-inventory reader needs one
  call per refresh, not 150, so it neither spends nor is limited by the
  per-tier quotas of the paginated API, and the body (megabytes) cannot be
  pulled in a loop.

``GET /api/v1/law-heads/`` is the same inventory with what a law page's head
needs, for a server that renders 30,000+ law pages::

    {"count": 30579,
     "generated_at": "2026-12-24T10:00:00Z",
     "fields": ["id", "updated_at", "name", "short_name", "tier", "category",
                "state", "status", "source_url"],
     "laws": [["cpeum", "2026-11-20T08:15:00Z", "Constitución Política ...",
               null, "federal", "constitucion", null, "vigente", "https://..."],
              ...]}

Each row follows ``fields``; a reader maps by name, so a field added later
does not break it. ``state`` is the model's own column, not the guess
``/laws/<id>/`` derives from the id.

Why it exists: the web server used to ask ``/laws/<id>/`` once per law page it
rendered, as one anonymous client. At 10 requests a minute almost every such
read answered 429, and the page's title, description, canonical address and
structured data were rendered as «Ley no encontrada» (found 2026-12-24). The
web server now keeps this inventory in memory (``apps/web/lib/law-heads.ts``)
and asks ``/laws/<id>/`` only for an id the inventory does not hold. It shares
``LawIndexThrottle``'s budget and is cached the same way, under its own key.
"""

import json
from datetime import UTC

from django.core.cache import cache
from django.http import HttpResponse
from django.utils import timezone
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework.decorators import api_view, throttle_classes
from rest_framework.throttling import SimpleRateThrottle

from .models import Law
from .tier_throttles import _get_client_ip

LAW_INDEX_CACHE_KEY = "law-index:v1"
LAW_INDEX_CACHE_SECONDS = 60 * 60
LAW_INDEX_RATE = "30/hour"

LAW_HEADS_CACHE_KEY = "law-heads:v1"
#: The response's ``fields``, in row order. Appending is safe for readers;
#: renaming, removing or reordering one needs a new cache key and a reader
#: that already knows the new shape.
LAW_HEAD_FIELDS = (
    "id",
    "updated_at",
    "name",
    "short_name",
    "tier",
    "category",
    "state",
    "status",
    "source_url",
)

_TIMESTAMP = "%Y-%m-%dT%H:%M:%SZ"


class LawIndexThrottle(SimpleRateThrottle):
    """``LAW_INDEX_RATE`` per client IP, authenticated or not."""

    scope = "law_index"
    rate = LAW_INDEX_RATE

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": _get_client_ip(request),
        }


def _stamp(value) -> str | None:
    return value.astimezone(UTC).strftime(_TIMESTAMP) if value else None


def render_law_index() -> bytes:
    """Build the response body from the database (no cache)."""
    rows = (
        Law.objects.order_by("official_id")
        .values_list("official_id", "updated_at")
        .iterator(chunk_size=5000)
    )
    laws = [[official_id, _stamp(updated_at)] for official_id, updated_at in rows]
    body = {
        "count": len(laws),
        "generated_at": _stamp(timezone.now()),
        "laws": laws,
    }
    return json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()


@extend_schema(
    tags=["Laws"],
    summary="Every law id",
    description=(
        "All law ids with their last update time, in one response: "
        '`{"count", "generated_at", "laws": [[official_id, updated_at], ...]}`. '
        f"Cached for {LAW_INDEX_CACHE_SECONDS} s; limited to {LAW_INDEX_RATE} "
        "per client IP instead of the tier limits."
    ),
    responses={200: OpenApiTypes.OBJECT},
)
@api_view(["GET"])
@throttle_classes([LawIndexThrottle])
def law_index(request):
    body = cache.get(LAW_INDEX_CACHE_KEY)
    if body is None:
        body = render_law_index()
        cache.set(LAW_INDEX_CACHE_KEY, body, LAW_INDEX_CACHE_SECONDS)
    response = HttpResponse(body, content_type="application/json")
    response["Cache-Control"] = f"public, max-age={LAW_INDEX_CACHE_SECONDS}"
    return response


def render_law_heads() -> bytes:
    """Build the ``/law-heads/`` body from the database (no cache)."""
    rows = (
        Law.objects.order_by("official_id")
        .values_list(
            "official_id",
            "updated_at",
            "name",
            "short_name",
            "tier",
            "category",
            "state",
            "status",
            "source_url",
        )
        .iterator(chunk_size=5000)
    )
    laws = [
        [official_id, _stamp(updated_at), *(value or None for value in rest)]
        for official_id, updated_at, *rest in rows
    ]
    body = {
        "count": len(laws),
        "generated_at": _stamp(timezone.now()),
        "fields": list(LAW_HEAD_FIELDS),
        "laws": laws,
    }
    return json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()


@extend_schema(
    tags=["Laws"],
    summary="Every law's head",
    description=(
        "All laws with what a page's head needs (name, tier, category, state, "
        "status, source), in one response: "
        '`{"count", "generated_at", "fields": [...], "laws": [[...], ...]}`; '
        "each row follows `fields`. "
        f"Cached for {LAW_INDEX_CACHE_SECONDS} s; shares the law index's limit "
        f"of {LAW_INDEX_RATE} per client IP instead of the tier limits."
    ),
    responses={200: OpenApiTypes.OBJECT},
)
@api_view(["GET"])
@throttle_classes([LawIndexThrottle])
def law_heads(request):
    body = cache.get(LAW_HEADS_CACHE_KEY)
    if body is None:
        body = render_law_heads()
        cache.set(LAW_HEADS_CACHE_KEY, body, LAW_INDEX_CACHE_SECONDS)
    response = HttpResponse(body, content_type="application/json")
    response["Cache-Control"] = f"public, max-age={LAW_INDEX_CACHE_SECONDS}"
    return response
