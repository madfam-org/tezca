"""
Give a text to laws that are in the corpus with a name and no articles.

Reads a zip of ``<law_id>.txt`` files from the documents storage, as
``scripts/scraping/fetch_state_source_text.py`` collects them, and for each law
stores its text, points its version in force at it and indexes it. A document
with numbered articles is stored as XML, one without them as its whole text
(see ``StateLawParser.parse_law``).

It never touches a law that already has a numbered article in the index, nor one
that shows something the new text does not hold, and it leaves out a file that
holds only a title. A law that shows only its transitorios or its clauses
(«PRIMERO», «SEGUNDA») gets the whole document in their place. Nothing is overwritten: the texts go
to keys of their own, and the path a version had before is kept next to them,
so ``--undo`` can put it back.

Dry run by default. ``--apply`` needs ``LOCAL_LEGAL_DATA_OPS=yes``. Run it again
to go on after a stop: a law already loaded is skipped.

Usage:
    python manage.py load_law_texts --archive ops-staging/state-texts.zip
    LOCAL_LEGAL_DATA_OPS=yes python manage.py load_law_texts --archive … --apply
    LOCAL_LEGAL_DATA_OPS=yes python manage.py load_law_texts --archive … --undo --apply
"""

import io
import os
import tempfile
import zipfile
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.api.config import es_client
from apps.api.management.commands import index_laws
from apps.api.models import Law
from apps.api.storage import get_storage_backend
from apps.parsers.raw_text import holds
from apps.parsers.state_parser import StateLawParser

GUARD_VARIABLE = "LOCAL_LEGAL_DATA_OPS"
KEY_PREFIX = "state_laws/full_text/"
PATH_PREFIX = f"data/{KEY_PREFIX}"
PROGRESS_EVERY = 250


