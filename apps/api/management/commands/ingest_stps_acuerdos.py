"""
Load the STPS agreements on training from the DOF, article by article.

The documents are pinned in ``apps/scraper/federal/stps_acuerdos.py``. For each
one the command reads the DOF's own text (SIDOF, then dof.gob.mx), checks it
against the pinned articles and fingerprint, stores its XML and writes one Law
with one LawVersion. If any document fails, nothing is written for any of them.

It does not index: ``index_laws --law-id <id>`` does, in a later job. What a row
or a file held before is kept: the row is printed as a ``loaddata`` fixture and
the file is copied to ``ops-staging/xml-before-<date>/``.

This is a legal-data job. Only ``--dry-run --source-dir`` runs without
``LOCAL_LEGAL_DATA_OPS=yes``; see ``docs/runbooks/stps-training-agreements.md``.

Usage::

    python manage.py ingest_stps_acuerdos --dry-run --source-dir <folder>
    LOCAL_LEGAL_DATA_OPS=yes python manage.py ingest_stps_acuerdos --dry-run
    LOCAL_LEGAL_DATA_OPS=yes python manage.py ingest_stps_acuerdos
"""

import os
import tempfile
from pathlib import Path

from django.core import serializers
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date

from apps.api.models import Law, LawVersion
from apps.api.storage import get_storage_backend
from apps.api.utils.paths import read_data_content
from apps.parsers.dof_acuerdo import build_akn, read_acuerdo
from apps.scraper.federal.jcf_scraper import JcfFetcher
from apps.scraper.federal.stps_acuerdos import STPS_ACUERDOS, STPS_ACUERDOS_BY_ID

GUARD_VARIABLE = "LOCAL_LEGAL_DATA_OPS"


class Command(BaseCommand):
    help = "Load the STPS agreements on training from the DOF, article by article"

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run", action="store_true", help="Read and check; write nothing"
        )
        parser.add_argument(
            "--source-dir",
            help="Read <codigo>.html from this folder instead of the DOF",
        )
        parser.add_argument(
            "--only",
            action="append",
            default=[],
            metavar="LAW_ID",
            choices=sorted(STPS_ACUERDOS_BY_ID),
            help="Only this agreement (repeatable)",
        )

    def handle(self, *args, **options):
        dry_run, source_dir = options["dry_run"], options["source_dir"]
        if os.environ.get(GUARD_VARIABLE) != "yes" and not (dry_run and source_dir):
            raise CommandError(
                f"Refusing to run: set {GUARD_VARIABLE}=yes only for a run the "
                "operator asked for (or use --dry-run with --source-dir)."
            )

        pinned = [
            item
            for item in STPS_ACUERDOS
            if not options["only"] or item.document.official_id in options["only"]
        ]
        ready, failed = [], 0
        for item in pinned:
            document = item.document
            html = self._html(document, source_dir)
            read = read_acuerdo(html) if html else None
            differences = item.differences(read) if read else ["the DOF gave no text"]
            if differences:
                failed += 1
                self.stderr.write(
                    self.style.ERROR(
                        f"{document.official_id}: {'; '.join(differences[:5])}"
                    )
                )
                continue
            xml = build_akn(
                read,
                {
                    "official_id": document.official_id,
                    "publication_date": document.publication_date,
                    "author": "#stps",
                },
            )
            ready.append((item, xml))
            self.stdout.write(
                f"{document.official_id}: {len(read.articles)} articles and "
                f"{len(read.transitory)} transitory, as pinned; {self._held(item, xml)}"
            )
        if failed:
            raise CommandError(f"{failed} agreement(s) failed; nothing was written.")
        if dry_run:
            self.stdout.write("Dry run: nothing was written.")
            return

        # The files first: a version must never point at a file that is not there.
        for item, xml in ready:
            self._store(item, xml)
        with transaction.atomic():
            for item, _xml in ready:
                self._upsert(item)
        self.stdout.write(
            self.style.SUCCESS(
                f"{len(ready)} loaded. Now index each one: index_laws --law-id <id>"
            )
        )

    # ------------------------------------------------------------------

    def _html(self, document, source_dir):
        if source_dir:
            path = Path(source_dir).expanduser() / f"{document.dof_codigo}.html"
            return path.read_text(encoding="utf-8") if path.exists() else None
        with tempfile.TemporaryDirectory() as unused:
            return JcfFetcher(output_dir=unused).fetch_html(document)

    def _held(self, item, xml):
        """What the corpus has of this agreement before the load."""
        law = Law.objects.filter(official_id=item.document.official_id).first()
        row = f"row with {law.versions.count()} version(s)" if law else "no row"
        held = read_data_content(item.xml_path)
        file = "no file" if not held else "same file" if held == xml else "ANOTHER FILE"
        return f"before the load: {row}, {file}"

    def _store(self, item, xml):
        storage = get_storage_backend()
        key = item.xml_path.removeprefix("data/")
        held = read_data_content(item.xml_path)
        if held and held != xml:
            now = timezone.now().strftime("%Y-%m-%d-%H%M%S")
            copy = f"ops-staging/xml-before-{now}/{key.rsplit('/', 1)[-1]}"
            storage.put(copy, held.encode("utf-8"))
            self.stdout.write(f"Kept the previous file as {copy}")
        storage.put(key, xml.encode("utf-8"))
        self.stdout.write(f"Stored {key}")

    def _upsert(self, item):
        document = item.document
        law = Law.objects.filter(official_id=document.official_id).first()
        if law:
            self.stdout.write("Rows before the load, as a loaddata fixture:")
            self.stdout.write(
                serializers.serialize(
                    "json", [law, *law.versions.all()], ensure_ascii=False
                )
            )
        law, _created = Law.objects.update_or_create(
            official_id=document.official_id,
            defaults={
                "name": document.name,
                "short_name": document.short_name,
                "category": document.category,
                "domains": list(document.domains),
                "tier": "federal",
                "law_type": Law.LawType.NON_LEGISLATIVE,
                "source_url": document.dof_url,
                "status": Law.Status.VIGENTE,
            },
        )
        LawVersion.objects.update_or_create(
            law=law,
            publication_date=parse_date(document.publication_date),
            defaults={
                "valid_from": parse_date(document.valid_from),
                "dof_url": document.dof_url,
                "xml_file_path": item.xml_path,
                "change_summary": document.vigencia_note,
            },
        )
