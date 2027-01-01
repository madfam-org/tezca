"""Transitorios headed «ARTÍCULO PRIMERO.-» are provisions of the law.

The parser knew «PRIMERO.-» and nothing else, so a section printed with the word
before the ordinal matched no heading and all of its text was dropped. Found in
production on 2027-01-01: the Ley de Bioseguridad served the transitorios of a
later decree as its own. The excerpts are shaped like the Chamber's PDFs, where
each reform decree follows with its title, its «Publicado en …» line and its own
«ARTÍCULO PRIMERO.- Se reforma …».
"""

import pytest

from apps.parsers.akn_generator_v2 import AkomaNtosoGeneratorV2
from apps.parsers.diputados_pdf import decree_end

SIGNATURES = (
    'México, D.F., a 15 de febrero de 2005.- Sen. Diego Ramos, Presidente.- Rúbricas."\n'
    "En cumplimiento de lo dispuesto por la fracción I del Artículo 89 de la "
    "Constitución, expido el presente Decreto.\n"
)

LAW = (
    """\
ARTÍCULO 124.- La ley castiga las infracciones.
TRANSITORIOS
ARTÍCULO PRIMERO.- La presente Ley entrará en vigor a los treinta días hábiles.
ARTÍCULO SEGUNDO.- Las Secretarías expedirán los formatos, conforme a:
Primero. El aviso de liberación.
Segundo. El aviso de exportación.
Tercero. El aviso de tránsito.
ARTÍCULO TERCERO.- Los interesados presentarán los avisos a que se refiere el
artículo segundo. Lo harán en noventa días.
"""
    + SIGNATURES
    + """\
ARTÍCULOS TRANSITORIOS DE DECRETOS DE REFORMA
DECRETO por el que se reforman diversas leyes y se abroga un fideicomiso.
Publicado en el Diario Oficial de la Federación el 6 de noviembre de 2020
ARTÍCULO PRIMERO.- Se reforma el artículo 2 de la Ley, para quedar como sigue:
..........
ARTÍCULO SEGUNDO.- Se deroga el artículo 30 de la Ley, para quedar como sigue:
..........
TRANSITORIOS
PRIMERO. El presente Decreto entrará en vigor el día siguiente.
SEGUNDO. Se derogan las disposiciones que se opongan.
"""
)


def transitorios(text):
    found = AkomaNtosoGeneratorV2()._find_transitorios(text)
    return {item["id"]: " ".join(item["content"].split()) for item in found}


def test_the_laws_own_transitorios_are_kept_and_come_first():
    found = transitorios(LAW)
    assert list(found) == ["trans-1", "trans-2", "trans-3", "trans-r2-1", "trans-r2-2"]
    assert found["trans-1"].startswith("La presente Ley entrará en vigor")
    assert found["trans-r2-1"].startswith("El presente Decreto entrará en vigor")


def test_the_articles_of_a_reform_decree_are_not_transitorios():
    assert not [text for text in transitorios(LAW).values() if "Se reforma" in text]


def test_an_enumeration_stays_inside_its_provision():
    assert transitorios(LAW)["trans-2"] == (
        "Las Secretarías expedirán los formatos, conforme a: Primero. El aviso de "
        "liberación. Segundo. El aviso de exportación. Tercero. El aviso de tránsito."
    )


def test_a_wrapped_reference_is_not_a_heading():
    assert transitorios(LAW)["trans-3"] == (
        "Los interesados presentarán los avisos a que se refiere el artículo "
        "segundo. Lo harán en noventa días."
    )


@pytest.mark.parametrize(
    "first, second",
    [
        ("ARTICULO PRIMERO.- ", "ARTICULO SEGUNDO.- "),
        ("Artículo Primero.- ", "Artículo Segundo.- "),
        ("Artículo Primero. ", "Artículo Segundo. "),
        ("ARTÍCULO PRIMERO.-", "SEGUNDO.- "),
        ("Artículo 1o.- ", "Artículo 2o.- "),
        ("ARTICULO 1º.- ", "ARTICULO 2°.- "),
        ("1º- ", "2º- "),
        ("Primero: ", "Segundo: "),
        ("ARTÍCULO PRIMERO: ", "ARTÍCULO SEGUNDO: "),
    ],
)
def test_the_forms_the_decrees_print(first, second):
    text = (
        f"TRANSITORIOS\n{first}Esta Ley entrará en vigor mañana.\n"
        f"{second}Se abroga la Ley anterior.\n"
    )
    assert transitorios(text) == {
        "trans-1": "Esta Ley entrará en vigor mañana.",
        "trans-2": "Se abroga la Ley anterior.",
    }


