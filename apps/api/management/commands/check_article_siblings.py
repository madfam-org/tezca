"""Find laws whose article numbers show a sibling's text (76 showing 76 BIS 1).

Read-only. Writes nothing to the database, Elasticsearch or ``data/``. For each
law it reports the suffixed articles (Bis, Ter, 27-A…) the index does not have,
the numbers that answer with the text of a sibling or of a transitorio, and
whether the index was last written before the transitorio ids of August 2026.

Two sources for what a law SHOULD serve:

* default — the stored XML of the version in force, read by today's indexer.
  Needs no official text, so it covers every tier. A fault here means the index
  is older than the code: ``index_laws`` alone repairs it.
* ``--official-dir`` — the official documents, ``<law_id>.pdf`` or ``.txt``. A
  fault that only shows here is in the stored XML: the law needs a re-parse.

Usage:
    # In the cluster: index against stored XML
    python manage.py check_article_siblings --law-id lfpc
    python manage.py check_article_siblings --all --tier federal --json
    # Anywhere, with no database or Elasticsearch: official PDFs against
    # dumps of /laws/<id>/articles/ named <law_id>.json
    python manage.py check_article_siblings --all --official-dir pdfs --corpus-dir dumps

A law that should have articles and has none in the index is listed apart, as
not indexed. ``index_laws`` leaves the quarantined ones out on purpose.

Exit status is 0 unless ``--fail-on-fault`` is given and a law has a fault or,
without being quarantined, is not indexed.
"""

import json
from io import StringIO
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.api.management.commands.check_source_parity import (
    official_text_from_file,
    served_from_es,
    served_from_records,
)
from apps.parsers.article_siblings import find_sibling_faults
from apps.parsers.source_parity import split_official_articles


def expected_from_stored_xml(law):
    """``{article_id: text}`` today's indexer would write, or ``None``.

    ``None`` when the law has no stored file, or a raw-text one: those are
    indexed as a single ``full_text`` document and have no article numbers.
    """
    from apps.api.management.commands.index_laws import Command as IndexLaws
    from apps.api.utils.paths import read_data_content

    version = law.version_in_force()
    if not version or not version.xml_file_path:
        return None
    content = read_data_content(version.xml_file_path)
    if not content or "<akomaNtoso" not in content[:1000]:
        return None
    articles = IndexLaws(stderr=StringIO()).extract_articles_from_xml(
        content, law.official_id
    )
    return {a["article_id"]: a["text"] for a in articles if not a["is_transitorio"]}


def _is_quarantined(law):
    """``index_laws`` skips these unless ``--include-quarantined`` is given."""
    from django.conf import settings

    grades = getattr(settings, "QUALITY_QUARANTINE_GRADES", ["D", "F"])
    return law.versions.filter(quality_grade__in=grades).exists()


