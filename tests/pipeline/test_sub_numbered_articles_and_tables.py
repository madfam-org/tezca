"""Articles numbered «58-2» or «195-K-1», and text printed under a heading.

LFPCA numbers its summary trial 58-1 to 58-29 and LFD inserts 195-K-1 after
195-K. The parser read 58 and 195-K, found the number taken and dropped the
article without a warning; the reader of the official text did the same, so no
check saw it. LIGIE prints its whole tariff inside Artículo 1o, under «Sección I
/ Capítulo 1»: the heading ended the article and the tariff was dropped.

The text goes all the way here, from the official text to the index ids.
"""

from unittest.mock import MagicMock

import pytest

from apps.parsers.akn_generator_v2 import AkomaNtosoGeneratorV2
from apps.parsers.raw_text import RAW_TEXT_CUT_NOTE, RAW_TEXT_MAX
from apps.parsers.source_parity import parse_heading, split_official_articles
from tests.pipeline.test_index_laws import Command  # imported under mocked Django

LFPCA = "\n".join(
    [
        "CAPÍTULO XI",
        "Del Juicio en la Vía Sumaria",
        "ARTÍCULO 58. El Magistrado Instructor pondrá los autos a disposición.",
        "ARTÍCULO 58-1. El juicio contencioso administrativo federal se tramitará.",
        "ARTÍCULO 58-2.- Cuando se impugnen resoluciones definitivas.",
        "ARTÍCULO 58-10.- En los casos de suspensión del juicio.",
        "ARTÍCULO 58-A. El juicio se promoverá en línea.",
        "ARTÍCULO 59. El recurso de reclamación procederá.",
        "ARTÍCULO 582. Otro artículo.",
        "TRANSITORIOS",
        "PRIMERO.- La presente Ley entrará en vigor el día siguiente.",
    ]
)
TABLE = [f"{n:04d}.10.01 Mercancía de la partida {n}. Kg 15 Ex." for n in range(1, 121)]
LIGIE = "\n".join(
    [
        "Artículo 1o.- Se establecen las cuotas de conformidad con la siguiente:",
        "TARIFA",
        "Sección I",
        "Animales vivos y productos del reino animal",
        "Capítulo 1",
        "Animales vivos",
        *TABLE,
        "Artículo 2o.- Las Reglas Generales son las siguientes.",
        "TRANSITORIOS",
        "Primero.- El presente Decreto entrará en vigor a los diez días.",
    ]
)


@pytest.fixture
def command():
    cmd = Command()
    cmd.stdout, cmd.stderr, cmd.style = MagicMock(), MagicMock(), MagicMock()
    return cmd


def indexed(command, text, tmp_path):
    generator = AkomaNtosoGeneratorV2()
    metadata = generator.create_frbr_metadata("ley", "2025-12-12", "x", "Ley X")
    path, _ = generator.generate_xml(text, metadata, tmp_path / "x.xml")
    articles = command.extract_articles_from_xml(path.read_text("utf-8"), "x")
    assert len({a["article_id"] for a in articles}) == len(articles)
    return {a["article_id"]: a["text"] for a in articles}


def test_every_sub_numbered_article_is_served_with_its_own_text(command, tmp_path):
    docs = indexed(command, LFPCA, tmp_path)
    assert list(docs) == ["58", "58-1", "58-2", "58-10", "58-A", "59", "582", "T-1"]
    assert docs["58"] == "El Magistrado Instructor pondrá los autos a disposición."
    assert docs["58-2"] == "Cuando se impugnen resoluciones definitivas."
    assert docs["582"] == "Otro artículo."


@pytest.mark.parametrize(
    "heading, article_id",
    [
        ("Artículo 19-1. (Se deroga).", "19-1"),
        ("Artículo 195-K-1.- Por la expedición del permiso.", "195-K-1"),
        ("Artículo 31-A-2. Por el estudio de la solicitud.", "31-A-2"),
        ("Artículo 195-Z-36. Por la solicitud y análisis.", "195-Z-36"),
        ("Artículo 195-Z-11 Bis. Por los servicios.", "195-Z-11-Bis"),
        ("Artículo 5o-1. Texto del artículo.", "5-1"),
    ],
)
def test_printed_number_is_the_id(command, tmp_path, heading, article_id):
    base = article_id.rsplit("-", 2 if article_id.endswith("Bis") else 1)[0]
    text = f"Artículo {base}.- Texto del anterior.\n{heading}\nTRANSITORIOS\n"
    docs = indexed(command, text, tmp_path)
    assert list(docs) == [base, article_id]
    assert docs[article_id] in heading and not docs[article_id].startswith("Art")
    assert parse_heading(heading)[0] == article_id
    assert list(split_official_articles(text)) == [base, article_id]


