"""The weekly comparison of the registry with the Chamber's index of laws
(scripts/check_registry_index.py).

Fixtures are table rows cut from the two pages fetched on 2027-01-01, as
served except for their line endings:

* ``index_2027-01-01_rows.htm`` — 10 of the 322 rows of index.htm;
* ``abroga_2027-01-01_rows.htm`` — 6 of the 176 rows of abroga.htm. The first
  is a book of abrogated laws, not a law.
"""

import importlib.util
import json
import urllib.error
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
FIXTURES = REPO / "tests" / "fixtures" / "leyesbiblio"
INDEX = FIXTURES / "index_2027-01-01_rows.htm"
ABROGATED = FIXTURES / "abroga_2027-01-01_rows.htm"
LIBRARY = "https://www.diputados.gob.mx/LeyesBiblio/"
TODAY = "2027-01-01"


def _load():
    spec = importlib.util.spec_from_file_location(
        "check_registry_index", REPO / "scripts" / "check_registry_index.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


watch = _load()


@pytest.fixture(scope="module")
def index():
    return watch.parse_rows(INDEX.read_text(encoding="cp1252"))


@pytest.fixture(scope="module")
def abrogated():
    return watch.parse_rows(ABROGATED.read_text(encoding="cp1252"))


def _entries(rows):
    """A registry that agrees with the rows."""
    return [
        {
            "id": Path(row.path).stem.lower(),
            "name": row.title,
            "url": LIBRARY + row.path,
            "publication_date": row.published,
            "status": "abrogated" if row.abrogated is not None else "active",
        }
        for row in rows
    ]


@pytest.fixture
def registry(index):
    return {entry["id"]: entry for entry in _entries(index)}


def _compare(registry, index, abrogated, today=TODAY):
    return watch.compare(list(registry.values()), index, abrogated, today)


class TestRows:
    def test_reads_title_date_and_address(self, index):
        by_path = {row.path: row for row in index}
        assert len(index) == 10
        assert by_path["pdf/LIF_2027.pdf"].title == (
            "LEY de Ingresos de la Federación para el Ejercicio Fiscal de 2027"
        )
        assert by_path["pdf/LIF_2027.pdf"].published == "2026-11-13"
        # The next column holds the date of the last reform.
        assert by_path["pdf/CCF.pdf"].published == "1928-05-26"

    def test_a_title_that_does_not_start_in_capitals(self, index):
        row = next(r for r in index if r.path == "pdf/LFPPCPCIA.pdf")
        assert row.title.startswith("Ley Federal de Protección del Patrimonio")
        assert row.published == "2022-01-17"

    def test_a_range_of_days_takes_the_first(self, index):
        row = next(r for r in index if r.path == "pdf/218.pdf")
        assert (row.title, row.published) == (
            "ORDENANZA General de la Armada",
            "1912-01-01",
        )

    def test_reads_the_abrogation_notes(self, index):
        notes = {r.path: r.abrogated for r in index if r.abrogated is not None}
        assert notes == {
            "pdf/CFPC.pdf": "2027-04-01",
            "pdf/LIF_2026.pdf": "2027-01-01",
            # «Ley Abrogada» alone: the decree's date beside it is not the
            # day the law ends.
            "pdf/LFC.pdf": "",
            "abro/levct/LEVCT_abro.pdf": "",
        }

    def test_the_abrogated_list_skips_what_is_not_a_law(self, abrogated):
        by_path = {row.path: row for row in abrogated}
        assert len(abrogated) == 5
        assert not any(path.startswith("sumario/") for path in by_path)
        # Printed «DOF 14 /01/2008».
        assert by_path["abro/cofipe_2008/COFIPE_abro.pdf"].published == "2008-01-14"

    def test_a_row_it_cannot_read_is_reported(self, registry, index, abrogated):
        """A new law with a date in another form must not go unnoticed."""
        page = (
            "<table><tr><td>1</td><td>LEY de Algo<p>Diario Oficial, mayo de 2027"
            '<td><a href="pdf/LA.pdf">PDF</a></tr></table>'
        )
        (row,) = watch.parse_rows(page)
        assert (row.path, row.published) == ("pdf/LA.pdf", "unreadable")
        differences = _compare(registry, [*index, row], abrogated)
        assert [i["row"] for i in differences["new"]] == [row]


class TestCompare:
    def test_nothing_to_report(self, registry, index, abrogated):
        differences = _compare(registry, index, abrogated)
        assert watch.count(differences) == 0

    def test_a_law_the_registry_lacks(self, registry, index, abrogated):
        del registry["lif_2027"]
        differences = _compare(registry, index, abrogated)
        assert [i["row"].path for i in differences["new"]] == ["pdf/LIF_2027.pdf"]
        assert watch.count(differences) == 1

    def test_an_address_that_moved(self, registry, index, abrogated):
        """One finding with the new address, not «gone» plus «new»."""
        registry["lmeum"].update(
            url=LIBRARY + "pdf/152.pdf",
            name="LEY Monetaria de los Estados Unidos Mexicanos "
            "\t\t\t\t \t\t\t\tDOF 27/07/1931",
        )
        differences = _compare(registry, index, abrogated)
        (gone,) = differences["gone"]
        assert gone["sure"] is True
        assert [r.path for r in gone["now"]] == ["pdf/LMEUM.pdf"]
        assert watch.count(differences) == 1

    def test_an_address_that_moved_to_the_abrogated_list(
        self, registry, index, abrogated
    ):
        registry["linm"] = {
            "id": "88_200521",
            "name": "LEY del Instituto Nacional de las Mujeres",
            "url": LIBRARY + "pdf/88_200521.pdf",
            "publication_date": "2001-01-12",
            "status": "discovered",
        }
        differences = _compare(registry, index, abrogated)
        assert [r.path for r in differences["gone"][0]["now"]] == [
            "abro/linm/LINM_abro.pdf"
        ]
        assert [i["entry"]["id"] for i in differences["abrogated"]] == ["88_200521"]

    def test_a_shared_title_is_not_taken_for_the_same_law(
        self, registry, index, abrogated
    ):
        """The transparency laws of 2015 and 2025 have one title."""
        registry["lgtaip"]["url"] = LIBRARY + "pdf/GONE.pdf"
        registry["lgtaip"]["publication_date"] = "2016-01-01"
        differences = _compare(registry, index, abrogated)
        (gone,) = differences["gone"]
        assert gone["sure"] is False
        assert {r.published for r in gone["now"]} == {"2015-05-04", "2025-03-20"}
        assert [i["row"].path for i in differences["new"]] == ["pdf/LGTAIP.pdf"]

    def test_an_address_found_nowhere(self, registry, index, abrogated):
        registry["x"] = {
            "id": "x",
            "name": "Ley que no existe",
            "url": LIBRARY + "pdf/X.pdf",
            "publication_date": "2020-01-01",
            "status": "active",
        }
        (gone,) = _compare(registry, index, abrogated)["gone"]
        assert gone["now"] == []

    @pytest.mark.parametrize(
        "law_id, since",
        [("lif_2026", "2027-01-01"), ("lfc", None), ("levct_abro", "2026-06-17")],
    )
    def test_abrogated_for_the_chamber(self, registry, index, abrogated, law_id, since):
        registry[law_id]["status"] = "active"
        differences = _compare(registry, index, abrogated)
        (found,) = differences["abrogated"]
        assert (found["entry"]["id"], found["since"] or None) == (law_id, since)

    @pytest.mark.parametrize(
        "today, kind, needs_work",
        [("2027-03-31", "announced", 0), ("2027-04-01", "abrogated", 1)],
    )
    def test_an_abrogation_counts_from_its_day(
        self, registry, index, abrogated, today, kind, needs_work
    ):
        registry["cfpc"]["status"] = "active"
        differences = _compare(registry, index, abrogated, today)
        assert [i["entry"]["id"] for i in differences[kind]] == ["cfpc"]
        assert watch.count(differences) == needs_work

    def test_another_publication_date(self, registry, index, abrogated):
        """The PDF of a new law can take the address of the old one."""
        registry["lgtaip"]["publication_date"] = "2015-05-04"
        (found,) = _compare(registry, index, abrogated)["date"]
        assert found["row"].published == "2025-03-20"

    @pytest.mark.parametrize(
        "entry",
        [
            {"id": "old", "status": "retired", "url": LIBRARY + "pdf/GONE.pdf"},
            {"id": "nom", "status": "active", "url": "https://www.dof.gob.mx/x.pdf"},
            {"id": "reg", "status": "active", "url": LIBRARY + "regley/Reg_X.pdf"},
        ],
        ids=["retired", "not the Chamber's", "a reglamento"],
    )
    def test_what_is_not_compared(self, registry, index, abrogated, entry):
        registry[entry["id"]] = {"name": "X", "publication_date": "2000-01-01", **entry}
        assert watch.count(_compare(registry, index, abrogated)) == 0


class TestReport:
    def test_page_text_cannot_break_the_issue(self, registry, index, abrogated):
        """Titles come from outside: no table break, link, code or mention."""
        row = watch.Row("pdf/X Y.pdf", "LEY | de @alguien [x](y) `z`", "2026-01-02")
        differences = _compare(registry, [*index, row], abrogated)
        report = watch.build_report(differences, 11, 5, TODAY)
        line = next(x for x in report.splitlines() if "alguien" in x)
        assert line.count("|") == 4
        assert "@" not in line and "`" not in line and "[x]" not in line
        assert f"]({LIBRARY}pdf/X%20Y.pdf)" in line

    def test_announced_alone_asks_for_nothing(self, registry, index, abrogated):
        registry["cfpc"]["status"] = "active"
        report = watch.build_report(
            _compare(registry, index, abrogated), len(index), len(abrogated), TODAY
        )
        assert "0 difference(s)" in report
        assert "Announced, nothing to do yet: 1" in report
        assert "Next step" not in report


class TestMain:
    @pytest.fixture
    def run(self, tmp_path, monkeypatch, registry):
        monkeypatch.setattr(watch, "MIN_INDEX_ROWS", 10)
        monkeypatch.setattr(watch, "MIN_ABROGATED_ROWS", 5)
        monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "output"))

        def _run(*args):
            path = tmp_path / "registry.json"
            path.write_text(
                json.dumps({"federal_laws": list(registry.values())}),
                encoding="utf-8",
            )
            return watch.main(
                ["--registry", str(path), "--report", str(tmp_path / "r.md"), *args]
            )

        _run.dir = tmp_path
        return _run

    def test_writes_the_report_and_the_count(self, run, registry):
        del registry["lif_2027"]
        assert run("--index", str(INDEX), "--abrogated", str(ABROGATED)) == 0
        assert (run.dir / "output").read_text() == "difference_count=1\n"
        assert "LIF_2027.pdf" in (run.dir / "r.md").read_text(encoding="utf-8")

    def test_a_cut_page_is_an_error_not_a_hundred_dead_laws(self, run, tmp_path):
        cut = tmp_path / "cut.htm"
        cut.write_bytes(INDEX.read_bytes()[:6000])
        assert run("--index", str(cut), "--abrogated", str(ABROGATED)) == 2
        assert not (run.dir / "output").exists()

    def test_a_site_that_does_not_answer(self, run, monkeypatch):
        calls = []

        def refuse(request, timeout):
            calls.append(request.full_url)
            raise urllib.error.URLError("refused")

        monkeypatch.setattr(watch.urllib.request, "urlopen", refuse)
        monkeypatch.setattr(watch.time, "sleep", lambda seconds: None)
        assert run() == 2
        assert calls == [watch.INDEX_URL] * 3
