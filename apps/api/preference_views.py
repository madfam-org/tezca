"""User preference CRUD for cross-device sync."""

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import Law, UserPreference


def _get_user_id(request):
    """Extract Janua user ID from the authenticated request."""
    user = getattr(request, "user", None)
    if user and getattr(user, "is_authenticated", False):
        # JanuaUser sets self.id from claims["sub"]
        uid = getattr(user, "id", None)
        if uid:
            return uid
    # Fallback: check auth header claims
    auth = getattr(request, "auth", None)
    if isinstance(auth, dict):
        return auth.get("sub") or auth.get("user_id")
    return None


@api_view(["GET", "PUT"])
def user_preferences(request):
    """
    GET: Return all user preferences.
    PUT: Replace all preferences.
    """
    user_id = _get_user_id(request)
    if not user_id:
        return Response(
            {"error": "Authentication required."}, status=status.HTTP_401_UNAUTHORIZED
        )

    if request.method == "GET":
        pref, _ = UserPreference.objects.get_or_create(janua_user_id=user_id)
        return Response(
            {
                "bookmarks": [b["id"] for b in _joined(pref.bookmarks)],
                "recently_viewed": pref.recently_viewed,
                "preferences": pref.preferences,
                "updated_at": pref.updated_at,
            }
        )

    # PUT
    pref, _ = UserPreference.objects.get_or_create(janua_user_id=user_id)
    data = request.data
    if "bookmarks" in data:
        pref.bookmarks = data["bookmarks"]
    if "recently_viewed" in data:
        pref.recently_viewed = data["recently_viewed"]
    if "preferences" in data:
        pref.preferences = data["preferences"]
    pref.save()
    return Response({"status": "updated"})


MAX_BOOKMARKS = 1000


def _bookmark(entry):
    """A favourite as it is stored, from what a browser or an older row holds.

    Rows written before 2027-01-02 hold only the id of the law.
    """
    if isinstance(entry, str):
        entry = {"id": entry}
    law_id = entry.get("id") if isinstance(entry, dict) else None
    if not isinstance(law_id, str) or not 0 < len(law_id) <= Law.OFFICIAL_ID_MAX_LENGTH:
        return None
    when = entry.get("bookmarkedAt")
    when = parse_datetime(when) if isinstance(when, str) else None
    return {"id": law_id, "bookmarkedAt": when.isoformat() if when else None}


def _joined(*lists):
    """The lists as one, each law once, as the first list has it."""
    laws = {}
    for entry in (e for entries in lists for e in entries or []):
        bookmark = _bookmark(entry)
        if bookmark:
            laws.setdefault(bookmark["id"], bookmark)
    return list(laws.values())


def _bookmarks_response(bookmarks):
    """The ids, and each law with the name it has today."""
    bookmarks = _joined(bookmarks)
    ids = [b["id"] for b in bookmarks]
    names = dict(
        Law.objects.filter(official_id__in=ids).values_list("official_id", "name")
    )
    laws = [{**b, "name": names.get(b["id"])} for b in bookmarks]
    return Response({"bookmarks": ids, "laws": laws})


@api_view(["GET", "PATCH"])
def user_bookmarks(request):
    """The favourite laws of the person signed in.

    GET: the list.
    PATCH: ``{action: 'add'|'remove', law_id}``, or ``{action: 'join', laws:
    [{id, bookmarkedAt}]}`` to add the list a browser kept before signing in.
    """
    user_id = _get_user_id(request)
    if not user_id:
        return Response(
            {"error": "Authentication required."}, status=status.HTTP_401_UNAUTHORIZED
        )

    if request.method == "GET":
        pref = UserPreference.objects.filter(janua_user_id=user_id).first()
        return _bookmarks_response(pref.bookmarks if pref else [])

    action = request.data.get("action")
    law_id = request.data.get("law_id")
    laws = request.data.get("laws")
    if action == "join":
        valid = isinstance(laws, list)
    else:
        valid = action in ("add", "remove") and _bookmark(law_id) is not None
    if not valid:
        return Response(
            {"error": "action ('add'/'remove' and law_id, or 'join' and laws) needed."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    with transaction.atomic():
        UserPreference.objects.get_or_create(janua_user_id=user_id)
        # Two devices may write at once, and neither may lose the other's law.
        pref = UserPreference.objects.select_for_update().get(janua_user_id=user_id)
        bookmarks = _joined(pref.bookmarks)
        if action == "remove":
            bookmarks = [b for b in bookmarks if b["id"] != law_id]
        else:
            now = timezone.now().isoformat()
            new = laws if action == "join" else [{"id": law_id, "bookmarkedAt": now}]
            bookmarks = _joined(bookmarks, new)
        if action != "remove" and len(bookmarks) > MAX_BOOKMARKS:
            return Response(
                {"error": f"At most {MAX_BOOKMARKS} bookmarks."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        pref.bookmarks = bookmarks
        pref.save(update_fields=["bookmarks", "updated_at"])
    return _bookmarks_response(bookmarks)


@api_view(["PATCH"])
def user_recently_viewed(request):
    """Append to recently viewed. Body: { law_id: '...' }"""
    user_id = _get_user_id(request)
    if not user_id:
        return Response(
            {"error": "Authentication required."}, status=status.HTTP_401_UNAUTHORIZED
        )

    law_id = request.data.get("law_id")
    if not law_id:
        return Response(
            {"error": "law_id required."}, status=status.HTTP_400_BAD_REQUEST
        )

    pref, _ = UserPreference.objects.get_or_create(janua_user_id=user_id)
    viewed = list(pref.recently_viewed or [])

    # Remove if exists (to re-add at front)
    viewed = [v for v in viewed if v != law_id]
    viewed.insert(0, law_id)
    viewed = viewed[:50]  # Cap at 50 entries

    pref.recently_viewed = viewed
    pref.save()
    return Response({"recently_viewed": viewed})
