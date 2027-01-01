"""A reform published on one date and in force on a later one.

The Chamber of Deputies updates a law's consolidated PDF the day a reform is
published. LISR's reform of DOF 13-11-2026 enters into force on 01-01-2027
(its decree's «Único» transitorio), so from 13-11-2026 to 31-12-2026 the PDF
carries text that is not yet law. Registry entries say so with
``"reforms_in_force": {"<DOF date>": "<in-force date>"}``; then

* ``DatabaseSaver`` starts the new version on the in-force date and closes the
  prior one there (half-open ``[valid_from, valid_to)``);
* ``IngestionPipeline.xml_file_name`` writes the future text beside the
  in-force one instead of over it;
* ``Law.version_in_force`` — what ``index_laws`` and ``spot_check`` use —
  keeps returning the prior version until that day.
"""

from datetime import date

import pytest

from apps.api.models import Law, LawVersion
from apps.ingestion.db_saver import DatabaseSaver
from apps.parsers.diputados_pdf import reform_in_force_date
from apps.parsers.pipeline import IngestionPipeline

LISR = {
    "id": "lisr",
    "name": "Ley del Impuesto Sobre la Renta",
    "short_name": "Ley del ISR",
    "type": "ley",
    "slug": "lisr",
    "publication_date": "2013-12-11",
    "url": "https://www.diputados.gob.mx/LeyesBiblio/pdf/LISR.pdf",
    "status": "active",
    "category": "fiscal",
    "reforms_in_force": {"2026-11-13": "2027-01-01"},
}


class TestReformInForceDate:
    def test_mapped_reform(self):
        assert reform_in_force_date(LISR, date(2026, 11, 13)) == date(2027, 1, 1)

    def test_other_reform_or_no_mapping(self):
        assert reform_in_force_date(LISR, date(2024, 4, 1)) is None
        assert reform_in_force_date({"id": "x"}, date(2026, 11, 13)) is None
        assert reform_in_force_date(LISR, None) is None
        assert reform_in_force_date(None, date(2026, 11, 13)) is None

    def test_malformed_date_is_ignored(self):
        entry = {"reforms_in_force": {"2026-11-13": "01-01-2027"}}
        assert reform_in_force_date(entry, date(2026, 11, 13)) is None


class TestXmlFileName:
    def test_future_text_gets_its_own_file(self):
        meta = {**LISR, "last_reform_date": "2026-11-13"}
        assert (
            IngestionPipeline.xml_file_name(meta, today=date(2026, 12, 11))
            == "mx-fed-lisr-v2-2027-01-01.xml"
        )

    def test_text_in_force_keeps_the_usual_name(self):
        meta = {**LISR, "last_reform_date": "2026-11-13"}
        assert (
            IngestionPipeline.xml_file_name(meta, today=date(2027, 1, 1))
            == "mx-fed-lisr-v2.xml"
        )
        assert IngestionPipeline.xml_file_name({"id": "cff"}) == "mx-fed-cff-v2.xml"


@pytest.mark.django_db
class TestSaveAndSelect:
    def _seed_in_force_version(self):
        law = Law.objects.create(official_id="lisr", name="Ley del ISR", tier="federal")
        return LawVersion.objects.create(
            law=law,
            publication_date=date(2013, 12, 11),
            xml_file_path="data/federal/mx-fed-lisr-v2.xml",
        )

    def test_future_reform_starts_on_its_in_force_date(self):
        prior = self._seed_in_force_version()

        version = DatabaseSaver().save_law_version(
            {**LISR, "last_reform_date": "2026-11-13"},
            "data/federal/mx-fed-lisr-v2-2027-01-01.xml",
            "LISR.pdf",
        )

        assert version.publication_date == date(2026, 11, 13)
        assert version.valid_from == date(2027, 1, 1)
        assert "En vigor a partir del 01-01-2027" in version.change_summary
        prior.refresh_from_db()
        assert prior.valid_to == date(2027, 1, 1)

        law = Law.objects.get(official_id="lisr")
        assert law.version_in_force(on=date(2026, 12, 11)) == prior
        assert law.version_in_force(on=date(2026, 12, 31)) == prior
        assert law.version_in_force(on=date(2027, 1, 1)) == version
        # Without the date the newest row would have been served.
        assert law.versions.first() == version

    def test_reform_without_mapping_is_in_force_from_publication(self):
        self._seed_in_force_version()
        entry = {k: v for k, v in LISR.items() if k != "reforms_in_force"}

        version = DatabaseSaver().save_law_version(
            {**entry, "last_reform_date": "2024-04-01"}, "data/x.xml", "x.pdf"
        )

        assert version.valid_from == date(2024, 4, 1)
        assert (
            Law.objects.get(official_id="lisr").version_in_force(on=date(2026, 12, 11))
            == version
        )

    def test_in_force_date_learnt_after_a_first_ingest_moves_both_ends(self):
        prior = self._seed_in_force_version()
        entry = {k: v for k, v in LISR.items() if k != "reforms_in_force"}
        saver = DatabaseSaver()
        first = saver.save_law_version(
            {**entry, "last_reform_date": "2026-11-13"}, "data/x.xml", "x.pdf"
        )
        prior.refresh_from_db()
        assert first.valid_from == prior.valid_to == date(2026, 11, 13)

        again = saver.save_law_version(
            {**LISR, "last_reform_date": "2026-11-13"}, "data/y.xml", "y.pdf"
        )

        prior.refresh_from_db()
        assert again.pk == first.pk
        assert again.valid_from == date(2027, 1, 1)
        assert prior.valid_to == date(2027, 1, 1)

    def test_no_version_in_force_falls_back_to_newest(self):
        law = Law.objects.create(official_id="nueva", name="Nueva", tier="federal")
        only = LawVersion.objects.create(
            law=law, publication_date=date(2026, 12, 1), valid_from=date(2027, 1, 1)
        )
        assert law.version_in_force(on=date(2026, 12, 11)) == only

    def test_no_versions(self):
        law = Law.objects.create(official_id="vacia", name="Vacía", tier="federal")
        assert law.version_in_force() is None


