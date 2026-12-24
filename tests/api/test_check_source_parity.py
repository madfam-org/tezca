"""check_source_parity: read-only comparison of served articles with the
official text.

The command is fed an extracted official text and an API-shaped dump, the way
an operator runs it against a downloaded Chamber PDF and
``/laws/<id>/articles/``. It must find the defects seen live on 2026-12-11
(letter-suffixed articles missing, a suffix's text under the base id,
transitorio text under substantive ids, a fe de erratas as an article) and
write nothing.
"""

import json
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.api.management.commands.check_source_parity import served_from_records
from apps.api.models import Law, LawVersion

OFFICIAL_TXT = "\n".join(
    [
        "LEY DEL IMPUESTO AL VALOR AGREGADO",
        "CÁMARA DE DIPUTADOS DEL H. CONGRESO DE LA UNIÓN Última Reforma DOF 12-11-2021",
        "Secretaría General",
        "Secretaría de Servicios Parlamentarios",
        "CAPITULO I",
        "Disposiciones Generales",
        "Artículo 1o.- Están obligadas al pago del impuesto al valor agregado "
        "establecido en esta Ley, las personas físicas y las morales.",
        "Artículo 1o.-A.- Están obligados a efectuar la retención del impuesto "
        "que se les traslade, los contribuyentes.",
        "Artículo 1o.-C.- Los contribuyentes que transmitan documentos "
        "pendientes de cobro mediante una enajenación.",
        "Artículo 84.- A quien cometa las infracciones relacionadas con la "
        "obligación de llevar contabilidad.",
        "TRANSITORIOS",
        "Primero. El presente Decreto entrará en vigor el día siguiente.",
    ]
)

# What production served for LIVA on 2026-12-11, reduced.
SERVED = {
    "law_id": "liva",
    "articles": [
        {
            "article_id": "1",
            "kind": "articulo",
            "text": "Primero. El presente Decreto entrará en vigor el día siguiente.",
        },
        {
            "article_id": "1o",
            "kind": "articulo",
            "text": "-C.- Los contribuyentes que transmitan documentos pendientes "
            "de cobro mediante una enajenación.",
        },
        {
            "article_id": "84",
            "kind": "articulo",
            "text": "Dice:\n.......\nArtículo 84.- ...\nDebe decir:\n.......",
        },
        {"article_id": "T-1", "kind": "transitorio", "text": "El presente…"},
    ],
}


@pytest.fixture
def files(tmp_path):
    official = tmp_path / "LIVA.txt"
    official.write_text(OFFICIAL_TXT, encoding="utf-8")
    served = tmp_path / "liva.json"
    served.write_text(json.dumps(SERVED, ensure_ascii=False), encoding="utf-8")
    return official, served


def _run(*args):
    out = StringIO()
    call_command("check_source_parity", *args, stdout=out)
    return out.getvalue()


@pytest.mark.django_db
class TestCommand:
    def test_reports_every_defect_and_writes_nothing(self, files):
        official, served = files
        before = (Law.objects.count(), LawVersion.objects.count())

        payload = json.loads(
            _run(
                "--law-id",
                "liva",
                "--source",
                str(official),
                "--corpus-json",
                str(served),
                "--json",
            )
        )

        assert payload["official_last_reform"] == "2021-11-12"
        assert payload["official_count"] == 4
        assert payload["missing"] == ["1-A", "1-C"]
        assert [m["article"] for m in payload["mismatched"]] == ["1o"]
        foreign = {f["article"]: f["kind"] for f in payload["foreign"]}
        assert foreign == {"84": "fe_de_erratas", "1": "transitorio"}
        assert payload["extra"] == ["1"]
        assert payload["ok"] is False
        assert (Law.objects.count(), LawVersion.objects.count()) == before

    def test_fail_on_diff(self, files):
        official, served = files
        with pytest.raises(CommandError):
            _run(
                "--law-id",
                "liva",
                "--source",
                str(official),
                "--corpus-json",
                str(served),
                "--fail-on-diff",
            )

    def test_clean_corpus_passes(self, files, tmp_path):
        official, _ = files
        clean = tmp_path / "clean.json"
        clean.write_text(
            json.dumps(
                {
                    "articles": [
                        {
                            "article_id": "1o",
                            "text": "Están obligadas al pago del impuesto al valor "
                            "agregado establecido en esta Ley, las personas físicas "
                            "y las morales.",
                        },
                        {
                            "article_id": "1-A",
                            "text": "Están obligados a efectuar la retención del "
                            "impuesto que se les traslade, los contribuyentes.",
                        },
                        {
                            "article_id": "1-C",
                            "text": "Los contribuyentes que transmitan documentos "
                            "pendientes de cobro mediante una enajenación.",
                        },
                        {
                            "article_id": "84",
                            "text": "A quien cometa las infracciones relacionadas "
                            "con la obligación de llevar contabilidad.",
                        },
                    ]
                }
            ),
            encoding="utf-8",
        )
        out = _run(
            "--law-id",
            "liva",
            "--source",
            str(official),
            "--corpus-json",
            str(clean),
            "--fail-on-diff",
        )
        assert "liva: " in out and "matched 4" in out

    def test_only_selected_articles(self, files):
        official, served = files
        payload = json.loads(
            _run(
                "--law-id",
                "liva",
                "--source",
                str(official),
                "--corpus-json",
                str(served),
                "--articles",
                "1-A,99",
                "--json",
            )
        )
        assert payload["missing"] == ["1-A"]
        assert payload["not_in_official"] == ["99"]
        assert payload["extra"] == []

    def test_version_note_when_official_text_is_not_in_force(self, files):
        from datetime import date

        official, served = files
        law = Law.objects.create(official_id="liva", name="LIVA", tier="federal")
        LawVersion.objects.create(
            law=law, publication_date=date(2019, 12, 9), valid_from=date(2020, 1, 1)
        )
        payload = json.loads(
            _run(
                "--law-id",
                "liva",
                "--source",
                str(official),
                "--corpus-json",
                str(served),
                "--json",
            )
        )
        assert "newer than the version in force" in payload["version_note"]

    def test_missing_source_is_an_error(self, tmp_path):
        with pytest.raises(CommandError):
            _run("--law-id", "liva", "--source", str(tmp_path / "nope.pdf"))


def test_served_from_records_skips_transitorios_and_full_text():
    rows = [
        {"article_id": "T-1", "text": "x"},
        {"article": "5", "text": "cinco", "is_transitorio": False},
        {"article": "6", "text": "seis", "is_transitorio": True},
        {"article_id": "full_text", "text": "todo"},
        {"article_id": "7", "kind": "transitorio", "text": "siete"},
        {"article_id": "5", "text": "duplicado"},
    ]
    assert served_from_records(rows) == {"5": "cinco"}
