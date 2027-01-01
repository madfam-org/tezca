"""State documents without «Artículo 1» keep their whole text.

10,266 state records served a name and no text: the XML holds headings, numbered
articles and transitorios, so a decree of «Artículo Primero», an agreement or a
plan came out empty.
"""

import pytest

from apps.parsers.akn_generator_v2 import AkomaNtosoGeneratorV2
from apps.parsers.raw_text import (
    OBJECT_NOTE,
    clean_text,
    document_kind,
    is_binary,
    is_title_only,
)
from apps.parsers.state_parser import StateLawParser
from scripts.ingestion import ingest_municipal_from_metadata, parse_state_laws

FILLER = "El Gobernador del Estado, a sus habitantes hace saber lo siguiente. " * 30

DECREE = f"""DECRETO POR EL QUE SE CREA EL INSTITUTO

{FILLER}

ARTÍCULO PRIMERO.- Se crea el Instituto.

ARTÍCULO SEGUNDO.- El Instituto tendrá su domicilio en la capital.

TRANSITORIOS

PRIMERO.- Este Decreto entrará en vigor al día siguiente.
"""

REGULATION = "REGLAMENTO ESCOLAR\n\n" + "\n\n".join(
    f"Artículo {n}.- {'Los alumnos cumplirán este Reglamento. ' * 4}"
    for n in range(1, 13)
)


def articles_of(text):
    result = AkomaNtosoGeneratorV2().parse_structure_v2(text)
    return [e["number"].rstrip(".") for e in result.elements if e["type"] == "article"]


@pytest.fixture
def parse(tmp_path):
    def run(text, **options):
        source = tmp_path / "source.txt"
        source.write_text(text, encoding="utf-8")
        return StateLawParser(base_dir=tmp_path).parse_law(
            {
                "official_id": "17_nl_1",
                "law_name": "Decreto",
                "state": "Morelos",
                "text_file": str(source),
            },
            **options,
        )

    return run


class TestStateParser:
    def test_a_decree_of_ordinal_articles_keeps_its_whole_text(self, parse):
        result = parse(DECREE)

        assert result.success and result.article_count == 0
        assert result.akn_path is None
        assert result.raw_text_path.read_text(encoding="utf-8") == clean_text(DECREE)

    def test_it_is_not_served_as_its_transitorios_alone(self, parse):
        # The parser does find the transitorio: an XML with that and nothing else
        # would be shown as the whole decree.
        found = AkomaNtosoGeneratorV2().parse_structure_v2(DECREE)
        assert found.metadata["transitorios"] and not found.metadata["articles"]

        result = parse(DECREE)

        assert "Se crea el Instituto" in result.raw_text_path.read_text("utf-8")
        assert not list(result.raw_text_path.parents[1].glob("akn/*.xml"))

    def test_numbered_articles_still_become_xml(self, parse):
        result = parse(REGULATION)

        assert result.success and result.article_count == 12
        assert result.akn_path.exists() and result.raw_text_path is None

    def test_word_soft_breaks_separate_articles(self, parse):
        result = parse(REGULATION.replace("\n\n", "\x0b"))

        assert result.article_count == 12

    def test_a_source_with_only_a_title_is_refused(self, parse):
        result = parse("ACUERDO POR EL QUE SE DELEGAN FACULTADES. " * 5)

        assert not result.success and "only the title" in result.error

    @pytest.mark.parametrize("numbers", [(2, 30, 66, 16), (1, 2, 30, 7), (5, 6, 7)])
    def test_articles_a_ruling_quotes_are_not_its_own(self, parse, numbers):
        ruling = f"CONTROVERSIA CONSTITUCIONAL 121/2012\n\n{FILLER}\n\n" + "\n\n".join(
            f"Artículo {n}.- Texto de otra ley, que la sentencia cita." for n in numbers
        )

        result = parse(ruling, only_ordered_articles=True)

        assert result.success and result.akn_path is None
        assert "CONTROVERSIA" in result.raw_text_path.read_text(encoding="utf-8")
        # Laws that have articles today are parsed as before.
        assert parse(ruling).article_count == len(numbers)

    def test_ordered_articles_are_kept(self, parse):
        assert parse(REGULATION, only_ordered_articles=True).article_count == 12


class TestListedTransitorios:
    CONTENTS = "ÍNDICE\n\nCAPÍTULO I\nDISPOSICIONES GENERALES\n\nTRANSITORIOS\n\n"
    CLOSING = "\n\nTRANSITORIOS\n\nPRIMERO.- Entrará en vigor al día siguiente.\n"

    def test_the_line_of_the_contents_does_not_end_the_articles(self):
        text = self.CONTENTS + REGULATION + self.CLOSING

        assert articles_of(text) == [str(n) for n in range(1, 13)]
        found = AkomaNtosoGeneratorV2().parse_structure_v2(text)
        assert found.metadata["transitorios"] == 1

    def test_numbered_transitorios_of_a_decree_are_not_its_articles(self):
        text = (
            f"DECRETO\n\n{FILLER}\n\nTRANSITORIOS\n\n"
            "Artículo 1.- Entrará en vigor mañana.\n\n"
            "TRANSITORIOS DE LA REFORMA\n\nTRANSITORIOS\n\nÚNICO.- Publíquese."
        )

        assert articles_of(text) == []

    def test_a_law_with_reform_transitorios_is_unchanged(self):
        text = REGULATION + self.CLOSING + self.CLOSING

        assert len(articles_of(text)) == 12


