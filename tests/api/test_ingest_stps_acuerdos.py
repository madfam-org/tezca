"""ingest_stps_acuerdos: pinned text, all or nothing, what was there is kept."""

import json
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.api.management.commands import ingest_stps_acuerdos as command
from apps.api.models import Law, LawVersion
from apps.api.storage import LocalStorageBackend
from apps.api.utils.paths import resolve_data_path
from apps.scraper.federal.jcf_scraper import JcfFetcher
from apps.scraper.federal.stps_acuerdos import STPS_ACUERDOS

pytestmark = pytest.mark.django_db

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "dof"
OF_2013 = "stps-acuerdo-capacitacion-2013"
OF_2026 = "jcf-acuerdo-simplificacion-2026"


@pytest.fixture
def storage(monkeypatch, tmp_path):
    """Storage in a temporary folder, read and written under the same keys."""
    backend = LocalStorageBackend(tmp_path / "data")

    def read(path):
        key = path.removeprefix("data/")
        return backend.get(key).decode("utf-8") if backend.exists(key) else None

    monkeypatch.setattr(command, "get_storage_backend", lambda: backend)
    monkeypatch.setattr(command, "read_data_content", read)
    return backend


@pytest.fixture
def allowed(monkeypatch):
    monkeypatch.setenv(command.GUARD_VARIABLE, "yes")


def _load(*args):
    call_command("ingest_stps_acuerdos", "--source-dir", str(FIXTURES), *args)


@pytest.mark.parametrize("args", [(), ("--dry-run",), ("--source-dir", "anywhere")])
def test_it_refuses_to_read_the_dof_or_write_without_the_guard(monkeypatch, args):
    monkeypatch.delenv(command.GUARD_VARIABLE, raising=False)
    with pytest.raises(CommandError, match=command.GUARD_VARIABLE):
        call_command("ingest_stps_acuerdos", *args)


def test_a_dry_run_over_local_files_writes_nothing(monkeypatch, storage, capsys):
    monkeypatch.delenv(command.GUARD_VARIABLE, raising=False)
    _load("--dry-run")
    assert capsys.readouterr().out.count("as pinned; before the load: no row") == 4
    assert not Law.objects.exists()
    assert storage.list_keys() == []


def test_it_writes_a_dated_row_and_the_text_of_each_agreement(storage, allowed):
    _load()
    for item in STPS_ACUERDOS:
        law = Law.objects.get(official_id=item.document.official_id)
        version = law.versions.get()
        assert (law.status, law.law_type, law.tier, law.domains) == (
            "vigente",
            "non_legislative",
            "federal",
            ["labor"],
        )
        assert str(version.publication_date) == item.document.publication_date
        assert str(version.valid_from) == item.document.valid_from
        assert version.change_summary == item.document.vigencia_note
        assert item.document.dof_codigo in version.dof_url
        assert storage.exists(version.xml_file_path.removeprefix("data/"))


def test_a_second_load_changes_nothing(storage, allowed):
    _load()
    _load()
    assert (Law.objects.count(), LawVersion.objects.count()) == (4, 4)
    assert len(storage.list_keys()) == 4


def test_it_keeps_the_file_and_the_rows_it_replaces(storage, allowed, capsys):
    Law.objects.create(official_id=OF_2013, name="Un nombre anterior")
    storage.put(f"stps/{OF_2013}.xml", b"<anterior/>")
    _load("--only", OF_2013)
    (copy,) = [k for k in storage.list_keys() if k.startswith("ops-staging/")]
    assert storage.get(copy) == b"<anterior/>"
    assert "Un nombre anterior" in capsys.readouterr().out


def test_one_changed_word_stops_the_whole_load(storage, allowed, tmp_path, capsys):
    for page in FIXTURES.glob("*.html"):
        text = page.read_text(encoding="utf-8")
        if page.stem == "5754179":
            assert "120 días hábiles" in text
            text = text.replace("120 días hábiles", "90 días hábiles")
        (tmp_path / page.name).write_text(text, encoding="utf-8")
    with pytest.raises(CommandError, match="nothing was written"):
        call_command("ingest_stps_acuerdos", "--source-dir", str(tmp_path))
    assert "another fingerprint" in capsys.readouterr().err
    assert not Law.objects.exists()
    assert storage.list_keys() == []


def test_the_page_of_another_agreement_is_refused(storage, allowed, tmp_path):
    page = (FIXTURES / "5788734.html").read_text(encoding="utf-8")
    (tmp_path / "5302582.html").write_text(page, encoding="utf-8")
    with pytest.raises(CommandError, match="nothing was written"):
        call_command(
            "ingest_stps_acuerdos", "--source-dir", str(tmp_path), "--only", OF_2013
        )


def test_the_jcf_fetcher_writes_the_same_file(storage, allowed, tmp_path, monkeypatch):
    """Both commands own the 2026 agreement; neither may undo the other."""
    _load("--only", OF_2026)
    page = (FIXTURES / "5788734.html").read_text(encoding="utf-8")
    monkeypatch.setattr(JcfFetcher, "fetch_html", lambda _self, _document: page)
    path = JcfFetcher(output_dir=str(tmp_path / "jcf")).materialize(
        STPS_ACUERDOS[-1].document
    )
    stored = storage.get(f"jcf/{OF_2026}.xml")
    assert path.name == f"{OF_2026}.xml"
    assert path.read_bytes() == stored
    assert resolve_data_path(f"data/jcf/{OF_2026}.xml").read_bytes() == stored


def test_the_registry_has_every_agreement():
    """``remove_law_id`` takes only an id that the registry has: the way back."""
    registry = json.loads(
        resolve_data_path("data/law_registry.json").read_text("utf-8")
    )
    entries = {entry["id"]: entry for entry in registry["federal_laws"]}
    for item in STPS_ACUERDOS:
        entry = entries[item.document.official_id]
        assert entry["name"] == item.document.name
        assert entry["publication_date"] == item.document.publication_date
        assert entry["expected_articles"] == len(item.articles)
        assert entry["category"] in registry["categories"]