@pytest.mark.django_db
def test_curated_category_replaces_uncategorized_on_reingest():
    Law.objects.create(
        official_id="liva",
        name="LEY del Impuesto al Valor Agregado \t\t\t\t \t\t\t\tDOF 29/12/1978",
        tier="federal",
        category="uncategorized",
    )
    DatabaseSaver().save_law_version(
        {
            "id": "liva",
            "name": "Ley del Impuesto al Valor Agregado",
            "short_name": "Ley del IVA",
            "publication_date": "1978-12-29",
            "url": "https://www.diputados.gob.mx/LeyesBiblio/pdf/LIVA.pdf",
            "status": "active",
            "category": "fiscal",
            "last_reform_date": "2021-11-12",
        },
        "data/federal/mx-fed-liva-v2.xml",
        "LIVA.pdf",
    )
    law = Law.objects.get(official_id="liva")
    assert (law.name, law.short_name, law.category, law.status) == (
        "Ley del Impuesto al Valor Agregado",
        "Ley del IVA",
        "fiscal",
        "vigente",
    )


@pytest.mark.django_db
def test_curated_category_is_never_overwritten():
    Law.objects.create(official_id="x", name="X", tier="federal", category="labor")
    DatabaseSaver().save_law_version(
        {
            "id": "x",
            "name": "X",
            "publication_date": "2000-01-01",
            "category": "fiscal",
        },
        "data/x.xml",
        "x.pdf",
    )
    assert Law.objects.get(official_id="x").category == "labor"


def test_registry_liva_entry_is_curated():
    import json
    from pathlib import Path

    registry = json.loads(
        (Path(__file__).resolve().parents[2] / "data" / "law_registry.json").read_text(
            encoding="utf-8"
        )
    )
    entries = {e["id"]: e for e in registry["federal_laws"]}
    liva = entries["liva"]
    assert liva["name"] == "Ley del Impuesto al Valor Agregado"
    assert liva["short_name"] == "Ley del IVA"
    assert (liva["category"], liva["tier"], liva["type"]) == ("fiscal", "fiscal", "ley")
    assert "\t" not in liva["name"]
    assert entries["lisr"]["reforms_in_force"] == {"2026-11-13": "2027-01-01"}


def test_registry_reform_dates_are_usable():
    """A date the code cannot read is ignored without an error, and the reform
    is then served from its publication."""
    import json
    from datetime import date
    from pathlib import Path

    from apps.parsers.diputados_pdf import reform_in_force_date

    registry = json.loads(
        (Path(__file__).resolve().parents[2] / "data" / "law_registry.json").read_text(
            encoding="utf-8"
        )
    )
    found = {
        entry["id"]: [
            (published, reform_in_force_date(entry, date.fromisoformat(published)))
            for published in entry["reforms_in_force"]
        ]
        for entry in registry["federal_laws"]
        if "reforms_in_force" in entry
    }
    assert found["lfda"] == [("2026-12-18", date(2027, 6, 16))]
    for law_id, reforms in found.items():
        for published, starts in reforms:
            assert starts and starts > date.fromisoformat(published), law_id
