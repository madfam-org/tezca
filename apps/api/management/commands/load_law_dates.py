"""
Give their real publication date, and the mark of repealed, to state laws.

Reads from the documents storage the ``manifest.jsonl`` that
``scripts/scraping/fetch_state_source_text.py`` writes: for each law, the date
and the status its page prints in the national catalogue (OJN).

It only touches a law whose one version holds the filler date
(``apps/api/law_dates.py``). The date must be a day between 1824 and today.
«Abrogado» becomes ``abrogada`` when the status is still unknown. «Vigente» is
counted and not stored: the catalogue is not kept up to date, and Tezca would
be asserting that a law is in force.

Dry run by default. ``--apply`` needs ``LOCAL_LEGAL_DATA_OPS=yes``. Run it again
to go on after a stop: a law that has its date is skipped.

Usage:
    python manage.py load_law_dates --manifest ops-staging/state-laws.jsonl
    LOCAL_LEGAL_DATA_OPS=yes python manage.py load_law_dates --manifest … --apply
"""

import json
import os
import re
from collections import Counter
from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from apps.api.config import es_client
from apps.api.law_dates import UNKNOWN_PUBLICATION_DATE
from apps.api.management.commands.index_laws import INDEX_ARTICLES, INDEX_LAWS
from apps.api.models import Law, LawVersion
from apps.api.storage import get_storage_backend

GUARD_VARIABLE = "LOCAL_LEGAL_DATA_OPS"
BATCH = 250
FIRST_YEAR = 1824  # the first state constitutions
MONTHS = (
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre "
    "noviembre diciembre"
).split()
SCRIPT = (
    "def law = params.laws[{key}]; "
    "if (law.date != null) ctx._source.publication_date = law.date; "
    "if (law.status != null) ctx._source.status = law.status"
)


def parse_source_date(text):
    """«24 de Enero de 1960» as a date; None for «00 de de 0000» and the like."""
    match = re.fullmatch(r"(\d{1,2}) de (\w+) de (\d{4})", (text or "").strip().lower())
    if not match or match[2] not in MONTHS:
        return None
    try:
        day = date(int(match[3]), MONTHS.index(match[2]) + 1, int(match[1]))
    except ValueError:
        return None
    return day if FIRST_YEAR <= day.year and day <= timezone.localdate() else None


class Command(BaseCommand):
    help = "Load the real publication date and the repealed status of state laws"

    def add_arguments(self, parser):
        parser.add_argument(
            "--manifest",
            action="append",
            required=True,
            help="Storage key of a manifest.jsonl; may be repeated",
        )
        parser.add_argument("--limit", type=int, help="Only this many laws")
        parser.add_argument("--apply", action="store_true", help="Write the changes")

    def handle(self, *args, **options):
        if options["apply"] and os.environ.get(GUARD_VARIABLE) != "yes":
            raise CommandError(f"--apply needs {GUARD_VARIABLE}=yes")
        storage = get_storage_backend()
        records = {}
        for key in options["manifest"]:
            for line in storage.get(key).decode("utf-8").splitlines():
                record = json.loads(line)
                records[record["id"]] = record
        law_ids = sorted(records)[: options["limit"]]
        self.totals = Counter()
        for start in range(0, len(law_ids), BATCH):
            batch = law_ids[start : start + BATCH]
            self._load([records[law_id] for law_id in batch], options["apply"])
            self.stdout.write(f"{start + len(batch)}/{len(law_ids)}")
        for outcome, count in self.totals.most_common():
            self.stdout.write(f"{count:>7} {outcome}")
        if not options["apply"]:
            self.stdout.write("Dry run: nothing was written")

    def _load(self, records, apply):
        ids = [record["id"] for record in records]
        versions = {
            version.law.official_id: version
            for version in LawVersion.objects.filter(
                law__in=Law.objects.annotate(n=Count("versions")).filter(
                    official_id__in=ids, n=1
                ),
                publication_date=UNKNOWN_PUBLICATION_DATE,
            ).select_related("law")
        }
        changes, dated, repealed = {}, [], []
        for record in records:
            version = versions.get(record["id"])
            if version is None:
                self.totals["left as it is: dated, not here, or several versions"] += 1
                continue
            day = parse_source_date(record.get("publication_date"))
            if day:
                version.publication_date = day
                dated.append(version)
            self.totals["with its date" if day else "without a usable date"] += 1
            marked = None
            if record.get("law_status") == "Abrogado":
                if version.law.status == Law.Status.UNKNOWN:
                    marked = Law.Status.ABROGADA.value
                    version.law.status = marked
                    repealed.append(version.law)
                    self.totals["marked as repealed"] += 1
            else:
                self.totals["status not stored"] += 1
            if day or marked:
                changes[record["id"]] = {
                    "date": day.isoformat() if day else None,
                    "status": marked,
                }
        if not apply or not changes:
            return
        # The index first: if it refuses, the rows still hold the filler and
        # the next run does the batch again. No save(): it would send one
        # webhook for each law.
        self._update_index(INDEX_ARTICLES, "ctx._source.law_id", "law_id", changes)
        self._update_index(INDEX_LAWS, "ctx._id", "_id", changes)
        with transaction.atomic():
            LawVersion.objects.bulk_update(dated, ["publication_date"])
            Law.objects.bulk_update(repealed, ["status"])

    @staticmethod
    def _update_index(index, key, field, changes):
        result = es_client.options(request_timeout=300).update_by_query(
            index=index,
            query={"terms": {field: list(changes)}},
            script={"source": SCRIPT.format(key=key), "params": {"laws": changes}},
            refresh=True,
        )
        if result["failures"]:
            raise CommandError(f"{index} refused: {result['failures'][:3]}")
