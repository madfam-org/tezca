"""Check a law's served articles against its official consolidated text.

Read-only. Writes nothing to the database, Elasticsearch or ``data/``. Lists
the articles the official text has and the corpus does not serve, the articles
whose served text does not match the official one (normalised), and the
substantive ids whose served text is a transitorio, a decree or a fe de
erratas instead of the article.

Usage:
    # Official source: a Chamber of Deputies PDF (or extracted text), local or
    # fetched; served side: Elasticsearch (default), the public API or a dump.
    python manage.py check_source_parity --law-id liva \\
        --source-url https://www.diputados.gob.mx/LeyesBiblio/pdf/LIVA.pdf
    python manage.py check_source_parity --law-id cff --source CFF.pdf \\
        --corpus-api https://api.tezca.mx/api/v1 --articles 17-B,29,29-A
    python manage.py check_source_parity --law-id lgsm --source LGSM.txt \\
        --corpus-json lgsm_articles.json --json

Exit status is 0 unless ``--fail-on-diff`` is given and the report is not
clean. The official text is the one CURRENT on the Chamber's site; when its
«Última Reforma DOF» is not yet in force (LISR between DOF 13-11-2026 and
01-01-2027) the reformed articles are expected to differ, and the report says
so.
"""

import json
import tempfile
from datetime import date
from pathlib import Path

import requests
from django.core.management.base import BaseCommand, CommandError

from apps.parsers.diputados_pdf import (
    extract_last_reform_date,
    join_pages,
    strip_furniture,
)
from apps.parsers.source_parity import MATCH_THRESHOLD, compare, split_official_articles

ES_MAX_DOCS = 10000
API_PAGE_SIZE = 1000
HTTP_TIMEOUT = 60
# The official sites refuse some default library agents; a generic name only.
HTTP_HEADERS = {"User-Agent": "tezca-source-parity-check"}


def official_text_from_pdf(pdf_path):
    """``(text, last_reform)`` the way ``IngestionPipeline`` extracts a PDF."""
    import pdfplumber

    pages = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                pages.append(text)
    last_reform = extract_last_reform_date("\n".join(pages[:2]))
    return strip_furniture(join_pages(pages)), last_reform


def official_text_from_file(path):
    """``(text, last_reform)`` from a PDF or an already-extracted text file."""
    path = Path(path)
    if path.suffix.lower() == ".pdf":
        return official_text_from_pdf(path)
    raw = path.read_text(encoding="utf-8")
    return strip_furniture(raw), extract_last_reform_date(raw)


def served_from_records(records):
    """``{article_id: text}`` of the substantive articles in API-shaped rows."""
    served = {}
    for row in records:
        aid = str(row.get("article_id") or row.get("article") or "")
        if not aid or aid == "full_text":
            continue
        is_transitorio = (
            row.get("kind") == "transitorio"
            or row.get("is_transitorio") is True
            or aid.startswith("T-")
        )
        if is_transitorio or aid in served:
            continue
        served[aid] = row.get("text") or ""
    return served


def served_from_es(law_id):
    """``{article_id: text}`` of the substantive articles Elasticsearch holds."""
    from apps.api.config import INDEX_NAME, es_client

    res = es_client.search(
        index=INDEX_NAME,
        query={"match_phrase": {"law_id": law_id}},
        source=["article", "text", "is_transitorio", "law_id"],
        size=ES_MAX_DOCS,
    )
    rows = [
        hit["_source"]
        for hit in res["hits"]["hits"]
        if hit["_source"].get("law_id") == law_id
    ]
    return served_from_records(rows)