class Command(BaseCommand):
    help = "Load the text of laws that have a name and no articles"

    def add_arguments(self, parser):
        parser.add_argument(
            "--archive", required=True, help="Storage key of a zip of <law_id>.txt"
        )
        parser.add_argument("--law-id", help="Only this law of the archive")
        parser.add_argument("--limit", type=int, help="Stop after this many laws")
        parser.add_argument(
            "--undo", action="store_true", help="Put back what the laws had before"
        )
        parser.add_argument(
            "--replace-articles",
            action="store_true",
            help="Also laws with numbered articles, in place of what they show. "
            "For an archive of laws somebody has compared, never for all",
        )
        parser.add_argument("--apply", action="store_true", help="Write (default: no)")

    def handle(self, *args, **options):
        if options["apply"] and os.environ.get(GUARD_VARIABLE) != "yes":
            raise CommandError(f"--apply needs {GUARD_VARIABLE}=yes")
        self.storage = get_storage_backend()
        self.indexer = index_laws.Command(stdout=self.stdout, stderr=self.stderr)
        self.apply = options["apply"]
        self.replace_articles = options["replace_articles"]
        step = self._undo if options["undo"] else self._load

        counts = Counter()
        with zipfile.ZipFile(io.BytesIO(self._read(options["archive"]))) as archive:
            names = {
                Path(name).stem: name
                for name in archive.namelist()
                if name.endswith(".txt")
            }
            law_ids = sorted(names)
            if options["law_id"]:
                law_ids = [i for i in law_ids if i == options["law_id"]]
            if not law_ids:
                raise CommandError("The archive has no text for that")
            for done, law_id in enumerate(law_ids[: options["limit"]], 1):
                try:
                    text = archive.read(names[law_id]).decode("utf-8")
                    outcome, detail = step(law_id, text)
                except Exception as error:  # noqa: BLE001 - one law, not the run
                    outcome, detail = "failed", str(error)
                counts[outcome] += 1
                if detail:
                    self.stdout.write(f"{law_id}: {outcome}: {detail}")
                if done % PROGRESS_EVERY == 0:
                    self.stdout.write(f"  {done}/{len(law_ids)} {dict(counts)}")

        for outcome, count in sorted(counts.items()):
            self.stdout.write(f"{count:>7} {outcome}")
        if not self.apply:
            self.stdout.write("Dry run: nothing was written.")
        if counts["failed"]:
            raise CommandError(f"{counts['failed']} laws failed; run it again")

    def _read(self, key):
        try:
            return self.storage.get(key)
        except Exception as error:
            raise CommandError(f"Cannot read {key} from storage: {error}") from error

    def _load(self, law_id, text):
        """``(outcome, detail)`` of one law. A detail is printed."""
        law = Law.objects.filter(official_id=law_id).first()
        version = law.version_in_force() if law else None
        if version is None:
            return "not in the database", "no law or no version"
        if (version.xml_file_path or "").startswith(PATH_PREFIX):
            return "already loaded", None
        if not self.replace_articles and self._has_numbered_articles(law_id):
            return "has articles, left as it is", law.name[:80]
        if not holds(text, self._served(law_id)):
            return "shows another text, left as it is", law.name[:80]

        # The cross-references a parse finds are rows too: roll them back with
        # the rest when this is a dry run, or when the index refuses the law.
        with tempfile.TemporaryDirectory() as tmp, transaction.atomic():
            parsed = self._parse(law, version, text, Path(tmp))
            if not parsed.success:
                return "not a full text", parsed.error
            path = parsed.akn_path or parsed.raw_text_path
            outcome = "with articles" if parsed.akn_path else "whole text"
            if not self.apply:
                transaction.set_rollback(True)
                return outcome, None
            key = f"{KEY_PREFIX}{law_id}{path.suffix}"
            self.storage.put(key, path.read_bytes())
            self.storage.put(
                self._previous_key(law_id), (version.xml_file_path or "").encode()
            )
            self._point_at(version, f"data/{key}")
            if not self.indexer.index_law(law, es_client, prune_stale=True):
                raise RuntimeError("nothing was indexed")
        return outcome, None

    @staticmethod
    def _parse(law, version, text, directory):
        source = directory / "source.txt"
        source.write_text(text, encoding="utf-8")
        with redirect_stdout(io.StringIO()):
            return StateLawParser(base_dir=directory).parse_law(
                {
                    "official_id": law.official_id,
                    "law_name": law.name,
                    "state": law.state or "",
                    "tier": law.tier or "state",
                    "municipality": law.municipality or "",
                    "publication_date": version.publication_date.isoformat(),
                    "text_file": str(source),
                },
                # These laws serve nothing today: in doubt, their whole text.
                only_ordered_articles=True,
            )

    def _undo(self, law_id, _text):
        law = Law.objects.filter(official_id=law_id).first()
        version = law.version_in_force() if law else None
        if not version or not (version.xml_file_path or "").startswith(PATH_PREFIX):
            return "not loaded by this command", None
        previous = self.storage.get(self._previous_key(law_id)).decode()
        if not self.apply:
            return "to put back", None
        with transaction.atomic():
            self._point_at(version, previous)
            es_client.delete_by_query(
                index=index_laws.INDEX_ARTICLES,
                query={"term": {"law_id": law_id}},
                conflicts="proceed",
                refresh=True,
            )
            self.indexer.index_law(law, es_client)
        return "put back", None

    @staticmethod
    def _previous_key(law_id):
        return f"{KEY_PREFIX}{law_id}.previous"

    @staticmethod
    def _point_at(version, path):
        # Saving the version sends no webhook; saving the law would send one
        # «law.updated» for each.
        version.xml_file_path = path
        version.save(update_fields=["xml_file_path", "updated_at"])

    @staticmethod
    def _has_numbered_articles(law_id):
        """An id such as «7» or «27-Bis» that is not a transitorio.

        Asking only for the mark is not enough: the index of February 2026 has
        no ``is_transitorio``, and there «PRIMERO» is one, or a clause.
        """
        return bool(
            es_client.count(
                index=index_laws.INDEX_ARTICLES,
                query={
                    "bool": {
                        "filter": [
                            {"term": {"law_id": law_id}},
                            {"regexp": {"article": "[0-9].*"}},
                        ],
                        "must_not": [{"term": {"is_transitorio": True}}],
                    }
                },
            )["count"]
        )

    @staticmethod
    def _served(law_id):
        """The texts the law shows today."""
        found = es_client.search(
            index=index_laws.INDEX_ARTICLES,
            query={"term": {"law_id": law_id}},
            source=["text"],
            size=10000,
        )
        return [hit["_source"]["text"] for hit in found["hits"]["hits"]]
