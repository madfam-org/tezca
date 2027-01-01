"""Which copy of a repeated article number keeps it (state and municipal XMLs).

The state files were cut by a parser that opened an article at every line
starting with an ordinal word, and serialised it as ``<num>Artículo N</num>``
with the word still in the text. A recital («PRIMERO.- Que…»), a table row
(«CUARTO DE MÁQUINAS») or a signature («SEGUNDO SECRETARIO») then claims the
number of a real article, and in a law published with its recitals it claims
it FIRST. Recitals also quote whole articles of other laws.

The shapes below are those of 300 stored files read on 2027-01-01.
"""

from unittest.mock import MagicMock

import pytest

from apps.api.transitorios import resolve_article_ids
from tests.pipeline.test_index_laws import Command

AKN = "http://docs.oasis-open.org/legaldocml/ns/akn/3.0"


def _articles(*pairs):
    return [
        {"article_id": number, "is_transitorio": number.startswith("T-"), "text": text}
        for number, text in pairs
    ]


def _resolve(*pairs, warn=None):
    out = resolve_article_ids(_articles(*pairs), True, warn=warn)
    return [(a["article_id"], a["text"]) for a in out]


def _body(first, last):
    return [(str(n), f"Texto del artículo {n}.") for n in range(first, last + 1)]


class TestRecitalsBeforeTheLaw:
    RECITALS = [
        ("1", "PRIMERO.- Que el Constituyente Permanente modificó el texto."),
        ("2", "SEGUNDO.- Que el crecimiento de la población ha provocado."),
        ("3", "TERCERO.- Que el Gobernador del Estado, acorde con el Programa."),
    ]

    def test_the_law_keeps_its_numbers(self):
        served = dict(_resolve(*self.RECITALS, *_body(1, 6)))
        for number in range(1, 7):
            assert served[str(number)] == f"Texto del artículo {number}."

    def test_recitals_stay_readable_outside_the_numbering(self):
        warnings = []
        out = _resolve(*self.RECITALS, *_body(1, 6), warn=warnings.append)
        assert [i for i, _ in out[:3]] == ["1-dup1", "2-dup1", "3-dup1"]
        assert out[0][1].startswith("PRIMERO.- Que el Constituyente")
        assert len(warnings) == 3

    def test_more_recitals_than_articles(self):
        """A recital must not be served as an article the law does not have."""
        words = "PRIMERO SEGUNDO TERCERO CUARTO QUINTO SEXTO".split()
        recitals = [(str(n), f"{w}.- Que…") for n, w in enumerate(words, 1)]
        served = dict(_resolve(*recitals, *_body(1, 3)))
        assert served["3"] == "Texto del artículo 3."
        assert not {"4", "5", "6"} & set(served)

    def test_article_printed_with_the_ordinal_mark(self):
        """«Artículo 1o.» and the recital «PRIMERO» claim the same number."""
        law = [("1o", "Texto uno."), ("2o", "Texto dos."), ("3o", "Texto tres.")]
        served = dict(_resolve(*self.RECITALS, *law))
        assert served["1o"] == "Texto uno."
        assert not {"1", "2", "3"} & set(served)

    def test_transitorios_after_the_law_are_still_recognised(self):
        out = _resolve(
            *self.RECITALS,
            *_body(1, 6),
            ("1", "PRIMERO.- El presente Decreto entrará en vigor mañana."),
            ("2", "SEGUNDO.- Se abroga la ley anterior."),
        )
        assert out[-2:] == [
            ("T-1", "El presente Decreto entrará en vigor mañana."),
            ("T-2", "Se abroga la ley anterior."),
        ]

    def test_through_the_xml_extraction(self):
        nodes = self.RECITALS + _body(1, 4)
        xml = (
            f'<?xml version="1.0" encoding="UTF-8"?><akomaNtoso xmlns="{AKN}">'
            "<act><body>"
            + "".join(
                f'<article id="art-{n}"><num>Artículo {n}</num>'
                f"<content><p>{text}</p></content></article>"
                for n, text in nodes
            )
            + "</body></act></akomaNtoso>"
        )
        command = Command()
        command.stderr = MagicMock()
        served = {
            a["article_id"]: a["text"]
            for a in command.extract_articles_from_xml(xml, "6_25981")
        }
        assert served["1"] == "Texto del artículo 1."
        assert served["3"] == "Texto del artículo 3."


class TestArticlesQuotedBeforeTheLaw:
    def test_quoted_articles_do_not_take_the_laws_numbers(self):
        """Morelos's children's law quotes the UN Convention in its recitals."""
        served = dict(
            _resolve(
                ("2", "Todos los derechos deben ser otorgados a todo niño."),
                ("3", "Toda medida que se adopte respecto del niño."),
                ("7", "Todo niño tiene derecho a un nombre."),
                *_body(1, 9),
            )
        )
        for number in (2, 3, 7):
            assert served[str(number)] == f"Texto del artículo {number}."

    def test_quoted_number_the_law_does_not_have(self):
        quoted = [("4", "Toda persona…"), ("116", "El poder público de los estados…")]
        served = dict(_resolve(*quoted, *_body(1, 9)))
        assert served["4"] == "Texto del artículo 4."
        assert "116" not in served

    def test_quoted_article_one_before_the_laws_own(self):
        """«1 24 | 1 2 4 | 1 2 3…»: every Artículo 1 opens an equally long run."""
        pairs = [
            ("1", "Los Estados Partes en esta Convención se comprometen."),
            ("24", "Todas las personas son iguales ante la ley."),
            ("1", "Las disposiciones de la ley de otro estado."),
            ("2", "Otra disposición de la ley de otro estado."),
            *_body(1, 9),
        ]
        served = dict(_resolve(*pairs))
        assert served["1"] == "Texto del artículo 1."
        assert served["2"] == "Texto del artículo 2."
        assert "24" not in served

    def test_another_law_with_gaps_before_the_law(self):
        """The law's copies come from one printing, not from a mix of both."""
        other = [(str(n), f"Ley anterior, {n}.") for n in (1, 4, 5, 7, 9)]
        served = dict(_resolve(*other, *_body(1, 9)))
        for number in range(1, 10):
            assert served[str(number)] == f"Texto del artículo {number}."

    def test_misprinted_number_inside_the_law(self):
        """«1 2 3 10 4 … 10»: the copy in its place in the order keeps 10."""
        pairs = _body(1, 3) + [("10", "Mal numerado.")] + _body(4, 12)
        assert dict(_resolve(*pairs))["10"] == "Texto del artículo 10."