class Command(BaseCommand):
    help = (
        "Read-only: find laws where an article number shows a sibling's text "
        "(Bis, Ter, 27-A or a transitorio) or whose suffixed articles are missing"
    )

    def add_arguments(self, parser):
        laws = parser.add_mutually_exclusive_group(required=True)
        laws.add_argument("--law-id", action="append", help="Law id (repeatable)")
        laws.add_argument("--all", action="store_true", help="Every law")
        parser.add_argument(
            "--tier", choices=["federal", "state", "municipal"], help="With --all"
        )
        parser.add_argument(
            "--official-dir",
            help="Directory of official documents, <law_id>.pdf or <law_id>.txt",
        )
        parser.add_argument(
            "--corpus-dir",
            help="Directory of /laws/<id>/articles/ dumps, <law_id>.json "
            "(default: Elasticsearch)",
        )
        parser.add_argument("--json", action="store_true", help="Print JSON")
        parser.add_argument(
            "--fail-on-fault",
            action="store_true",
            help="Exit non-zero when a law has a fault",
        )

    # -- inputs ----------------------------------------------------------

    def _law_ids(self, options):
        if options["law_id"]:
            return options["law_id"]
        for key in ("corpus_dir", "official_dir"):
            if options[key]:
                found = {p.stem for p in self._directory(options[key]).iterdir()}
                return sorted(found)
        from apps.api.models import Law

        laws = Law.objects.order_by("official_id")
        if options["tier"]:
            laws = laws.filter(tier=options["tier"])
        return list(laws.values_list("official_id", flat=True))

    @staticmethod
    def _directory(path):
        directory = Path(path)
        if not directory.is_dir():
            raise CommandError(f"Not a directory: {directory}")
        return directory

    def _expected(self, law_id, options):
        """``(articles or None, quarantined)`` for one law."""
        if options["official_dir"]:
            base = self._directory(options["official_dir"])
            for suffix in (".txt", ".pdf"):
                path = base / f"{law_id}{suffix}"
                if path.exists():
                    text, _ = official_text_from_file(path)
                    return split_official_articles(text) or None, False
            return None, False
        from apps.api.models import Law

        law = Law.objects.filter(official_id=law_id).first()
        if law is None:
            return None, False
        return expected_from_stored_xml(law), _is_quarantined(law)

    def _served(self, law_id, options):
        if options["corpus_dir"]:
            path = self._directory(options["corpus_dir"]) / f"{law_id}.json"
            if not path.exists():
                return None
            data = json.loads(path.read_text(encoding="utf-8"))
            return served_from_records(data.get("articles", []))
        return served_from_es(law_id)

    # -- run -------------------------------------------------------------

    def handle(self, *args, **options):
        reports, skipped, not_indexed = [], [], []
        for law_id in self._law_ids(options):
            try:
                expected, quarantined = self._expected(law_id, options)
                served = self._served(law_id, options) if expected else None
            except CommandError:
                raise
            except Exception as exc:  # noqa: BLE001 — one law never stops the run
                self.stderr.write(f"{law_id}: {exc.__class__.__name__}: {exc}")
                skipped.append(law_id)
                continue
            if not expected or served is None:
                skipped.append(law_id)
                continue
            if not served:
                not_indexed.append({"law_id": law_id, "quarantined": quarantined})
                continue
            row = find_sibling_faults(law_id, expected, served).as_dict()
            row["quarantined"] = quarantined
            reports.append(row)

        faulty = [r for r in reports if not r["ok"]]
        summary = {
            "checked": len(reports),
            "skipped": skipped,
            "not_indexed": not_indexed,
            "faulty": len(faulty),
            "with_wrong_numbers": sum(
                bool(r["sibling"] or r["foreign"]) for r in reports
            ),
            "wrong_numbers": sum(len(r["sibling"]) + len(r["foreign"]) for r in faulty),
            "no_suffix_served": sum(r["no_suffix_served"] for r in reports),
            "missing_suffixed": sum(len(r["missing_suffixed"]) for r in faulty),
        }
        if options["json"]:
            self.stdout.write(
                json.dumps(
                    {"summary": summary, "laws": reports}, ensure_ascii=False, indent=2
                )
            )
        else:
            self._print(summary, faulty)
        absent = [law for law in not_indexed if not law["quarantined"]]
        if options["fail_on_fault"] and (faulty or absent):
            raise CommandError(
                f"{len(faulty)} of {len(reports)} laws have a fault; "
                f"{len(absent)} are not indexed"
            )

    def _print(self, summary, faulty):
        for law in summary["not_indexed"]:
            flags = " [quarantined]" if law["quarantined"] else ""
            self.stdout.write(f"{law['law_id']}{flags}: not in the index")
        for r in faulty:
            flags = " [quarantined]" if r["quarantined"] else ""
            self.stdout.write(
                f"{r['law_id']}{flags}: served {r['served_count']}, "
                f"expected {r['expected_count']}"
            )
            shows = [f"{s['article']}→{s['shows']}" for s in r["sibling"]]
            shows += [f"{s['article']}→{s['kind']}" for s in r["foreign"]]
            unknown = [u["article"] for u in r["unknown"]]
            for label, items in (
                ("wrong text", shows),
                ("missing, suffixed", r["missing_suffixed"]),
                ("missing, plain", r["missing_plain"]),
                ("differs, source not identified", unknown),
            ):
                if items:
                    self.stdout.write(f"  {label} ({len(items)}): {', '.join(items)}")
        self.stdout.write(
            f"{summary['faulty']} of {summary['checked']} laws have a fault: "
            f"{summary['with_wrong_numbers']} show another provision's text under "
            f"{summary['wrong_numbers']} numbers; {summary['no_suffix_served']} serve "
            f"none of their suffixed articles ({summary['missing_suffixed']} missing "
            f"in all). Skipped, nothing to compare: {len(summary['skipped'])}."
        )
