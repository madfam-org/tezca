"""A plain article, its Bis and its Ter, and a transitorio of the same number.

On 2027-01-01 production answered «LFPC 76» with the text of 76 BIS 1, and
«LFPC 7» with a transitorio. The February 2026 parser filed every «ARTÍCULO 76
BIS…» as ``76`` and «SÉPTIMO.-» as ``7``; the index kept the last one written.
These tests carry text all the way — official text, parser, XML, indexer ids —
because each layer on its own looked right.

The headings are the ones the Chamber of Deputies prints. Each was lost by the
parser of 2027-01-01 or is a neighbour of one that was.
"""

from unittest.mock import MagicMock

import pytest

from apps.parsers.akn_generator_v2 import AkomaNtosoGeneratorV2
from apps.parsers.source_parity import parse_heading, split_official_articles
from tests.pipeline.test_index_laws import Command  # imported under mocked Django

LAW = "\n".join(
    [
        "CAPÍTULO I",
        "DISPOSICIONES GENERALES",
        "ARTÍCULO 7.- Todo proveedor está obligado a informar y respetar los precios.",
        "ARTÍCULO 7 BIS.- El proveedor deberá informar el monto total a pagar.",
        "ARTÍCULO 7 TER.- Los precios se expresarán en moneda nacional.",
        "ARTÍCULO 76.- La Procuraduría promoverá ante la autoridad judicial.",
        "ARTÍCULO 76 BIS.- Las disposiciones del presente Capítulo aplican a las",
        "relaciones entre proveedores y consumidores por medios electrónicos.",
        "ARTÍCULO 76 BIS 1.- El proveedor que ofrezca bienes por medios electrónicos.",
        "TRANSITORIOS",
        "PRIMERO.- La presente ley entrará en vigor el día siguiente.",
        "SÉPTIMO.- El monto de la multa a que se refiere el artículo 128 BIS.",
    ]
)


@pytest.fixture
def command():
    cmd = Command()
    cmd.stdout = MagicMock()
    cmd.stderr = MagicMock()
    cmd.style = MagicMock()
    return cmd


def indexed(command, text, tmp_path):
    """``{article_id: text}`` as the index would hold them (same ``_id`` wins last)."""
    generator = AkomaNtosoGeneratorV2()
    metadata = generator.create_frbr_metadata("ley", "2025-12-12", "x", "Ley X")
    path, _ = generator.generate_xml(text, metadata, tmp_path / "x.xml")
    articles = command.extract_articles_from_xml(path.read_text("utf-8"), "x")
    return {a["article_id"]: a["text"] for a in articles}


def test_siblings_and_same_numbered_transitorio_each_keep_their_text(command, tmp_path):
    docs = indexed(command, LAW, tmp_path)
    assert docs == {
        "7": "Todo proveedor está obligado a informar y respetar los precios.",
        "7-BIS": "El proveedor deberá informar el monto total a pagar.",
        "7-TER": "Los precios se expresarán en moneda nacional.",
        "76": "La Procuraduría promoverá ante la autoridad judicial.",
        "76-BIS": "Las disposiciones del presente Capítulo aplican a las relaciones "
        "entre proveedores y consumidores por medios electrónicos.",
        "76-BIS 1": "El proveedor que ofrezca bienes por medios electrónicos.",
        "T-1": "La presente ley entrará en vigor el día siguiente.",
        "T-7": "El monto de la multa a que se refiere el artículo 128 BIS.",
    }


HEADINGS = [
    # (heading as printed, id) — the law that prints it.
    ("ARTÍCULO 76 BIS 1.-", "76-BIS 1"),  # LFPC
    ("Artículo 15 Sextus.-", "15-Sextus"),  # LFPED
    ("Artículo 15 Séptimus.-", "15-Séptimus"),
    ("Artículo 15 Octavus.-", "15-Octavus"),
    ("Artículo 15 Novenus.-", "15-Novenus"),
    ("Artículo 78 Undecies.", "78-Undecies"),  # Ley de Aviación Civil
    ("Artículo 78 Duodecies.", "78-Duodecies"),
    ("Artículo 78 Terdecies.", "78-Terdecies"),
    ("Artículo 78 Quaterdecies.", "78-Quaterdecies"),
    ("Artículo 78 Quinquiesdecies.", "78-Quinquiesdecies"),
    ("Artículo 78 Sexiesdecies.", "78-Sexiesdecies"),
    ("Artículo 78 Septdecies.", "78-Septdecies"),
    ("Artículo 78 Octodecies.", "78-Octodecies"),
    ("Artículo 78 Novodecies.", "78-Novodecies"),
    ("Artículo 84 Sexíes.", "84-Sexíes"),  # Ley General de Víctimas
    ("Artículo 135 Sexties.", "135-Sexties"),  # LGDNNA
    ("Artículo 45 Bis-1.-", "45-Bis 1"),
    ("Artículo 350 BIS-6.-", "350-BIS 6"),  # Ley General de Salud
    ("Artículo 77 bis 35 A.-", "77-bis 35 A"),
    ("Artículo 87-C Bis 1.-", "87-C-Bis 1"),  # LGOAAC
    ("Artículo 69 C Bis.-", "69-C-Bis"),  # LFPA
    ("Artículo 228 b.-", "228-b"),  # LGTOC
    ("Artículo 228 o.-", "228-o"),
    ("ARTICULO 1/o BIS.", "1-BIS"),  # Ley Orgánica del Ejército
    ("Artículo 1,000.-", "1000"),  # Ordenanza General de la Armada
]


