"""Article segmentation gaps found by comparing LISR, LIVA, CFF and LGSM with
the Chamber of Deputies' consolidated PDFs (checked 2026-12-11).

Fixture: ``tests/fixtures/federal_parity/federal_headings_excerpt.txt``, a
composite of verbatim line excerpts of the four laws' consolidated texts as
extracted (pdfplumber, page furniture stripped): LIVA «Última Reforma DOF
12-11-2021», CFF «09-04-2026», LISR «13-11-2026». Two lines, «Artículo 1o.
-B.-» and «Artículo 17 -B.-», are the pypdf extraction of the same headings,
which prints a space before the dash. Each block pins one gap:

* «Artículo 1o.-A.-», «1o.-A BIS.-», «1o. -B.-»: the ordinal's full stop sits
  between the number and the letter. Read as «Artículo 1o.», every one of
  them collapsed into ``1o`` (LIVA 1o–5o, CFF 4o.-A/5o.-A, LGSM 8o.-A);
* «18-H BIS / TER / QUÁTER / QUINTUS»: a letter plus a Latin suffix collapsed
  into ``18-H`` (and QUINTUS was not a known suffix);
* «Título V de esta Ley», «Capítulo II Secciones I o II del mismo», «Título IV,
  Capítulo II, Secciones I y II»: wrapped cross-references read as structure
  headings cut LISR 76 and 149 short;
* «Artículo 192 de este Código.»: a wrapped reference opened a bogus Artículo
  192 inside CFF 173 and the real 192 was then dropped as a duplicate;
* «Artículo reformado DOF 18-11-2015, 30-11-2016, 09-12-2019. Derogado DOF
  12-11-2021»: only the first date was removed from LISR 111's text;
* «Sección III» and its caption were appended to LISR 113;
* «DISPOSICIONES DE VIGENCIA TEMPORAL DE LA LEY…» and the decree's «ARTÍCULO
  OCTAVO.» were filed as the text of LISR 215.
"""

from pathlib import Path

import pytest

from apps.parsers.akn_generator_v2 import AkomaNtosoGeneratorV2
from apps.parsers.patterns.articles import compile_article_patterns
from apps.parsers.patterns.metadata import extract_reforms

FIXTURE = (
    Path(__file__).parent.parent
    / "fixtures"
    / "federal_parity"
    / "federal_headings_excerpt.txt"
)


@pytest.fixture(scope="module")
def parsed():
    return AkomaNtosoGeneratorV2().parse_structure_v2(
        FIXTURE.read_text(encoding="utf-8")
    )


@pytest.fixture(scope="module")
def by_number(parsed):
    articles = [e for e in parsed.elements if e["type"] == "article"]
    numbers = [a["number"].rstrip(".") for a in articles]
    assert len(numbers) == len(set(numbers)), f"duplicate numbers: {numbers}"
    return {a["number"].rstrip("."): a for a in articles}


def _number(line):
    """The article number the parser would give ``line``'s heading."""
    for pattern in compile_article_patterns():
        match = pattern.match(line)
        if match:
            suffixes = [g.strip().rstrip(".") for g in match.groups()[1:] if g]
            base = match.group(1).rstrip(".oº° ") if suffixes else match.group(1)
            return "-".join([base] + suffixes) if suffixes else base.rstrip(".")
    return None


class TestHeadings:
    @pytest.mark.parametrize(
        "line, expected",
        [
            ("Artículo 1o.- Están obligadas al pago", "1o"),
            ("Artículo 1o.-A.- Están obligados a efectuar", "1-A"),
            ("Artículo 1o.-A BIS.- Los contribuyentes", "1-A-BIS"),
            ("Artículo 1o. -B.- Para los efectos", "1-B"),
            ("Artículo 4o.-A. Los impuestos y sus accesorios", "4-A"),
            ("Artículo 8º.-A.- El ejercicio social", "8-A"),
            ("Artículo 17 -B.- Para los efectos", "17-B"),
            ("Artículo 29-A. Los comprobantes fiscales", "29-A"),
            ("Artículo 29 -A Bis.  Cuando las autoridades", "29-A-Bis"),
            ("Artículo 32-B Ter. Las entidades financieras", "32-B-Ter"),
            ("Artículo 18-H QUÁTER. Para los efectos", "18-H-QUÁTER"),
            ("Artículo 18-H QUINTUS. Para los efectos", "18-H-QUINTUS"),
            ("Artículo 82-Bis. Las personas morales", "82-Bis"),
            ("Artículo 249 Bis 1.- El procedimiento", "249-Bis 1"),
            ("Artículo 113-E. Los contribuyentes", "113-E"),
            # LSS prints the letter after a space: «Artículo 5 A.».
            ("Artículo 5 A. Para los efectos de esta Ley", "5-A"),
            ("Artículo 286 N. Cuando los documentos", "286-N"),
            ("Artículo 3o. Bis.- Para efectos de esta Ley", "3-Bis"),
        ],
    )
    def test_heading_number(self, line, expected):
        assert _number(line) == expected

    @pytest.mark.parametrize(
        "line, expected",
        [
            # «.-» is a plain heading's delimiter: the «A» opens the sentence.
            ("Artículo 19.- A los contribuyentes que", "19"),
            ("Artículo 5o.- Para que sea acreditable", "5o"),
            ("Artículo 5 A la letra dice", "5"),
        ],
    )
    def test_delimiter_then_capital_is_not_a_letter_suffix(self, line, expected):
        assert _number(line) == expected

    @pytest.mark.parametrize(
        "line",
        [
            "Artículo 192 de este Código.",
            "Artículo 145 de este Código, cuando los",
            "Artículo 27, fracción V, de la Ley",
            "Artículo 27-A de esta Ley.",
        ],
    )
    def test_wrapped_cross_reference_is_not_a_heading(self, line):
        assert _number(line) is None