class TestWordsInsideTheLaw:
    @pytest.mark.parametrize(
        "number,row",
        [
            ("4", "CUARTO DE MÁQUINAS, POR PIEZA DE 2 A 5 S.M.G.V."),
            ("5", "QUINTAS, FINCAS PARA EVENTOS SOCIALES"),
        ],
    )
    def test_a_table_row_gives_way_to_the_article(self, number, row):
        pairs = _body(1, 3) + [(number, row)] + _body(4, 9)
        assert dict(_resolve(*pairs))[number] == f"Texto del artículo {number}."

    def test_a_table_of_contents_gives_way_to_the_article(self):
        """An index line leaves only the page number as the article's text."""
        index = [(str(n), str(7 + n)) for n in range(1, 6)]
        served = dict(_resolve(*index, *_body(1, 5)))
        assert served["4"] == "Texto del artículo 4."

    def test_a_part_heading_beside_articles_with_the_ordinal_mark(self):
        """Civil codes: «PRIMERA PARTE» was served as Artículo 1, next to «1o»."""
        out = _resolve(
            ("1o", "La ley es igual para todos."),
            ("2o", "La capacidad jurídica es igual."),
            ("3", "Las leyes obligan."),
            ("1", "PRIMERA PARTE De las obligaciones en general"),
            ("4", "Si la ley fija el día."),
        )
        assert [i for i, _ in out] == ["1o", "2o", "3", "1-dup1", "4"]

    def test_transitorio_when_the_file_lost_the_article(self):
        """Without Artículo 1, «PRIMERA.- Remítase…» was served in its place."""
        out = _resolve(
            *_body(2, 9),
            ("1", "PRIMERA.- Remítase la presente Ley al Ejecutivo."),
            ("2", "SEGUNDA.- La presente Ley entrará en vigor mañana."),
        )
        assert [i for i, _ in out[-2:]] == ["T-1", "T-2"]


class TestWhatDoesNotChange:
    def test_first_copy_keeps_the_number_when_both_fit(self):
        """A reform list after the law repeats its numbers; the law keeps them."""
        reforms = [("2", "Se reforma en Decreto 189."), ("6", "Se reforma en 006.")]
        served = dict(_resolve(*_body(1, 9), *reforms))
        assert served["2"] == "Texto del artículo 2."
        assert served["2-dup1"] == "Se reforma en Decreto 189."

    def test_reform_notes_longer_than_the_law(self):
        """Nuevo León lists the reforms under the numbers they changed."""
        law = [("3", "El Observatorio es un órgano."), ("27", "Son requisitos.")]
        note = "Se adiciona, en Decreto No. 277, publicado en el Periódico Oficial."
        notes = [(str(n), note) for n in (1, 3, 7, 20, 27)]
        served = dict(_resolve(*law, *notes))
        assert served["3"] == "El Observatorio es un órgano."
        assert served["27"] == "Son requisitos."

    def test_repealed_article_keeps_its_number_inside_the_law(self):
        repealed = "Derogado, por Decreto No. 12, publicado en el Periódico Oficial."
        pairs = [*_body(1, 4), ("5", repealed), *_body(6, 9), ("2", "Otra copia.")]
        assert dict(_resolve(*pairs))["5"] == repealed

    def test_file_with_several_whole_laws_keeps_the_first(self):
        """Eight Yucatán towns in one record; each law starts again at 1."""
        second = [(str(n), f"Otro municipio, {n}.") for n in range(1, 13)]
        served = dict(_resolve(*_body(1, 10), *second))
        assert served["1"] == "Texto del artículo 1."
        assert served["10"] == "Texto del artículo 10."

    def test_law_printed_twice_serves_the_first_printing(self):
        second = [(n, f"Segunda impresión. {t}") for n, t in _body(1, 9)]
        served = dict(_resolve(*_body(1, 9), *second))
        for number in range(1, 10):
            assert served[str(number)] == f"Texto del artículo {number}."

    def test_instrument_numbered_in_words_keeps_its_numbers(self):
        """A decree numbered PRIMERO… that quotes one article of another law."""
        words = "PRIMERO SEGUNDO TERCERO CUARTO QUINTO".split()
        decree = [(str(n), f"{w}.- Se aprueba…") for n, w in enumerate(words, 1)]
        out = _resolve(*decree, ("4", "El impuesto se causará así."))
        assert out[:5] == decree

    def test_ordinal_instruments_without_digits_are_untouched(self):
        pairs = _articles(("Primera", "Objeto."), ("Segunda", "Sujetos."))
        assert resolve_article_ids(pairs, False) == pairs

    def test_an_article_is_never_lost(self):
        pairs = TestRecitalsBeforeTheLaw.RECITALS + _body(1, 6) + _body(2, 3)
        out = _resolve(*pairs)
        assert len(out) == len(pairs)
        assert len({i for i, _ in out}) == len(pairs)
