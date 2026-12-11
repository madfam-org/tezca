"""apps.parsers.source_parity: the read-only official-text comparison.

Its heading reader is independent of the ingestion parser on purpose, so these
tests pin it on its own: the ids it gives the Chamber's headings (the corpus
convention), where the substantive body ends, what normalisation forgives and
what the comparison reports.
"""

import pytest

from apps.parsers.source_parity import (
    compare,
    foreign_text_kind,
    normalise,
    parse_heading,
    similarity,
    split_official_articles,
)


@pytest.mark.parametrize(
    "line, expected",
    [
        ("Artículo 1o.- Están obligadas", "1o"),
        ("Artículo 1º.- Esta Ley entrará", "1"),
        ("Artículo 1o.-A.- Están obligados", "1-A"),
        ("Artículo 1o.-A BIS.- Los contribuyentes", "1-A-BIS"),
        ("Artículo 1o. -B.- Para los efectos", "1-B"),
        ("Artículo 17 -B.- Para los efectos", "17-B"),
        ("Artículo 29-A. Los comprobantes", "29-A"),
        ("Artículo 29 -A Bis.  Cuando las autoridades", "29-A-Bis"),
        ("Artículo 18-H QUINTUS. Para los efectos", "18-H-QUINTUS"),
        ("Artículo 82-Bis. Las personas morales", "82-Bis"),
        ("Artículo 32 Bis.- Se deroga", "32-Bis"),
        ("Artículo 249 Bis 1.- El procedimiento", "249-Bis 1"),
        ("Artículo 206. Podrán cumplir", "206"),
        ("Artículo 19.- A los contribuyentes", "19"),
        ("Artículo 5 A. Para los efectos", "5-A"),
        ("Artículo 3o. Bis.- Para efectos", "3-Bis"),
    ],
)
def test_heading_ids_follow_the_corpus_convention(line, expected):
    assert parse_heading(line)[0] == expected


@pytest.mark.parametrize(
    "line",
    [
        "Artículo 192 de este Código.",
        "Artículo 27 de esta Ley",
        "artículo 5o.- en minúscula es una cita",
        "Artículos 1o. y 2o. de esta Ley",
        "Artículo 5 A la letra",
    ],
)
def test_wrapped_references_are_not_headings(line):
    assert parse_heading(line) is None


OFFICIAL = "\n".join(
    [
        "CAPÍTULO I",
        "Disposiciones generales",
        "Artículo 1o.- Primer artículo, que sigue en la línea",
        "siguiente sin cortarse.",
        "Párrafo reformado DOF 30-12-1980",
        "Artículo 1o.-A.- El artículo con letra.",
        "CAPÍTULO II",
        "DE LOS OTROS",
        "Artículo 2o.- Segundo artículo, cita al",
        "Capítulo II, Sección IV de la Ley, sin ser encabezado.",
        "Artículo 3o.- Se deroga.",
        "Artículo reformado DOF 18-11-2015, 30-11-2016. Derogado DOF 12-11-2021",
        "DISPOSICIONES DE VIGENCIA TEMPORAL DE LA LEY",
        "ARTÍCULO OCTAVO. Texto del decreto.",
        "TRANSITORIOS",
        "Artículo 1o.- Esta repetición no cuenta.",
    ]
)


def test_split_official_articles():
    articles = split_official_articles(OFFICIAL)
    assert list(articles) == ["1o", "1-A", "2o", "3o"]
    assert articles["1o"].endswith(
        "siguiente sin cortarse.\nPárrafo reformado DOF 30-12-1980"
    )
    # A heading ends an article; its caption is not article text.
    assert "DE LOS OTROS" not in articles["1-A"]
    # A wrapped «Capítulo II, Sección IV de la Ley» is text, not a heading.
    assert "Sección IV de la Ley" in articles["2o"]
    # The decree's own provisions after the body are not the last article.
    assert "OCTAVO" not in articles["3o"]


def test_normalise_forgives_notes_spacing_and_accents():
    served = "Se deroga.\n, 30-11-2016. Derogado DOF 12-11-2021"
    official = "Se  deroga.\nArtículo reformado DOF 18-11-2015, 30-11-2016. Derogado DOF 12-11-2021"
    assert normalise(served) == normalise(official) == "sederoga"
    assert normalise("Artículo 5o.- Pá rrafo") == normalise("párrafo")


def test_similarity_long_texts_use_the_linear_score():
    base = "La persona moral determinará el resultado fiscal del ejercicio. " * 200
    changed = base.replace("persona moral", "persona física", 50)
    assert similarity(base, base) == 1.0
    assert 0.5 < similarity(base, changed) < 1.0
    assert similarity(base, "") == 0.0


@pytest.mark.parametrize(
    "text, kind",
    [
        (
            "Primero. El presente Decreto entrará en vigor el día siguiente",
            "transitorio",
        ),
        ("Artículo Segundo.- Se derogan las disposiciones", "transitorio"),
        (
            "Dice:\n........\nArtículo 84 ...\nDebe decir:\n........",
            "fe_de_erratas",
        ),
        ("DECRETO por el que se reforman diversas disposiciones", "decreto"),
        ("Las personas físicas y las morales están obligadas", None),
        ("Primera persona que cumpla los requisitos", None),
    ],
)
def test_foreign_text_kind(text, kind):
    assert foreign_text_kind(text) == kind


def test_compare_reports_missing_mismatched_foreign_and_extra():
    official = {
        "1o": "Están obligadas al pago del impuesto las personas físicas.",
        "1-A": "Están obligados a efectuar la retención del impuesto.",
        "2o": "Para los efectos de esta Ley se entiende por enajenación.",
        "5o": "Para que sea acreditable el impuesto deberán reunirse requisitos.",
    }
    served = {
        "1o": "Están obligadas al pago del impuesto las personas físicas.",
        "2o": "Texto completamente distinto que no es el del artículo.",
        "5o": "Primero. El presente Decreto entrará en vigor al día siguiente.",
        "PRIMERO": "Primero. El presente Decreto entrará en vigor.",
    }
    report = compare("liva", official, served)
    assert report.missing == ["1-A"]
    assert [aid for aid, _ in report.mismatched] == ["2o"]
    assert ("5o", "transitorio") in report.foreign
    assert ("PRIMERO", "transitorio") in report.foreign
    assert report.extra == ["PRIMERO"]
    assert report.matched == 1
    assert not report.ok
    assert report.as_dict()["missing"] == ["1-A"]


def test_compare_only_restricts_and_skips_extra():
    official = {"1o": "Texto.", "2o": "Otro texto."}
    report = compare("x", official, {"1o": "Texto.", "9": "Ajeno."}, only=["1o"])
    assert report.ok and report.matched == 1 and report.extra == []