@pytest.mark.parametrize("heading, article_id", HEADINGS)
def test_printed_suffix_is_an_article_of_its_own(
    command, tmp_path, heading, article_id
):
    """Its text stays under its id, and the plain article keeps its own."""
    base = article_id.split("-")[0]
    plain = "1" if article_id == "1000" else base
    text = f"Artículo {plain}.- Texto del artículo base.\n{heading} Texto propio."
    assert indexed(command, text, tmp_path) == {
        plain: "Texto del artículo base.",
        article_id: "Texto propio.",
    }


@pytest.mark.parametrize("heading, article_id", HEADINGS)
def test_independent_reader_agrees(heading, article_id):
    """``source_parity`` reads headings on its own; both must see the article."""
    assert parse_heading(f"{heading} Texto propio.")[0] == article_id


@pytest.mark.parametrize(
    "wrapped",
    [
        "Artículo 33 Bis de esta Ley;",  # LGSC 11
        "Artículo 46 Bis 3 de la presente Ley;",  # LACP
        "Artículo 43 Bis;",
        "Artículo 27 Constitucional en Materia Minera, y",  # Ley de Energía Nuclear
        "ARTÍCULO 225 DEL CÓDIGO PENAL FEDERAL",  # LNEP, the decree's title
    ],
)
def test_wrapped_reference_never_opens_an_article(command, tmp_path, wrapped):
    """It opened a bogus article that took the real one's number."""
    number = wrapped.split()[1]
    text = "\n".join(
        [
            "Artículo 11.- Se observará lo dispuesto por el",
            wrapped,
            f"Artículo {number}.- El texto verdadero.",
        ]
    )
    docs = indexed(command, text, tmp_path)
    assert docs[number] == "El texto verdadero."
    assert list(docs) == ["11", number]
    assert parse_heading(wrapped) is None


def test_heading_alone_on_its_line():
    """LGSMIME and the Senate's rules print the number on its own line."""
    text = "Artículo 1\n1. La presente ley es de orden público.\nArtículo 2\n1. Otra."
    assert split_official_articles(text) == {
        "1": "1. La presente ley es de orden público.",
        "2": "1. Otra.",
    }


LEGACY_XML = """<?xml version="1.0" encoding="UTF-8"?>
<akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
  <act name="law"><body>
    <article id="art-7"><num>Artículo 7</num>
      <paragraph><content><p>ARTÍCULO 7.- Todo proveedor está obligado.</p></content></paragraph></article>
    <article id="art-7"><num>Artículo 7</num>
      <paragraph><content><p>ARTÍCULO 7 BIS.- El monto total a pagar.</p></content></paragraph></article>
    <article id="art-7"><num>Artículo 7</num>
      <paragraph><content><p>ARTÍCULO 7 TER.- Los precios en moneda nacional.</p></content></paragraph></article>
    <article id="art-7"><num>Artículo 7</num>
      <paragraph><content><p>SÉPTIMO.- El monto de la multa.</p></content></paragraph></article>
  </body></act>
</akomaNtoso>
"""


def test_reindex_of_the_february_xml_is_enough(command):
    """The stored XML kept every heading in the text, so the ids come back."""
    articles = command.extract_articles_from_xml(LEGACY_XML, "lfpc")
    assert {a["article_id"]: a["text"] for a in articles} == {
        "7": "Todo proveedor está obligado.",
        "7-BIS": "El monto total a pagar.",
        "7-TER": "Los precios en moneda nacional.",
        "T-7": "El monto de la multa.",
    }


LEGACY_ORDINAL_XML = LEGACY_XML.replace(
    """<num>Artículo 7</num>
      <paragraph><content><p>ARTÍCULO 7.- Todo""",
    """<num>Artículo 7o</num>
      <paragraph><content><p>ARTÍCULO 7o.- Todo""",
    1,
).replace("ARTÍCULO 7 BIS", "ARTÍCULO 7o BIS")


def test_reindex_when_the_law_prints_7o(command):
    """«7o» and a transitorio filed as «7» are different ids, so nothing collided
    and the transitorio was served as «Artículo 7» beside the real «7o»."""
    articles = command.extract_articles_from_xml(LEGACY_ORDINAL_XML, "lgp")
    by_id = {a["article_id"]: a["text"] for a in articles}
    assert by_id["7o"] == "Todo proveedor está obligado."
    assert by_id["T-7"] == "El monto de la multa."
    assert "7" not in by_id


@pytest.mark.parametrize(
    "title, transitorios",
    [
        (
            "Capítulo VI, del Título Cuarto denominado del Instituto, que entrará en "
            "vigor en términos del artículo Primero Transitorio de este Decreto.",
            False,
        ),
        ("TRANSITORIOS", True),
        ("CAPÍTULO ÚNICO ARTÍCULOS TRANSITORIOS DEL DECRETO", True),
        ("TÍTULO NOVENO DISPOSICIONES TRANSITORIAS DE LA LEY", True),
    ],
)
def test_title_that_cites_a_transitorio_is_not_their_section(
    command, title, transitorios
):
    """LSS's old XML hangs all 319 articles from that wrapped sentence. Re-indexed
    as it was, the law would have been served as transitorios only."""
    xml = LEGACY_XML.replace(
        "<body>", f'<body><chapter id="c"><num>{title}</num>'
    ).replace("</body>", "</chapter></body>")
    articles = command.extract_articles_from_xml(xml, "lss")
    kinds = {a["article_id"]: a["is_transitorio"] for a in articles}
    assert ("7-BIS" in kinds) is not transitorios
    assert all(kinds.values()) is transitorios