class Command(BaseCommand):
    help = (
        "Read-only: compare a law's served articles with its official text "
        "(missing, mismatched, and transitorio/decree/fe-de-erratas text "
        "under substantive ids)"
    )

    def add_arguments(self, parser):
        parser.add_argument("--law-id", required=True, help="Law official_id")
        source = parser.add_mutually_exclusive_group(required=True)
        source.add_argument("--source", help="Official PDF or extracted .txt")
        source.add_argument(
            "--source-url",
            help="Official PDF URL (downloaded to a temporary directory)",
        )
        corpus = parser.add_mutually_exclusive_group()
        corpus.add_argument(
            "--corpus-api",
            help="Read served articles from this API base URL instead of ES",
        )
        corpus.add_argument(
            "--corpus-json",
            help="Read served articles from a /laws/<id>/articles/ dump",
        )
        parser.add_argument(
            "--articles", help="Comma-separated ids to compare (default: all)"
        )
        parser.add_argument(
            "--threshold",
            type=float,
            default=MATCH_THRESHOLD,
            help=f"Similarity below which an article is a mismatch "
            f"(default {MATCH_THRESHOLD})",
        )
        parser.add_argument("--json", action="store_true", help="Print JSON")
        parser.add_argument(
            "--fail-on-diff",
            action="store_true",
            help="Exit non-zero when anything is missing, mismatched or foreign",
        )

    # -- inputs ----------------------------------------------------------

    def _official(self, options):
        if options["source"]:
            path = Path(options["source"])
            if not path.exists():
                raise CommandError(f"Source not found: {path}")
            return official_text_from_file(path)
        url = options["source_url"]
        try:
            response = requests.get(url, timeout=HTTP_TIMEOUT, headers=HTTP_HEADERS)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise CommandError(f"Could not fetch {url}: {exc}") from exc
        if not response.content.startswith(b"%PDF"):
            raise CommandError(f"{url} did not return a PDF")
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "official.pdf"
            pdf.write_bytes(response.content)
            return official_text_from_pdf(pdf)

    def _served_from_api(self, base, law_id):
        rows, page = [], 1
        while True:
            url = f"{base.rstrip('/')}/laws/{law_id}/articles/"
            try:
                response = requests.get(
                    url,
                    params={"page": page, "page_size": API_PAGE_SIZE},
                    timeout=HTTP_TIMEOUT,
                    headers=HTTP_HEADERS,
                )
                response.raise_for_status()
            except requests.RequestException as exc:
                raise CommandError(f"Could not read {url}: {exc}") from exc
            body = response.json()
            batch = body.get("articles") or []
            rows.extend(batch)
            if not batch or len(rows) >= int(body.get("total") or 0):
                break
            page += 1
        return served_from_records(rows)

    def _served(self, options):
        law_id = options["law_id"]
        if options["corpus_json"]:
            data = json.loads(Path(options["corpus_json"]).read_text("utf-8"))
            rows = data.get("articles", []) if isinstance(data, dict) else data
            return served_from_records(rows), "json"
        if options["corpus_api"]:
            return self._served_from_api(options["corpus_api"], law_id), "api"
        return served_from_es(law_id), "elasticsearch"

    def _version_note(self, law_id, last_reform):
        """Say whether the official text is the one the corpus should serve."""
        try:
            from apps.api.models import Law

            law = Law.objects.filter(official_id=law_id).first()
            if law is None:
                return None
            future = law.versions.filter(valid_from__gt=date.today()).order_by(
                "valid_from"
            )
            version = law.version_in_force()
        except Exception as exc:  # noqa: BLE001 — the DB is optional here
            return f"version check skipped ({exc.__class__.__name__})"
        notes = []
        if version is not None:
            notes.append(
                f"version in force: DOF {version.publication_date} "
                f"(valid_from {version.valid_from})"
            )
        for upcoming in future:
            notes.append(
                f"not yet in force: DOF {upcoming.publication_date} "
                f"from {upcoming.valid_from}"
            )
        if last_reform and version and last_reform > version.publication_date:
            notes.append(
                "the official text is newer than the version in force: "
                "articles that reform changed are expected to differ"
            )
        return "; ".join(notes) or None

    # -- run -------------------------------------------------------------

    def handle(self, *args, **options):
        law_id = options["law_id"]
        text, last_reform = self._official(options)
        official = split_official_articles(text)
        if not official:
            raise CommandError("No article headings found in the official text")
        served, served_from = self._served(options)
        only = (
            [a.strip() for a in options["articles"].split(",") if a.strip()]
            if options["articles"]
            else None
        )
        report = compare(
            law_id, official, served, only=only, threshold=options["threshold"]
        )
        payload = report.as_dict()
        payload["served_from"] = served_from
        payload["official_last_reform"] = (
            last_reform.isoformat() if last_reform else None
        )
        if only:
            payload["not_in_official"] = [a for a in only if a not in official]
        payload["version_note"] = self._version_note(law_id, last_reform)

        if options["json"]:
            self.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            self._print(payload)

        if options["fail_on_diff"] and not report.ok:
            raise CommandError(f"{law_id}: served text differs from the official text")

    def _print(self, p):
        status = self.style.SUCCESS("OK") if p["ok"] else self.style.ERROR("DIFFERS")
        self.stdout.write(
            f"{p['law_id']}: {status} — official {p['official_count']} articles "
            f"(Última Reforma DOF {p['official_last_reform']}), served "
            f"{p['served_count']} from {p['served_from']}, matched {p['matched']}"
        )
        if p.get("version_note"):
            self.stdout.write(f"  {p['version_note']}")
        self.stdout.write(f"  missing ({len(p['missing'])}): {', '.join(p['missing'])}")
        mism = ", ".join(f"{m['article']} ({m['ratio']})" for m in p["mismatched"])
        self.stdout.write(f"  mismatched ({len(p['mismatched'])}): {mism}")
        foreign = ", ".join(f"{f['article']} ({f['kind']})" for f in p["foreign"])
        self.stdout.write(f"  foreign text ({len(p['foreign'])}): {foreign}")
        if p["extra"]:
            self.stdout.write(
                f"  served but not in the official text ({len(p['extra'])}): "
                f"{', '.join(p['extra'])}"
            )
        if p.get("not_in_official"):
            self.stdout.write(
                f"  requested but not in the official text: "
                f"{', '.join(p['not_in_official'])}"
            )