class TestSegmentation:
    def test_every_article_of_the_excerpt_is_its_own(self, by_number):
        assert list(by_number) == [
            "1o",
            "1-A",
            "1-A-BIS",
            "1-B",
            "18-H-BIS",
            "18-H-TER",
            "18-H-QUÁTER",
            "18-H-QUINTUS",
            "17-B",
            "26-A",
            "76",
            "111",
            "112",
            "113",
            "149",
            "173",
            "174",
            "215",
        ]

    def test_lettered_text_is_its_own(self, by_number):
        assert by_number["1-A"]["content"].startswith(
            "Artículo 1o.-A.- Están obligados a efectuar la retención"
        )
        assert by_number["1-A-BIS"]["content"].startswith(
            "Artículo 1o.-A BIS.- Los contribuyentes residentes en México"
        )
        assert "dación en pago" not in by_number["1o"]["content"]

    def test_wrapped_titulo_reference_does_not_cut_the_article(self, by_number):
        content = by_number["76"]["content"]
        assert "Título V de esta Ley o de los pagos efectuados" in content
        assert content.rstrip().endswith("a las citadas instituciones de crédito.")

    def test_wrapped_capitulo_reference_after_mid_sentence(self, by_number):
        content = by_number["149"]["content"]
        assert "Capítulo II Secciones I o II del mismo" in content
        assert "II. 10% para gastos de instalación." in content

    def test_titulo_capitulo_reference_with_comma(self, by_number):
        assert "Título IV, Capítulo II, Secciones I y II" in (
            by_number["26-A"]["content"]
        )

    def test_wrapped_articulo_reference_does_not_open_an_article(self, by_number):
        content = by_number["173"]["content"]
        assert "Artículo 192 de este Código." in content
        assert content.rstrip().endswith("que se hubieren hecho valer.")
        assert "192" not in by_number

    def test_multi_date_reform_note_is_removed(self, by_number):
        assert by_number["111"]["content"].strip() == "Artículo 111. Se deroga."
        assert by_number["111"]["derogated"]

    def test_section_heading_and_caption_end_the_article(self, by_number):
        content = by_number["113"]["content"]
        assert "Sección III" not in content
        assert "plataformas tecnológicas" not in content

    def test_decree_provisions_are_not_the_last_article(self, by_number, parsed):
        content = by_number["215"]["content"]
        assert "cuando entren en liquidación." in content
        assert "VIGENCIA TEMPORAL" not in content
        assert "ARTÍCULO OCTAVO" not in content
        assert any("decree heading" in w for w in parsed.warnings)

    def test_transitorios_still_parsed(self, parsed):
        transitorios = [e for e in parsed.elements if e["type"] == "transitorio"]
        assert [t["id"] for t in transitorios] == ["trans-1"]


class TestStructureHeadings:
    def test_real_headings_are_still_structure(self):
        text = "\n".join(
            [
                "TÍTULO II",
                "DE LAS PERSONAS MORALES",
                "CAPÍTULO III BIS",
                "De la Enajenación",
                "Artículo 1. Texto.",
                "Capítulo II Bis",
                "Artículo 2. Texto.",
                "Sección Primera",
                "Artículo 3. Texto.",
            ]
        )
        result = AkomaNtosoGeneratorV2().parse_structure_v2(text)
        kinds = [(e["type"], e["number"]) for e in result.elements]
        assert ("title", "II") in kinds
        assert ("chapter", "III") in kinds
        assert ("chapter", "II") in kinds
        assert ("section", "Primera") in kinds or ("section", "PRIMERA") in kinds
        articles = {
            e["number"]: e["content"] for e in result.elements if e["type"] == "article"
        }
        assert articles["1."] == "Artículo 1. Texto."
        assert articles["2."] == "Artículo 2. Texto."


def test_reform_note_with_several_dates_and_actions():
    cleaned, reforms = extract_reforms(
        "Se deroga.\nArtículo reformado DOF 18-11-2015, 30-11-2016, 09-12-2019. "
        "Derogado DOF 12-11-2021\nSiguiente"
    )
    assert "DOF" not in cleaned
    assert "30-11-2016" not in cleaned
    assert reforms[0]["dof_date"] == "18-11-2015"
    assert reforms[0]["full_text"].endswith("Derogado DOF 12-11-2021")
