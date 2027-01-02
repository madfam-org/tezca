"""
The subjects that an API key may read (`APIKey.allowed_domains`).

An empty list means every subject. A subject is a domain of `DOMAIN_MAP` or a
category as laws carry it. A law is among a key's subjects when its category, or
one of its domains, is.

Routes that name a law in their address are checked by `KeySubjects`, which is
the default permission. A route with permissions of its own lists it beside them.
Routes that return the text or the list of many laws narrow their query with
`article_filter` or `law_filter`. Counts, names for suggestions and the
inventories carry no text and stay as they are.
"""

from django.db import connection
from django.db.models import Q
from rest_framework.permissions import BasePermission

from .constants import DOMAIN_MAP


def _categories_of(subjects) -> set[str]:
    categories = set()
    for subject in subjects:
        categories.update(DOMAIN_MAP.get(subject, [subject]))
    return categories


def allowed_categories(request) -> set[str] | None:
    """The categories this request may read, or None when it may read them all."""
    subjects = getattr(getattr(request, "user", None), "allowed_domains", None)
    if not subjects or not isinstance(subjects, (list, tuple)):
        return None
    return _categories_of(subjects)


def key_may_read(subjects, category, domains) -> bool:
    """Whether a law with this category and these domains is among `subjects`."""
    if not subjects:
        return True
    allowed = _categories_of(subjects)
    return category in allowed or not allowed.isdisjoint(domains or [])


def article_filter(request) -> dict | None:
    """The search engine's filter for this request, or None when there is none."""
    allowed = allowed_categories(request)
    if allowed is None:
        return None
    return {
        "bool": {
            "should": [
                {"terms": {"category": sorted(allowed)}},
                {"terms": {"domains": sorted(allowed)}},
            ],
            "minimum_should_match": 1,
        }
    }


def laws_in(categories, prefix: str = "") -> Q:
    """The laws of these categories, by category or by any of their domains."""
    found = Q(**{f"{prefix}category__in": categories})
    if connection.vendor == "postgresql":
        for category in categories:
            found |= Q(**{f"{prefix}domains__contains": [category]})
    return found


def law_filter(request, prefix: str = "") -> Q:
    """The database's filter for this request. `prefix` is the path to the law."""
    allowed = allowed_categories(request)
    return Q() if allowed is None else laws_in(sorted(allowed), prefix)


class KeySubjects(BasePermission):
    """Refuses a law outside the subjects of the key that asks for it."""

    def has_permission(self, request, view):
        law_id = getattr(view, "kwargs", {}).get("law_id")
        if not law_id or allowed_categories(request) is None:
            return True

        from .models import Law

        law = (
            Law.objects.filter(official_id=law_id)
            .values_list("category", "domains")
            .first()
        )
        if law is None or key_may_read(request.user.allowed_domains, *law):
            return True  # An unknown law gets its own answer from the view.
        self.message = (
            f"Domain restriction: law '{law_id}' is not in your allowed domains"
        )
        return False