@pytest.mark.parametrize(
    "wrapped",
    [
        "artículo 58-8 de esta Ley.",
        "Artículo 58-8 de esta Ley.",
        "Artículo 195-K-2, fracción I, de esta Ley.",
        "Artículo 195-K-2 de esta Ley.",
    ],
)
def test_wrapped_reference_never_opens_an_article(command, tmp_path, wrapped):
    text = "\n".join(
        [
            "Artículo 57.- Se estará a lo dispuesto en el",
            wrapped,
            "Artículo 58.- Texto del 58.",
            "Artículo 195-K.- Texto del 195-K.",
            "TRANSITORIOS",
        ]
    )
    docs = indexed(command, text, tmp_path)
    assert list(docs) == ["57", "58", "195-K"]
    assert docs["58"] == "Texto del 58."
    assert docs["195-K"] == "Texto del 195-K."
    assert list(split_official_articles(text)) == ["57", "58", "195-K"]


def test_reindex_of_a_file_that_holds_it_under_the_base_number(command):
    """The stored XML of before 2027 has <num>Artículo 58</num> for all of them."""
    xml = (
        '<akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0"><act>'
        "<body>"
        + "".join(
            f'<article eId="art-58"><num>Artículo 58</num><content><p>{text}</p>'
            "</content></article>"
            for text in (
                "ARTÍCULO 58. Los autos.",
                "ARTÍCULO 58-1. La vía sumaria.",
                "ARTÍCULO 58-2.- El importe.",
            )
        )
        + "</body></act></akomaNtoso>"
    )
    articles = command.extract_articles_from_xml(xml, "lfpca")
    assert {a["article_id"]: a["text"] for a in articles} == {
        "58": "Los autos.",
        "58-1": "La vía sumaria.",
        "58-2": "El importe.",
    }


def test_table_under_a_heading_belongs_to_its_article(command, tmp_path):
    docs = indexed(command, LIGIE, tmp_path)
    assert list(docs) == ["1o", "2o", "T-1"]
    for line in ("TARIFA", "Sección I", "Capítulo 1", TABLE[0], TABLE[-1]):
        assert line in docs["1o"]
    assert docs["2o"] == "Las Reglas Generales son las siguientes."
    assert TABLE[-1] in split_official_articles(LIGIE)["1o"]


def test_captions_and_notes_between_articles_are_still_left_out(command, tmp_path):
    text = "\n".join(
        [
            "Artículo 590.- Texto del 590.",
            "CAPITULO X",
            "Juntas federales de conciliación",
            "Capítulo derogado DOF 30-11-2012",
            "TÍTULO DOCE",
            "Personal jurídico de las Juntas de Conciliación y Arbitraje",
            "Título reformado DOF 30-11-2012, 01-05-2019",
            "Artículo 625.- Texto del 625.",
            "TRANSITORIOS",
        ]
    )
    assert indexed(command, text, tmp_path) == {
        "590": "Texto del 590.",
        "625": "Texto del 625.",
    }
    assert split_official_articles(text)["590"] == "Texto del 590."


def test_article_longer_than_the_search_allows_is_cut_and_says_so(command):
    """One field of over 1,000,000 characters makes the whole search fail."""
    line = "0101.21.01 Reproductores de raza pura. Cbza 10 Ex.\n"
    xml = (
        '<akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0"><act>'
        '<body><article eId="art-1"><num>Artículo 1o.</num><content><p>'
        + line * (RAW_TEXT_MAX // len(line) + 50)
        + "</p></content></article></body></act></akomaNtoso>"
    )
    (article,) = command.extract_articles_from_xml(xml, "ligie_2022")
    assert article["text"].endswith(RAW_TEXT_CUT_NOTE)
    assert len(article["text"]) <= RAW_TEXT_MAX + len(RAW_TEXT_CUT_NOTE)
