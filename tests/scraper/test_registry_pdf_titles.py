"""Every registry name is the title printed in the entry's official PDF.

Until 2027-01-01 ``lie`` was named «Ley de la Industria Eléctrica» while its
``LIE.pdf`` is the Ley de Inversión Extranjera, and the public API served that
second law under the first one's name. Nothing compared the two.

The titles are stored (``tests/fixtures/law_registry_pdf_titles.json``), so
nothing is downloaded here. A new entry or a new URL needs its title added to
that file, copied from the first page of the PDF.
"""

import json
import re
import unicodedata
from collections import defaultdict
from datetime import date
from pathlib import Path

import pytest

from apps.scraper.utils.law_registry import LawRegistry

ROOT = Path(__file__).resolve().parents[2]
CHAMBER = "https://www.diputados.gob.mx/LeyesBiblio/"

STORED = json.loads(
    (ROOT / "tests/fixtures/law_registry_pdf_titles.json").read_text(encoding="utf-8")
)
TITLES, GONE = STORED["titles"], set(STORED["gone"])

# The PDF itself leaves a word out; the registry keeps the whole title.
MISPRINTS = {
    # «… DE LA CONSTITUCIÓN POLÍTICA DE LOS ESTADOS UNIDOS», without «MEXICANOS».
    "pdf/LGPISDME.pdf": " mexicanos",
}


def fold(text: str) -> str:
    """Letters and digits only: no case, accents or punctuation."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    plain = "".join(c for c in decomposed if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain).split())


def title_faults(entries, titles=TITLES, gone=GONE):
    """One line per entry whose name is not its PDF's title."""
    faults = []
    for entry in entries:
        path = entry["url"].removeprefix(CHAMBER)
        if path in gone:
            continue
        if path not in titles:
            faults.append(f"{entry['id']}: no stored title for {entry['url']}")
            continue
        printed = fold(titles[path]) + MISPRINTS.get(path, "")
        if fold(entry["name"]) != printed:
            faults.append(
                f"{entry['id']}: named «{entry['name']}», "
                f"but {path} is «{titles[path]}»"
            )
    return faults


@pytest.fixture(scope="module")
def laws():
    return LawRegistry(ROOT / "data" / "law_registry.json").all()


def test_every_name_is_the_title_printed_in_its_pdf(laws):
    from_chamber = [law for law in laws if law["url"].startswith(CHAMBER)]
    assert len(from_chamber) > 300
    faults = title_faults(from_chamber)
    assert not faults, "\n".join(faults)


def test_every_other_source_is_a_dof_notice(laws):
    """The title check covers the Chamber's PDFs; nothing else may slip past it."""
    others = [law["url"] for law in laws if not law["url"].startswith(CHAMBER)]
    assert all(
        url.startswith("https://dof.gob.mx/nota_detalle.php?codigo=") for url in others
    ), others


@pytest.mark.parametrize(
    "law_id, wrong_name, file",
    [
        ("lie", "Ley de la Industria Eléctrica", "pdf/LIE.pdf"),
        (
            "lacp",
            "Ley de Adquisiciones, Arrendamientos y Servicios del Sector Público",
            "pdf/LACP.pdf",
        ),
        ("lda", "Ley de Desarrollo Agrario", "pdf/LAgra.pdf"),
        ("lsv", "Ley de la Silla (Reforma LFT)", "pdf/LFT.pdf"),
        # An abrogated law over the PDF of the one that replaced it.
        ("lh", "Ley de Hidrocarburos", "pdf/LSH.pdf"),
    ],
)
def test_the_check_finds_the_names_that_were_wrong(law_id, wrong_name, file):
    entry = {"id": law_id, "name": wrong_name, "url": CHAMBER + file}
    (fault,) = title_faults([entry])
    assert fault.startswith(f"{law_id}: named «{wrong_name}»")


def test_an_entry_without_a_stored_title_fails():
    entry = {"id": "x", "name": "Ley X", "url": CHAMBER + "pdf/NEW.pdf"}
    assert title_faults([entry]) == [f"x: no stored title for {entry['url']}"]


def test_one_live_entry_per_pdf(laws):
    """Two ids for one PDF publish the same law twice, one of them unattended."""
    by_url = defaultdict(list)
    for law in laws:
        if law["status"] != "retired":
            by_url[law["url"].lower()].append(law["id"])
    shared = {url: ids for url, ids in by_url.items() if len(ids) > 1}
    assert not shared


def test_retired_entries_name_the_id_that_holds_the_law(laws):
    by_id = {law["id"]: law for law in laws}
    retired = [law for law in laws if law["status"] == "retired"]
    assert retired
    for law in retired:
        assert law["notes"], law["id"]
        if "duplicate_of" not in law:
            continue
        kept = by_id[law["duplicate_of"]]
        assert kept["status"] != "retired", law["id"]
        assert kept["url"] == law["url"], law["id"]
    assert [law["id"] for law in retired if "duplicate_of" not in law] == ["lftaip"]
    assert not [
        law["id"] for law in laws if "duplicate_of" in law and law not in retired
    ]


def test_no_entry_has_the_placeholder_date(laws):
    """The saver skips a law dated 1900-01-01: ``218`` had no text because of it."""
    dates = {law["id"]: date.fromisoformat(law["publication_date"]) for law in laws}
    assert not [law_id for law_id, day in dates.items() if day == date(1900, 1, 1)]


def test_an_abrogated_law_says_since_when(laws):
    for law in laws:
        if law["status"] == "abrogated":
            end = date.fromisoformat(law["abrogation_date"])
            assert end > date.fromisoformat(law["publication_date"]), law["id"]
