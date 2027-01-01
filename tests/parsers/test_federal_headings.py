"""Headings of federal laws that were not read, with the article they cost.

Found on 2027-01-01 by comparing every federal PDF with its parsed articles.
"""

import io

import pytest

from apps.parsers.akn_generator_v2 import AkomaNtosoGeneratorV2
from apps.parsers.diputados_pdf import join_pages
from apps.parsers.patterns.articles import ARTICLE_HEADING_RE
from apps.parsers.source_parity import parse_heading


def served(text, tmp_path):
    """``{article id: article}``, as the index shows the law."""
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


@pytest.mark.parametrize(
    "number",
    [
        "SEPTIMO",  # LFT, CCF: no accent
        "DÉCIMO",
        "ÚNICO",
        "UNICO",
        "DÉCIMO PRIMERO",
        "DECIMOSEGUNDO",
        "VIGÉSIMO",  # was read as the Roman numeral VI
        "ONCE",  # LFT, from artículo 523
        "DIECISEIS",
        "XIV",
    ],
)
@pytest.mark.parametrize(
    "word, kind", [("TITULO", "title"), ("CAPÍTULO", "chapter"), ("LIBRO", "book")]
)
def test_an_article_hangs_from_its_own_heading(tmp_path, word, kind, number):
    law = (
        f"{word} PRIMERO\nDel objeto\nArtículo 1.- Uno.\n"
        f"{word} {number}\nDe lo demás\nArtículo 2.- Dos.\n"
    )

    first, second = served(law, tmp_path).values()

    assert first[kind]["num"] == f"{word} PRIMERO Del objeto"
    assert second[kind]["num"] == f"{word} {number} De lo demás"
    assert (first["text"], second["text"]) == ("Uno.", "Dos.")


@pytest.mark.parametrize("heading", ["SECCIÓN SEXTA", "Sección Única", "PARTE DECIMA"])
def test_a_section_heading_leaves_the_article_before_it(tmp_path, heading):
    law = f"Artículo 1.- Uno.\n{heading}\nDe lo demás\nArtículo 2.- Dos.\n"

    articles = served(law, tmp_path)

    assert {i: a["text"] for i, a in articles.items()} == {"1": "Uno.", "2": "Dos."}


def test_an_article_is_no_caption(tmp_path):
    law = "CAPITULO IV\nArtículo 43.- Son obligaciones.\nArtículo 44.- Otras.\n"

    assert served(law, tmp_path)["43"]["chapter"]["num"] == "CAPITULO IV"


@pytest.mark.parametrize(
    "line", ["Capítulo Décimo de esta Ley.", "Título Único, y las demás."]
)
def test_a_reference_in_words_is_no_heading(tmp_path, line):
    law = f"Artículo 1.- Conforme a lo dispuesto en el\n{line}\nArtículo 2.- Dos.\n"

    assert line in served(law, tmp_path)["1"]["text"].replace("\n", " ")


@pytest.mark.parametrize(
    "heading, number",
    [
        ("Artículo 353-Ñ.-", "353-Ñ"),  # LFT
        ("ARTÍCULO 87-Ñ.-", "87-Ñ"),  # LGOAAC
        ("Artículo 29-Ñ Bis.-", "29-Ñ-Bis"),
        ("Artículo 81- B.-", "81-B"),  # LGOAAC
    ],
)
def test_the_letter_is_part_of_the_number(tmp_path, heading, number):
    base = number.split("-")[0]
    law = f"Artículo {base}.- Uno.\nArtículo {base}-N.- Ene.\n{heading} Este.\n"

    articles = served(law, tmp_path)

    assert {i: a["text"] for i, a in articles.items()} == {
        base: "Uno.",
        f"{base}-N": "Ene.",
        number: "Este.",
    }
    assert len({a["eId"] for a in articles.values()}) == 3
    assert all(a["eId"].isascii() for a in articles.values())
    assert parse_heading(f"{heading} Este.")[0] == number
    assert ARTICLE_HEADING_RE.sub("", f"{heading} Este.") == "Este."


def test_a_word_after_the_dash_is_no_letter(tmp_path):
    law = "Artículo 5- A los que incumplan.\nArtículo 6.- Dos.\n"

    assert served(law, tmp_path)["5"]["text"].endswith("A los que incumplan.")


LFTSE = (
    "LEY FEDERAL DE LOS TRABAJADORES AL SERVICIO DEL ESTADO, REGLAMENTARIA DEL "
    "APARTADO B) DEL\nARTÍCULO 123 CONSTITUCIONAL\n"
)


def test_the_title_of_lftse_opens_no_article(tmp_path):
    law = f"{LFTSE}Artículo 122.- Uno.\nArtículo 123.- Dos.\n"

    articles = served(law, tmp_path)

    assert {i: a["text"] for i, a in articles.items()} == {"122": "Uno.", "123": "Dos."}


def test_the_page_header_of_lftse_is_removed_whole():
    header = (
        f"{LFTSE}CÁMARA DE DIPUTADOS DEL H. CONGRESO DE LA UNIÓN Última Reforma DOF "
        "15-01-2026\nSecretaría General\nSecretaría de Servicios Parlamentarios\n"
    )
    pages = [f"{header}Artículo 43.- I.\n1 de 2", f"{header}II.\n2 de 2"]

    assert join_pages(pages) == "Artículo 43.- I.\nII."