@pytest.mark.parametrize(
    "heading",
    [
        "TRANSITORIOS:",
        "TRANSITORIOS.",
        "ARTICULOS TRANSITORIOS:",
        "T R A N S I T O R I O S",
        "T r a n s i t o r i o s",
    ],
)
def test_the_spellings_of_the_section_heading(heading):
    """Missed, the section ended up inside the law's last article."""
    text = (
        "Artículo 1.- Objeto de la ley.\nArtículo 2.- Las infracciones se castigan.\n"
        f"{heading}\nPRIMERO.- Esta Ley entrará en vigor mañana.\n"
    )
    elements = AkomaNtosoGeneratorV2().parse_structure_v2(text).elements
    found = {e["id"]: e["content"] for e in elements}
    assert list(found) == ["art-1", "art-2", "trans-1"]
    assert found["art-2"] == "Artículo 2.- Las infracciones se castigan."


def test_a_reference_alone_on_its_line_is_not_a_section_heading():
    text = (
        "TRANSITORIOS\nPRIMERO.- Se aplicará lo que dispone el artículo Segundo\n"
        "Transitorio.\nSEGUNDO.- Se abroga la Ley anterior.\n"
    )
    assert list(transitorios(text)) == ["trans-1", "trans-2"]


def test_a_single_transitorio():
    text = "TRANSITORIO\nARTICULO UNICO.- Esta Ley entrará en vigor mañana.\n"
    assert transitorios(text) == {"trans-1": "Esta Ley entrará en vigor mañana."}


def test_a_single_transitorio_without_a_number():
    provision = "ARTICULO TRANSITORIO:\nLa presente ley entrará en vigor mañana.\n"
    assert transitorios(provision + SIGNATURES) == {
        "trans-1": "La presente ley entrará en vigor mañana."
    }
    # Nothing closes it: it could be a line of a table of contents.
    assert transitorios("TRANSITORIOS\nCAPÍTULO I Del objeto\n") == {}


def test_compound_ordinals():
    text = (
        "TRANSITORIOS\nARTÍCULO DÉCIMO.- Uno.\nARTÍCULO DÉCIMO PRIMERO.- Dos.\n"
        "ARTICULO DECIMOQUINTO.- Tres.\nArtículo Decimoctavo. Cuatro.\n"
        "ARTÍCULO VIGÉSIMO.- Cinco.\n"
    )
    assert list(transitorios(text)) == [
        f"trans-{number}" for number in (10, 11, 15, 18, 20)
    ]


def test_numbering_that_starts_again_is_the_next_decree():
    """A decree whose closing and title the PDF does not print."""
    text = (
        "TRANSITORIOS\nARTÍCULO PRIMERO.- Esta Ley entrará en vigor mañana.\n"
        "ARTÍCULO PRIMERO.- Se reforma el artículo 2 de la Ley.\n"
        "TRANSITORIOS\nPRIMERO.- El Decreto entrará en vigor mañana.\n"
    )
    assert transitorios(text) == {
        "trans-1": "Esta Ley entrará en vigor mañana.",
        "trans-r2-1": "El Decreto entrará en vigor mañana.",
    }


def test_another_article_of_the_same_decree_is_not_a_transitorio():
    """LGTOC: a decree that amends several laws goes on after the transitorios."""
    text = (
        "Disposiciones Transitorias\n"
        "ARTÍCULO VIGÉSIMO PRIMERO.- En relación con las modificaciones a que se "
        "refiere\nel Artículo Vigésimo de este Decreto, se estará a lo siguiente:\n"
        "I. Se deroga el reglamento anterior.\n………\n"
        "ARTÍCULO VIGÉSIMO TERCERO.- Se REFORMA el quinto párrafo del artículo 382 "
        "de la Ley\nGeneral, para quedar como sigue:\n………\n"
    )
    found = transitorios(text)
    assert list(found) == ["trans-21"]
    assert "Se REFORMA" not in found["trans-21"]


def test_a_repeal_before_the_next_decree_is_kept():
    """The stub that ends the section is the next heading's, not the repeal's."""
    text = (
        "TRANSITORIOS\nARTÍCULO PRIMERO.- Esta Ley entrará en vigor mañana.\n"
        "ARTÍCULO SEGUNDO.- Se derogan las disposiciones que se opongan.\n"
        "Artículo Único. Se reforma el artículo 2 de la Ley, para quedar como "
        "sigue:\n..........\n"
    )
    assert list(transitorios(text)) == ["trans-1", "trans-2"]


