"""The DOF reader, on the official text of the four STPS agreements.

``tests/fixtures/dof/<codigo>.html`` are the notes SIDOF served on 2027-01-01,
without their styles; the one of 2013 ends after the first line of its annexed
forms. Each text has the fingerprint that the live pages gave that day, both on
SIDOF and on dof.gob.mx.
"""

import re
from collections import Counter
from pathlib import Path

import pytest

from apps.api.article_order import article_sort_key
from apps.parsers.dof_acuerdo import build_akn, problems, read_acuerdo
from apps.scraper.federal.stps_acuerdos import STPS_ACUERDOS, STPS_ACUERDOS_BY_ID

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "dof"
OF_2013 = "stps-acuerdo-capacitacion-2013"
OF_2017 = "stps-acuerdo-capacitacion-2017"
OF_2025 = "stps-acuerdo-simplificacion-2025"
OF_2026 = "jcf-acuerdo-simplificacion-2026"


def _html(law_id):
    codigo = STPS_ACUERDOS_BY_ID[law_id].document.dof_codigo
    return (FIXTURES / f"{codigo}.html").read_text(encoding="utf-8")


def _indexed(law_id):
    """The articles as ``index_laws`` reads them from the XML: id → text."""
    # Here and not above: test_index_laws.py must be the first to import it.
    from apps.api.management.commands.index_laws import Command as IndexLaws

    metadata = {
        "official_id": law_id,
        "publication_date": "2020-01-01",
        "author": "#stps",
    }
    xml = build_akn(read_acuerdo(_html(law_id)), metadata)
    return {
        item["article_id"]: item
        for item in IndexLaws().extract_articles_from_xml(xml, law_id)
    }


every_agreement = pytest.mark.parametrize(
    "item", STPS_ACUERDOS, ids=[item.document.official_id for item in STPS_ACUERDOS]
)


@every_agreement
def test_it_reads_as_pinned(item):
    assert item.differences(read_acuerdo(_html(item.document.official_id))) == []


@every_agreement
def test_the_index_gets_every_article_in_order(item):
    ids = list(_indexed(item.document.official_id))
    transitory = [f"T-{number}" for number in range(1, item.transitory + 1)]
    assert ids == [*item.articles, *transitory]
    assert sorted(ids, key=article_sort_key) == ids


@every_agreement
def test_word_for_word(item):
    """Against the page with its tags taken out, without using the reader."""
    law_id = item.document.official_id
    read = read_acuerdo(_html(law_id))
    page = re.sub(r"<title>.*?</title>", " ", _html(law_id), flags=re.DOTALL)
    page = re.sub(r"</?(?:div|p|td|tr|table|br|h\d)\b[^>]*>", " ", page)
    page = re.sub(r"<[^>]+>", "", page).replace("&amp;", "&")
    page = " ".join(page.split())
    start = page.index(read.articles[0].paragraphs[0][:40])
    in_the_page = Counter(page[start : page.index(read.signature[:30])].split())
    in_the_index = Counter(
        word
        for article in _indexed(law_id).values()
        for word in article["text"].split()
        if word != "|"
    )

    assert not in_the_index - in_the_page
    headings = {"Artículo", "ARTÍCULO", "TRANSITORIOS", "TRANSITORIO"}
    for article in [*read.articles, *read.transitory]:
        headings |= {f"{article.num}{end}" for end in (".", ".-")}
        if article.division:
            division = f"{article.division.label} {article.division.heading}"
            headings |= set(division.split())
    assert set(in_the_page - in_the_index) <= headings


def test_chapters_and_a_title_cut_by_the_end_of_the_page():
    articles = _indexed(OF_2013)
    assert articles["1"]["chapter"] == {
        "num": "Capítulo Primero",
        "heading": "Disposiciones Generales",
    }
    assert articles["24"]["chapter"]["heading"] == (
        "De las constancias de competencias o de habilidades laborales y las "
        "listas correspondientes"
    )


def test_the_annexed_forms_are_not_part_of_the_last_article():
    last = _indexed(OF_2013)["T-8"]["text"]
    assert last.endswith(
        "conforme a las disposiciones vigentes al momento de su inicio."
    )


def test_the_articles_an_agreement_quotes_stay_inside_it():
    articles = _indexed(OF_2017)
    assert list(articles) == ["ÚNICO", "T-1"]
    quoted = re.findall(r"^Artículo (\d+)\.", articles["ÚNICO"]["text"], re.MULTILINE)
    assert quoted == ["2", "5", "15", "16", "17", "18", "27"]


def test_rows_that_share_a_cell_come_before_it():
    text = _indexed(OF_2025)["SEGUNDO"]["text"]
    first = text.index("1 | STPS-04-003 | Solicitud de autorización")
    second = text.index("2 | STPS-04-012 | Solicitud de modificación")
    assert first < second < text.index("Se fusionan los trámites STPS-04-003 y")


def test_a_row_cut_by_the_end_of_the_page_is_one_row():
    text = _indexed(OF_2026)["PRIMERO"]["text"]
    assert "7 | STPS-04-003 | Registro de agente capacitador externo. | 1." in text


@pytest.mark.parametrize(
    "law_id, lost, said",
    [
        (OF_2013, "Artículo 3.", "4 found after 2"),
        (OF_2013, "Artículo 7.", "8 found after 6"),  # the first of a chapter
        (OF_2013, "Artículo 31.", "Capítulo Décimo has no article"),
        (OF_2026, "QUINTO.-", "SEXTO found after CUARTO"),
        (OF_2026, "Ciudad de México, a los 18", "signature was not found"),
    ],
)
def test_a_lost_number_or_end_is_said(law_id, lost, said):
    html = _html(law_id)
    assert lost in html
    assert said in "; ".join(problems(read_acuerdo(html.replace(lost, ""))))


def test_a_page_with_no_agreement_is_said():
    found = problems(read_acuerdo("<html><body><p>Servicio no disponible</p></body>"))
    assert "no article read" in found