class TestRawText:
    def test_clean_text(self):
        assert clean_text("uno\x0bdos\x0ctres\r\ncuatro\x00\x13") == (
            "uno\ndos\ntres\ncuatro"
        )
        assert clean_text('Ver HYPERLINK "http://x.mx/a b"la ley') == "Ver la ley"
        assert clean_text("fin\n\nPágina PAGE 1 de NUMPAGES 9\n") == "fin"
        assert OBJECT_NOTE in clean_text("Resumen\n EMBED Excel.Sheet.8\nTotal")

    def test_table_cells_and_rows_stay_apart(self):
        table = "INMUEBLES\x07100000\x0780000\x07\x07EQUIPO\x0715000\x07\x07"

        assert clean_text(table) == "INMUEBLES | 100000 | 80000\nEQUIPO | 15000"

    def test_document_kind(self):
        kinds = {
            b"%PDF-1.5": "pdf",
            b"\xd0\xcf\x11\xe0\xa1": "doc",
            b"PK\x03\x04..": "docx",
            b"{\\rtf1": "rtf",
            b" <html>": "html",
            b"Ley": "text",
            b"": "empty",
        }
        assert {data: document_kind(data) for data in kinds} == kinds

    def test_is_binary(self):
        assert is_binary("%PDF-1.5\n%âãÏÓ") and is_binary("PK\x03\x04\x14\x00")
        assert not is_binary("LEY DE AGUAS\n\nArtículo Único.- …")

    @pytest.mark.parametrize(
        "text",
        [
            "ACUERDO DEL CONSEJO: PUBLICADO EL 6 DE SEPTIEMBRE DE 2018",
            "SEGUNDO CONVENIO MODIFICATORIO AL CONVENIO 02-CM",
            "ACUERDO.\n\n1. Uno\n\nEl presente ordenamiento puede ser consultado "
            "en la siguiente liga:\n\nhttps://example.org/a.pdf",
        ],
    )
    def test_title_only(self, text):
        assert is_title_only(text)

    @pytest.mark.parametrize(
        "text",
        [
            "ACUERDO\n\nARTÍCULO ÚNICO.- Se delega la facultad.",
            "ACUERDO\n\nÚNICO.- Se delega la facultad.",
            "CONVENIO\n\nPRIMERA. Objeto.",
            "AVISO " * 400,
        ],
    )
    def test_a_short_document_is_not_title_only(self, text):
        assert not is_title_only(text)


class TestMetadata:
    def update(self, law, **result):
        data = {"laws": [law]}
        base = {"official_id": "17_nl_1", "akn_path": None, "raw_text_path": None}
        parse_state_laws._update_metadata(data, {"17_nl_1": 0}, {**base, **result})
        return law

    def test_whole_text_replaces_an_old_empty_xml(self):
        root = parse_state_laws.PROJECT_ROOT
        law = self.update(
            {"text_file": "data/a.doc", "akn_file_path": "data/old.xml"},
            raw_text_path=f"{root}/data/state_laws/morelos/text/17_nl_1.txt",
        )

        assert law == {"text_file": "data/state_laws/morelos/text/17_nl_1.txt"}

    def test_xml_is_recorded_as_before(self):
        law = self.update({"text_file": "data/a.doc"}, akn_path="data/new.xml")

        assert law == {"text_file": "data/a.doc", "akn_file_path": "data/new.xml"}

    def test_a_failed_parse_changes_nothing(self):
        assert self.update({"akn_file_path": "data/old.xml"}) == {
            "akn_file_path": "data/old.xml"
        }

    def test_the_municipal_ingest_stores_the_whole_text_path(
        self, tmp_path, monkeypatch
    ):
        source = tmp_path / "bando.txt"
        source.write_text(DECREE, encoding="utf-8")
        monkeypatch.setattr(
            "apps.parsers.state_parser.StateLawParser",
            lambda *a, **k: StateLawParser(base_dir=tmp_path),
        )

        result = ingest_municipal_from_metadata.parse_single_law(
            {
                "official_id": "mun_x_1",
                "law_name": "Bando",
                "municipality": "x",
                "tier": "municipal",
                "local_path": str(source),
            }
        )

        assert result["success"] and result["akn_path"].endswith("/text/mun_x_1.txt")
