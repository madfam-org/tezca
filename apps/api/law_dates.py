"""
The publication date of a law, when it is known.

Most state laws and all the municipal ones came without a date, and
``LawVersion.publication_date`` cannot be empty, so the ingest stores
2023-01-01. It is a filler, not a date: on 2027-01-02 it was the date of all the
30,010 state and municipal versions and of no federal one, and the site printed
it as the day a decree of 1960 was published. Nothing that leaves the API may
show it: pass the date through ``known_publication_date``.
"""

from datetime import date, datetime, timezone

from django.db.models import F, Value
from django.db.models.functions import NullIf

UNKNOWN_PUBLICATION_DATE = date(2023, 1, 1)


def known_publication_date(value):
    """``value``, a date or its ISO text, or None when it is the filler."""
    if not value or str(value)[:10] == UNKNOWN_PUBLICATION_DATE.isoformat():
        return None
    return value


def latest_publication_date(law):
    """The date of the newest version of ``law``, or None when it is not known."""
    version = law.versions.order_by("-publication_date").first()
    return known_publication_date(version.publication_date) if version else None


def get_or_create_version(law, publication_date, defaults):
    """The version an ingest writes to, as ``(version, created)``.

    Without a date it is the newest one the law has: a second version dated
    with the filler would pass for newer than the law's real date. And a law
    that only had the filler gets its date, not a second version.
    """
    known = known_publication_date(publication_date)
    if known is None:
        version = law.versions.order_by("-publication_date").first()
        if version:
            return version, False
    else:
        undated = law.versions.filter(publication_date=UNKNOWN_PUBLICATION_DATE)
        if law.versions.count() == 1 and (version := undated.first()):
            version.publication_date = known
            version.save(update_fields=["publication_date", "updated_at"])
            return version, False
    return law.versions.get_or_create(
        publication_date=known or UNKNOWN_PUBLICATION_DATE, defaults=defaults
    )


def laws_by_publication_date(order):
    """``order_by`` of a ``Law`` query, ``asc`` or ``desc``, undated laws last."""
    published = NullIf(F("versions__publication_date"), Value(UNKNOWN_PUBLICATION_DATE))
    return getattr(published, order)(nulls_last=True)


# ── Elasticsearch ────────────────────────────────────────────────────────

#: Filter: only what has a known date. The index still holds the filler.
ONLY_DATED = {
    "bool": {
        "filter": [{"exists": {"field": "publication_date"}}],
        "must_not": [
            {"term": {"publication_date": UNKNOWN_PUBLICATION_DATE.isoformat()}}
        ],
    }
}


def sort_by_publication_date(order):
    """Sort by date, ``asc`` or ``desc``, with the laws without one at the end."""
    filler = datetime.combine(
        UNKNOWN_PUBLICATION_DATE, datetime.min.time(), timezone.utc
    )
    return [
        {
            "_script": {
                "type": "number",
                "order": "asc",
                "script": {
                    "source": (
                        "def d = doc['publication_date']; return d.size() == 0 || "
                        "d.value.toInstant().toEpochMilli() == params.filler ? 1 : 0"
                    ),
                    "params": {"filler": int(filler.timestamp() * 1000)},
                },
            }
        },
        {"publication_date": {"order": order}},
    ]
