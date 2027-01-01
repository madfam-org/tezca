"""A retired registry id is never ingested, whatever asks for it."""

from unittest.mock import patch

from apps.parsers.pipeline import IngestionPipeline
from apps.scraper.utils.law_registry import is_retired

RETIRED = {
    "id": "lda",
    "name": "Ley Agraria",
    "short_name": "Ley Agraria",
    "slug": "lda",
    "publication_date": "1992-02-26",
    "url": "https://www.diputados.gob.mx/LeyesBiblio/pdf/LAgra.pdf",
    "status": "retired",
    "duplicate_of": "lagra",
}


def test_is_retired():
    assert is_retired(RETIRED)
    assert not is_retired({**RETIRED, "status": "abrogated"})
    assert not is_retired({"id": "x"})


def test_the_pipeline_refuses_a_retired_id_before_downloading(tmp_path):
    pipeline = IngestionPipeline(data_dir=tmp_path)
    with patch.object(pipeline, "_download_pdf") as download, patch.object(
        pipeline, "db_saver"
    ) as db_saver:
        result = pipeline.ingest_law(RETIRED)
    assert not result.success
    assert result.error == "Retired id: 'lda' is not ingested, use 'lagra'"
    download.assert_not_called()
    db_saver.save_law_version.assert_not_called()


def test_a_retired_id_with_no_twin_names_none(tmp_path):
    entry = {k: v for k, v in RETIRED.items() if k != "duplicate_of"}
    result = IngestionPipeline(data_dir=tmp_path).ingest_law(entry)
    assert result.error == "Retired id: 'lda' is not ingested"
