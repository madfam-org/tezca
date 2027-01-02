"""
The messages a person gets in Tezca about the laws they follow (ruling TZS-5).

Once a day one task reads what the database gained and writes the messages.
Nothing hangs from the save of a law, so no load is slowed or stopped by it.

- One message per person, law and day.
- A person with more than ``ONE_BY_ONE`` changed laws gets one message for all.
- A day with more than ``MASS_LOAD`` laws is a load of ours, not news: it sends
  nothing unless it is asked to.
- That a text was corrected is told only when somebody says so, with
  ``manage.py notify_followers --corrected``: a second load of the same text
  looks the same from here.

While ``LAW_ALERTS_ENABLED`` is off it counts the messages and writes none.
"""

import logging
from collections import defaultdict

from django.conf import settings
from django.utils import timezone, translation
from django.utils.dateformat import format as format_day
from django.utils.text import Truncator

from .constants import law_category_filter, law_category_name, law_state_filter
from .law_dates import known_publication_date
from .models import Law, LawVersion, Notification, UserAlert

logger = logging.getLogger(__name__)

ONE_BY_ONE = 3
MASS_LOAD = 20
ALERTS_PAGE = "/cuenta/alertas"


def _name(law):
    # ``title`` holds 200 characters, and the sentence must fit whole.
    return Truncator(law.name).chars(120)


def _link(law):
    return f"/leyes/{law.official_id}"


def _new_version(version):
    """F1. Without a known date the sentence ends before it."""
    name, day = _name(version.law), known_publication_date(version.publication_date)
    es, en = f"{name}: hay una nueva versión", f"{name}: there is a new version"
    if day:
        with translation.override("es"):
            es += ", publicada el " + format_day(day, r"j \d\e F \d\e Y")
        with translation.override("en"):
            en += ", published on " + format_day(day, "F j, Y")
    return f"{es}.", f"{en}."


def _corrected(law):
    """F2."""
    name = _name(law)
    return (
        f"{name}: corregimos el texto que mostramos. La ley no cambió.",
        f"{name}: we corrected the text we show. The law did not change.",
    )


def _new_law(law, alert):
    """F3."""
    es, en = law_category_name(alert.category) if alert.category else (None, None)
    state = law_state_filter(alert.state) if alert.state else None
    about_es = ", ".join(filter(None, (es, state)))
    about_en = ", ".join(filter(None, (en, state)))
    return (
        Truncator(f"Ley nueva en {about_es}: {_name(law)}").chars(199) + ".",
        Truncator(f"New law in {about_en}: {_name(law)}").chars(199) + ".",
    )


def _several(count):
    """F4."""
    return (
        f"{count} leyes que sigues cambiaron hoy.",
        f"{count} laws you follow changed today.",
    )


def _wants(alert, law):
    """Whether the law is in the subject and the state that the person follows."""
    if not (alert.category or alert.state):
        return False
    subject = law_category_filter(alert.category) if alert.category else None
    if subject and subject != law.category and subject not in (law.domains or []):
        return False
    return not alert.state or law_state_filter(alert.state) == law.state


def _newest_versions(since, until):
    """The versions stored in the period that are the newest of a law we had."""
    stored = LawVersion.objects.filter(
        created_at__gte=since, created_at__lt=until, law__created_at__lt=since
    ).select_related("law")
    newest = {}
    for version in stored.order_by("publication_date"):
        newest[version.law_id] = version
    return [
        version
        for version in newest.values()
        if not version.law.versions.filter(
            publication_date__gt=version.publication_date
        ).exists()
    ]


def _is_mass_load(count, even_if_many):
    if count <= MASS_LOAD or even_if_many:
        return False
    logger.warning("Alerts: %d laws in one go, so nobody is told", count)
    return True


def _write(messages):
    """Store ``(person, link, title, title_en, body)``, and none twice in a day.

    Returns how many, also while the switch is off and nothing is stored.
    """
    told = set(
        Notification.objects.filter(
            created_at__date=timezone.localdate(),
            janua_user_id__in={m[0] for m in messages},
        ).values_list("janua_user_id", "link")
    )
    rows = []
    for person, link, title, title_en, body in messages:
        if (person, link) not in told:
            told.add((person, link))
            rows.append(
                Notification(
                    janua_user_id=person,
                    link=link,
                    title=title,
                    title_en=title_en,
                    body=body,
                )
            )
    if settings.LAW_ALERTS_ENABLED:
        Notification.objects.bulk_create(rows, batch_size=500)
    return len(rows)


def notify_changes(until=None, even_if_many=False):
    """Tell people what changed in what they follow, in the day before ``until``."""
    until = until or timezone.now()
    since = until - timezone.timedelta(days=1)
    gained = Law.objects.filter(created_at__gte=since, created_at__lt=until)
    reformed = LawVersion.objects.filter(
        created_at__gte=since, created_at__lt=until, law__created_at__lt=since
    )
    laws = gained.count() + reformed.values("law_id").distinct().count()
    result = {"enabled": settings.LAW_ALERTS_ENABLED, "laws": laws, "messages": 0}
    if _is_mass_load(laws, even_if_many):
        return {**result, "mass_load": True}

    active = UserAlert.objects.filter(is_active=True)
    versions = {v.law.official_id: v for v in _newest_versions(since, until)}
    changed = defaultdict(set)
    followers = active.filter(
        law_id__in=versions, alert_type__in=("law_updated", "new_version")
    )
    for person, law_id in followers.values_list("janua_user_id", "law_id"):
        changed[person].add(law_id)

    messages = []
    for person, law_ids in changed.items():
        mine = [versions[law_id] for law_id in sorted(law_ids)]
        if len(mine) > ONE_BY_ONE:
            names = " · ".join(_name(v.law) for v in mine)
            messages.append((person, ALERTS_PAGE, *_several(len(mine)), names))
        else:
            for v in mine:
                messages.append((person, _link(v.law), *_new_version(v), ""))

    watching = list(active.filter(alert_type="new_law", law_id=""))
    for law in gained:
        for alert in watching:
            if _wants(alert, law):
                messages.append(
                    (alert.janua_user_id, _link(law), *_new_law(law, alert), "")
                )
    return {**result, "messages": _write(messages)}


def notify_corrections(law_ids, even_if_many=False):
    """Tell the people who follow these laws that the text shown was corrected."""
    laws = {law.official_id: law for law in Law.objects.filter(official_id__in=law_ids)}
    result = {"enabled": settings.LAW_ALERTS_ENABLED, "laws": len(laws), "messages": 0}
    if _is_mass_load(len(laws), even_if_many):
        return {**result, "mass_load": True}
    followers = UserAlert.objects.filter(
        is_active=True, law_id__in=laws, alert_type="law_updated"
    ).values_list("janua_user_id", "law_id")
    messages = [
        (person, _link(laws[law_id]), *_corrected(laws[law_id]), "")
        for person, law_id in followers
    ]
    return {**result, "messages": _write(messages)}
