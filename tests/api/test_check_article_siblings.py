"""check_article_siblings: read-only search for numbers that show a sibling."""

import json
import sys
from datetime import date
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.api.management import commands
from apps.api.models import Law, LawVersion

OFFICIAL = "\n".join(
    [
        "ARTÍCULO 76.- La Procuraduría promoverá ante la autoridad judicial.",
        "ARTÍCULO 76 BIS.- Las disposiciones del presente Capítulo aplican.",
        "ARTÍCULO 76 BIS 1.- El proveedor que ofrezca bienes por medios electrónicos.",
        "TRANSITORIOS",
        "PRIMERO.- La presente ley entrará en vigor el día siguiente.",
    ]
)
WRONG = [
    {
        "article_id": "76",
        "kind": "articulo",
        "text": "- El proveedor que ofrezca bienes por medios electrónicos.",
    }
]
RIGHT = [
    {
        "article_id": "76",
        "text": "La Procuraduría promoverá ante la autoridad judicial.",
    },
    {
        "article_id": "76-BIS",
        "text": "Las disposiciones del presente Capítulo aplican.",
    },
    {
        "article_id": "76-BIS 1",
        "text": "El proveedor que ofrezca bienes por medios electrónicos.",
    },
    {"article_id": "T-1", "kind": "transitorio", "text": "La presente ley…"},
]
# As the February 2026 parser stored it: three nodes with one number.
LEGACY_XML = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0"><act>'
    "<body>"
    + "".join(
        f'<article id="art-76"><num>Artículo 76</num><paragraph><content>'
        f"<p>{line}</p></content></paragraph></article>"
        for line in OFFICIAL.split("\n")[:3]
    )
    + "</body></act></akomaNtoso>"
)


def _run(*args):
    out = StringIO()
    call_command("check_article_siblings", *args, stdout=out)
    return out.getvalue()


@pytest.fixture
def folders(tmp_path):
    official, corpus = tmp_path / "official", tmp_path / "corpus"
    official.mkdir(), corpus.mkdir()
    for law_id, rows in (("lfpc", WRONG), ("sana", RIGHT)):
        (official / f"{law_id}.txt").write_text(OFFICIAL, encoding="utf-8")
        (corpus / f"{law_id}.json").write_text(
            json.dumps({"articles": rows}, ensure_ascii=False), encoding="utf-8"
        )
    (corpus / "sin-fuente.json").write_text('{"articles": []}', encoding="utf-8")
    return ("--official-dir", str(official), "--corpus-dir", str(corpus))


def test_official_documents_against_dumps_needs_no_database(folders):
    """No ``django_db`` mark: any query would fail the test."""
    payload = json.loads(_run("--all", "--json", *folders))
    assert payload["summary"] == {
        "checked": 2,
        "skipped": ["sin-fuente"],
        "not_indexed": [],
        "faulty": 1,
        "with_wrong_numbers": 1,
        "wrong_numbers": 1,
        "no_suffix_served": 1,
        "missing_suffixed": 2,
    }
    wrong = next(r for r in payload["laws"] if r["law_id"] == "lfpc")
    assert wrong["sibling"] == [{"article": "76", "shows": "76-BIS 1"}]
    assert wrong["missing_suffixed"] == ["76-BIS", "76-BIS 1"]


def test_text_report_and_exit_status(folders):
    report = _run("--law-id", "lfpc", *folders)
    assert "wrong text (1): 76→76-BIS 1" in report
    assert "1 of 1 laws have a fault" in report
    with pytest.raises(CommandError, match="1 of 2 laws"):
        _run("--all", "--fail-on-fault", *folders)
    _run("--law-id", "sana", "--fail-on-fault", *folders)


@pytest.mark.django_db
class TestAgainstStoredXml:
    @pytest.fixture(autouse=True)
    def real_index_laws(self, monkeypatch):
        """``tests/pipeline/test_index_laws.py`` imports ``index_laws`` under a
        mocked Django and leaves that module loaded for the whole run. Import the
        real one here, and put the other back afterwards."""
        name = "apps.api.management.commands.index_laws"
        if name in sys.modules:
            monkeypatch.setattr(commands, "index_laws", sys.modules[name])
            monkeypatch.delitem(sys.modules, name)

    @pytest.fixture
    def law(self, tmp_path):
        xml = tmp_path / "lfpc.xml"
        xml.write_text(LEGACY_XML, encoding="utf-8")
        law = Law.objects.create(official_id="lfpc", name="LFPC", tier="federal")
        LawVersion.objects.create(
            law=law, publication_date=date(1992, 12, 24), xml_file_path=str(xml)
        )
        Law.objects.create(official_id="sin-xml", name="Sin XML", tier="state")
        return law

    def _with_index(self, rows, *args):
        hits = [
            {
                "_source": {
                    "law_id": "lfpc",
                    "article": r["article_id"],
                    "text": r["text"],
                }
            }
            for r in rows
        ]
        with patch("apps.api.config.es_client") as es:
            es.search.return_value = {"hits": {"hits": hits}}
            payload = json.loads(_run("--json", *args))
        # Read-only: nothing but searches reached Elasticsearch.
        assert {call[0] for call in es.method_calls} <= {"search"}
        return payload

    def test_stale_index_is_found_without_an_official_text(self, law):
        before = (Law.objects.count(), LawVersion.objects.count())
        payload = self._with_index(WRONG, "--all")
        assert payload["summary"]["faulty"] == 1
        assert payload["summary"]["skipped"] == ["sin-xml"]
        assert payload["laws"][0]["sibling"] == [{"article": "76", "shows": "76-BIS 1"}]
        assert payload["laws"][0]["quarantined"] is False
        assert (Law.objects.count(), LawVersion.objects.count()) == before

    def test_index_written_by_todays_code_is_clean(self, law):
        payload = self._with_index(RIGHT, "--law-id", "lfpc")
        assert payload["summary"]["faulty"] == 0

    def test_law_without_any_document_is_not_passed_over(self, law):
        payload = self._with_index([], "--all")
        assert payload["summary"]["not_indexed"] == [
            {"law_id": "lfpc", "quarantined": False}
        ]
        with pytest.raises(CommandError, match="1 are not indexed"):
            self._with_index([], "--all", "--fail-on-fault")
        law.versions.update(quality_grade="F")
        self._with_index([], "--all", "--fail-on-fault")

    def test_tier_filter_and_quarantine_flag(self, law):
        law.versions.update(quality_grade="D")
        payload = self._with_index(WRONG, "--all", "--tier", "federal")
        assert payload["summary"]["skipped"] == []
        assert payload["laws"][0]["quarantined"] is True