def test_a_transitorio_that_amends_another_law_is_kept():
    """Its new wording is printed: this is the only place that carries it."""
    text = (
        "TRANSITORIOS\nARTÍCULO PRIMERO.- Esta Ley entrará en vigor mañana.\n"
        "ARTÍCULO SEGUNDO.- Se reforma el artículo 8 de la Ley General, para quedar "
        "como sigue:\nLos plazos se duplican.\n"
        "ARTÍCULO TERCERO.- Se abroga la Ley anterior.\n"
    )
    assert list(transitorios(text)) == ["trans-1", "trans-2", "trans-3"]


def test_the_points_of_a_court_ruling_are_not_the_laws():
    """LOPDC: a ruling printed after the decree was served as T-5 and T-6."""
    text = (
        "TRANSITORIOS\nARTÍCULO PRIMERO.- Esta Ley entrará en vigor mañana.\n"
        + SIGNATURES
        + "SENTENCIA dictada en la Acción de Inconstitucionalidad 38/2006.\n"
        "QUINTO.- El artículo impugnado dice textualmente.\n"
    )
    assert transitorios(text) == {"trans-1": "Esta Ley entrará en vigor mañana."}


def test_a_section_without_the_word_is_read_as_before():
    """«Artículo Tercero.-» inside it is text of the provision, not a heading."""
    text = (
        "TRANSITORIOS\nPRIMERO.- Esta Ley entrará en vigor mañana.\n"
        "SEGUNDO.- Se modifica el decreto anterior, que dirá:\n"
        "Artículo Tercero.- Los plazos se duplican.\n"
    )
    found = transitorios(text)
    assert list(found) == ["trans-1", "trans-2"]
    assert found["trans-2"].endswith("Artículo Tercero.- Los plazos se duplican.")


def test_a_quoted_article_of_the_other_form_stays_inside_its_provision():
    text = (
        "TRANSITORIOS\nARTÍCULO PRIMERO.- Esta Ley entrará en vigor mañana.\n"
        "ARTÍCULO SEGUNDO.- El reglamento anterior dirá:\n"
        "Artículo 4o.- Los plazos se duplican.\n"
        "ARTÍCULO TERCERO.- Se abroga la Ley anterior.\n"
    )
    found = transitorios(text)
    assert list(found) == ["trans-1", "trans-2", "trans-3"]
    assert found["trans-2"].endswith("Artículo 4o.- Los plazos se duplican.")


def test_decree_end():
    text = "PRIMERO.- La Ley,\npublicada en el Diario Oficial de la Federación el 1.\n"
    assert decree_end(text) == len(text)
    title = "LEY que reforma diversas leyes.\n"
    line = (
        "Publicada en el Diario Oficial de la Federación el 31 de diciembre de 1987\n"
    )
    assert decree_end(text + title + line) == len(text + title)
    assert decree_end(text + SIGNATURES) == len(text)


def test_section_that_names_its_law_is_read():
    """A fiscal decree gives each law it reforms its own transitory section."""
    text = "\n".join(
        [
            "Artículo 1o.- Texto.",
            "TRANSITORIOS",
            "Primero.- Esta Ley entrará en vigor el 1o. de abril de 1996.",
            "ARTÍCULOS TRANSITORIOS DE DECRETOS DE REFORMA",
            "DECRETO por el que se reforman diversas disposiciones fiscales.",
            "Publicado en el Diario Oficial de la Federación el 1 de enero de 2002",
            "ARTÍCULO PRIMERO.- Se REFORMAN los artículos 16 y 26, para",
            "quedar como sigue:",
            "..........",
            "Disposiciones Transitorias de la Ley Aduanera.",
            "Artículo Primero. El presente Decreto entrará en vigor en 2002, según las",
            "disposiciones transitorias de la Ley anterior.",
            "Artículo Segundo. En relación con las reformas.",
            "Publicado en el Diario Oficial de la Federación el 9 de abril de 2012",
            "ARTÍCULO QUINTO.- Se reforma el artículo 2o., para quedar como sigue:",
            "..........",
            "DISPOSICIONES TRANSITORIAS DE LA LEY FEDERAL DE PRESUPUESTO Y",
            "RESPONSABILIDAD HACENDARIA",
            "ARTÍCULO NOVENO.- La Auditoría revisará los proyectos.",
            "Transitorio",
            "Único. El presente Decreto entrará en vigor mañana.",
        ]
    )
    found = AkomaNtosoGeneratorV2()._find_transitorios(text)
    assert [(t["number"], " ".join(t["content"].split())) for t in found] == [
        (1, "Esta Ley entrará en vigor el 1o. de abril de 1996."),
        (
            1,
            "El presente Decreto entrará en vigor en 2002, según las"
            " disposiciones transitorias de la Ley anterior.",
        ),
        (2, "En relación con las reformas."),
        (9, "La Auditoría revisará los proyectos."),
        (1, "El presente Decreto entrará en vigor mañana."),
    ]
