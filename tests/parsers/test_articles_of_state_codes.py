"""Articles that state laws lost, or that were indexed as transitorios.

Every case is one of the 25 state records repaired in January 2027, cut short.
"""

import io

import pytest

from apps.parsers.akn_generator_v2 import AkomaNtosoGeneratorV2
from apps.parsers.state_parser import StateLawParser


def served(text, tmp_path):
    """``{article id: text}``, as the index shows the law."""
    # Here and not above: test_index_laws.py loads its own copy under a mock.
    from apps.api.management.commands.index_laws import Command as IndexLaws

    parser = AkomaNtosoGeneratorV2()
    path = tmp_path / "law.xml"
    metadata = parser.create_frbr_metadata(
        law_type="ley", date_str="2023-01-01", slug="x", title="Ley"
    )
    parser.generate_xml(text, metadata, path)
    command = IndexLaws()
    command.stderr = io.StringIO()
    found = command.extract_articles_from_xml(path.read_text(encoding="utf-8"), "x")
    return {a["article_id"]: a for a in found}


def texts(text, tmp_path):
    return {i: a["text"] for i, a in served(text, tmp_path).items()}


TWO_CHAPTERS = """CAPÍTULO I
DEL OBJETO
Artículo 1.- Esta ley es de orden público.
Artículo 2.- Se aplica en todo el Estado.
CAPÍTULO II
TRANSITORIOS DE LA LEY
Artículo 3.- Entrará en vigor al día siguiente.
"""


def test_an_article_hangs_from_its_own_chapter(tmp_path):
    articles = served(TWO_CHAPTERS, tmp_path)

    assert articles["1"]["chapter"]["num"].startswith("CAPÍTULO I DEL OBJETO")


def test_a_last_chapter_of_transitorios_does_not_take_the_whole_law(tmp_path):
    """Nuevo León's Civil Code: 2,999 articles were T-1, T-2, T-3…"""
    assert list(texts(TWO_CHAPTERS, tmp_path)) == ["1", "2", "T-3"]


@pytest.mark.parametrize(
    "heading, article",
    [
        ("ARTÍCULO 21 BIS I.- ", "21-BIS I"),
        ("ARTÍCULO 25 Bis VII.- ", "25-Bis VII"),
        ("ARTÍCULO 321 bis1.- ", "321-bis1"),
        ("ARTÍCULO. 446.- ", "446"),
        ("Art. 309 BIS.- ", "309-BIS"),
        ("ARTÍCULO. 12\n", "12"),
    ],
)
def test_headings_that_were_not_read(tmp_path, heading, article):
    number = article.split("-")[0]
    law = f"Artículo {number}.- El primero.\n" if "-" in article else ""

    found = texts(f"{law}{heading}El texto del artículo.\n", tmp_path)

    assert found[article] == "El texto del artículo."
    assert len(found) == (2 if law else 1)


def test_a_wrapped_reference_is_still_no_heading(tmp_path):
    law = "Artículo 1.- Según el\nARTÍCULO. 27 de la Constitución, y\nen lo demás.\n"

    assert list(texts(law, tmp_path)) == ["1"]


def test_the_text_under_a_number_printed_twice_is_kept(tmp_path):
    """A labour regulation of Morelos prints 52, 53, 54, 53, 54, 55."""
    law = "".join(
        f"Artículo {n}.- Texto {k}.\n" for k, n in enumerate([1, 2, 3, 2, 3, 4])
    )

    found = texts(law, tmp_path)

    assert list(found) == ["1", "2", "3", "4"] and found["2"] == "Texto 1."
    assert "Texto 2." in found["3"]
    assert "Texto 3." in found["3"] and "Texto 4." in found["3"]


def test_a_second_law_is_not_put_inside_the_last_article(tmp_path):
    law = "Artículo 1.- Uno.\nArtículo 2.- Dos.\n"

    found = texts(law + "Artículo 1.- Otra.\nArtículo 2.- Otra más.\n", tmp_path)

    assert found["2"] == "Dos."


def test_transitorios_under_a_heading_with_a_full_stop(tmp_path):
    """Colima's Constitution: «TITULO XIV. / Artículos Transitorios.»."""
    law = "Artículo 1.- Uno.\nArtículos Transitorios.\nPRIMERO.- Entrará en vigor.\n"

    assert list(texts(law, tmp_path)) == ["1", "T-1"]


def test_the_list_of_reforms_gives_no_articles(tmp_path):
    """Nuevo León's Criminal Procedure Code has no 157; its list of reforms does."""
    law = (
        "ARTÍCULO 156.- Uno.\nARTÍCULO 158.- Dos.\n"
        "ARTÍCULO 157.- Reformado en su primer párrafo, por Decreto No. 118.\n"
    )

    assert list(texts(law, tmp_path)) == ["156", "158"]


def test_a_table_of_contents_gives_no_articles(tmp_path):
    body = "".join(
        f"Artículo {n}.- El texto del artículo {n}. {'Los alumnos. ' * 9}\n"
        for n in (1, 2, 3)
    )
    law = (
        "ÍNDICE\nCAPÍTULO I OBJETO\nArtículo 1\nArtículo 2\nArtículo 3\n"
        "TRANSITORIOS\nEXPOSICIÓN DE MOTIVOS\nEl presente ordenamiento.\n"
        f"CAPÍTULO I\nOBJETO\n{body}TRANSITORIOS\nPRIMERO.- Entrará en vigor.\n"
    )

    found = texts(law, tmp_path)

    assert list(found) == ["1", "2", "3", "T-1"]
    assert found["3"].startswith("El texto del artículo 3.")


@pytest.mark.parametrize("first", [1, 134])
def test_the_numbering_goes_on_under_transitorio(tmp_path, first):
    """A prison regulation of Jalisco: «TRANSITORIO / Artículo 136.-Este…»."""
    law = (
        f"Artículo {first}.- Uno.\nArtículo {first + 1}.- Dos.\n"
        f"TRANSITORIO\nArtículo {first + 2}.-Rige ya.\n"
    )

    assert list(texts(law, tmp_path).values()) == ["Uno.", "Dos.", "Rige ya."]


@pytest.mark.parametrize("recitals, whole", [(1, False), (40, True)])
def test_articles_that_leave_out_much_of_the_document(tmp_path, recitals, whole):
    (tmp_path / "x.txt").write_text(
        "Que es necesario regular los predios del Estado.\n" * recitals
        + "".join(f"Artículo {n}.- {'Las partes convienen. ' * 5}\n" for n in (1, 2, 3))
    )

    result = StateLawParser(base_dir=tmp_path).parse_law(
        {
            "official_id": "x",
            "law_name": "Convenio",
            "state": "Jalisco",
            "text_file": str(tmp_path / "x.txt"),
        },
        only_ordered_articles=True,
    )

    assert result.success and bool(result.raw_text_path) is whole
