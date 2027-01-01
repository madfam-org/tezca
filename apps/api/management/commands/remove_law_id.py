"""
Take one law id out of the corpus: its row, versions, articles and references.

Two cases need it, both decided in ``data/law_registry.json``:

* **A retired id** (``"status": "retired"``) — a second id for a law another
  entry holds. What users and references attached to it moves to the entry
  named in ``duplicate_of``, whose text is the same.
* **An id whose entry now names another law** (``--reset``) — ``lie`` was «Ley
  de la Industria Eléctrica» and is the Ley de Inversión Extranjera. Ingesting
  over the old row would keep the old category, domains and version history, so
  the row goes first and ``dataops.ingest_law`` creates it again. References
  that other laws make to it are unlinked: they meant the law it was named as.
  ``--move-to`` sends them, and what users attached, to the id of that law.

Dry run by default. ``--apply`` needs ``LOCAL_LEGAL_DATA_OPS=yes``. The stored
XML is not touched, and the removed rows are printed as a ``loaddata`` fixture:
with both, the id can be put back. Safe to run again if it stops half way.

Usage:
    python manage.py remove_law_id --law-id lda
    LOCAL_LEGAL_DATA_OPS=yes python manage.py remove_law_id --law-id lda --apply
    python manage.py remove_law_id --law-id lie --reset
    python manage.py remove_law_id --law-id lacp --reset --move-to laassp
"""

import os

from django.core import serializers
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.api.config import es_client
from apps.api.models import (
    Annotation,
    CrossReference,
    Law,
    UserAlert,
    UserPreference,
    WebhookSubscription,
)
from apps.scraper.utils.law_registry import LawRegistry, is_retired

GUARD_VARIABLE = "LOCAL_LEGAL_DATA_OPS"
INDEX_LAWS = "laws"
INDEX_ARTICLES = "articles"


def _id_of(item):
    """Bookmarks and recently viewed laws are ``{"id": …}`` objects or plain ids."""
    return item.get("id") if isinstance(item, dict) else item


def _moved(items, old, new):
    """``items`` with ``old`` replaced by ``new``, which is never listed twice."""
    result, listed = [], any(_id_of(item) == new for item in items)
    for item in items:
        if _id_of(item) != old:
            result.append(item)
        elif not listed:
            listed = True
            result.append({**item, "id": new} if isinstance(item, dict) else new)
    return result


class Command(BaseCommand):
    help = "Remove a retired or wrongly named law id from the database and the index"

    def add_arguments(self, parser):
        parser.add_argument("--law-id", required=True)
        parser.add_argument(
            "--reset",
            action="store_true",
            help="The registry entry is not retired: remove it to ingest it clean",
        )
        parser.add_argument(
            "--move-to", help="With --reset: id of the law the old name meant"
        )
        parser.add_argument("--apply", action="store_true", help="Write (default: no)")

    def handle(self, *args, **options):
        law_id, target = self._resolve(options)
        law = Law.objects.filter(official_id=law_id).first()
        self.stdout.write(f"{law_id}: {law.name if law else 'no row in the database'}")

        targets = CrossReference.objects.filter(target_law_slug=law_id)
        sources = CrossReference.objects.filter(source_law_slug=law_id)
        notes = Annotation.objects.filter(law_id=law_id)
        alerts = UserAlert.objects.filter(law_id=law_id)
        prefs = self._rows_listing(
            UserPreference, ("bookmarks", "recently_viewed"), law_id
        )
        hooks = self._rows_listing(WebhookSubscription, ("law_id_filter",), law_id)

        def report(label, count, fate):
            self.stdout.write(f"  {count:>6} {label}: {fate}")

        moved = f"moved to {target}" if target else "left as they are"
        report("versions", law.versions.count() if law else 0, "deleted")
        report("articles in the index", self._count_articles(law_id), "deleted")
        report("references from this law", sources.count(), "deleted")
        report(
            "references to this law",
            targets.count(),
            f"moved to {target}" if target else "unlinked",
        )
        report("user notes", notes.count(), moved)
        report("user alerts", alerts.count(), moved)
        report("user lists (bookmarks, recently viewed)", len(prefs), moved)
        report("webhook filters", len(hooks), moved)

        if not options["apply"]:
            self.stdout.write("Dry run: nothing was written.")
            return

        if law:
            self.stdout.write("Removed rows, as a loaddata fixture:")
            self.stdout.write(
                serializers.serialize(
                    "json", [law, *law.versions.all()], ensure_ascii=False
                )
            )
        with transaction.atomic():
            sources.delete()
            targets.update(target_law_slug=target)
            if target:
                notes.update(law_id=target)
                alerts.update(law_id=target)
                for row, fields in prefs + hooks:
                    for field in fields:
                        setattr(row, field, _moved(getattr(row, field), law_id, target))
                    row.save(update_fields=list(fields))
            if law:
                law.delete()

        # After the commit: a failure here leaves documents without a row, and
        # running the command again deletes them.
        es_client.delete_by_query(
            index=INDEX_ARTICLES,
            query={"term": {"law_id": law_id}},
            conflicts="proceed",
            refresh=True,
        )
        es_client.options(ignore_status=404).delete(index=INDEX_LAWS, id=law_id)
        left = self._count_articles(law_id)
        if left:
            raise CommandError(f"{left} articles of {law_id} are still in the index")
        self.stdout.write(self.style.SUCCESS(f"{law_id} removed."))

    def _resolve(self, options):
        """``(law_id, id that receives its references or None)``, or refuse."""
        law_id, move_to = options["law_id"].strip(), options["move_to"]
        entry = LawRegistry().get_by_id(law_id)
        if entry is None:
            raise CommandError(f"'{law_id}' is not in data/law_registry.json")
        if is_retired(entry):
            if options["reset"] or move_to:
                raise CommandError(
                    f"'{law_id}' is retired: run it without --reset and --move-to"
                )
            move_to = entry.get("duplicate_of")
        elif not options["reset"]:
            raise CommandError(
                f"'{law_id}' is not retired in data/law_registry.json. "
                "Use --reset to remove it and ingest it again."
            )
        if move_to:
            kept = Law.objects.filter(official_id=move_to).first()
            # The law must not disappear: `28` holds the only text of the Ley de
            # Comercio Exterior until `lce` is ingested and indexed.
            if kept is None or not kept.versions.exists():
                raise CommandError(f"'{move_to}' has no version yet: ingest it first")
            if not self._count_articles(move_to):
                raise CommandError(f"'{move_to}' has no articles in the index yet")
        if options["apply"] and os.environ.get(GUARD_VARIABLE) != "yes":
            raise CommandError(f"--apply needs {GUARD_VARIABLE}=yes")
        return law_id, move_to

    @staticmethod
    def _count_articles(law_id):
        return es_client.count(
            index=INDEX_ARTICLES, query={"term": {"law_id": law_id}}
        )["count"]

    @staticmethod
    def _rows_listing(model, fields, law_id):
        """``(row, fields)`` for each row that lists ``law_id`` in a JSON field."""
        return [
            (row, fields)
            for row in model.objects.iterator()
            if any(
                _id_of(item) == law_id
                for field in fields
                for item in getattr(row, field) or []
            )
        ]
