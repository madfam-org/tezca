"""Re-indexing a legacy XML recovers letter-suffixed article ids.

XMLs built by the Feb-2026 parser serialised «Artículo 1o.-A.-» as
``<num>Artículo 1o.</num>`` and «Artículo 113-E.» as ``<num>Artículo
113</num>``, keeping the full heading at the start of the text. Indexed, they
all derived the base id and overwrote each other in Elasticsearch: on
2026-12-11 ``liva/1o`` served the text of 1o.-C and ``lisr/113`` the text of
113-J. ``suffixed_id_from_heading`` reads the id back from the heading, so a
re-index of the version in force fixes the ids without a re-parse (LISR's
in-force text cannot be re-parsed from the Chamber's current PDF, which
already carries the reform in force on 01-01-2027).
"""

from unittest.mock import MagicMock

import pytest

from apps.api.transitorios import suffixed_id_from_heading
from tests.pipeline.test_index_laws import Command  # imported under mocked Django

LEGACY_XML = """<?xml version="1.0" encoding="UTF-8"?>
<akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0">
  <act name="law"><body>
    <article id="art-1o"><num>Artículo 1o.</num>
      <paragraph id="p1"><content><p>Artículo 1o.- Están obligadas al pago del impuesto.</p></content></paragraph>
    </article>
    <article id="art-1o"><num>Artículo 1o.</num>
      <paragraph id="p2"><content><p>Artículo 1o.-A.- Están obligados a efectuar la retención.</p></content></paragraph>
    </article>
    <article id="art-1o"><num>Artículo 1o.</num>
      <paragraph id="p3"><content><p>Artículo 1o.-A BIS.- Los contribuyentes residentes en México.</p></content></paragraph>
    </article>
    <article id="art-113"><num>Artículo 113</num>
      <paragraph id="p4"><content><p>Artículo 113. Se deroga.</p></content></paragraph>
    </article>
    <article id="art-113"><num>Artículo 113</num>
      <paragraph id="p5"><content><p>Artículo 113-E. Los contribuyentes personas físicas.</p></content></paragraph>
    </article>
    <article id="art-27"><num>Artículo 27.</num>
      <paragraph id="p6"><content><p>Artículo 27. Las deducciones autorizadas.</p></content></paragraph>
    </article>
  </body></act>
</akomaNtoso>
"""


@pytest.fixture
def command():
    cmd = Command()
    cmd.stdout = MagicMock()
    cmd.stderr = MagicMock()
    cmd.style = MagicMock()
    return cmd


def test_legacy_xml_reindex_gives_each_article_its_own_id(command):
    articles = command.extract_articles_from_xml(LEGACY_XML, "liva")
    by_id = {a["article_id"]: a["text"] for a in articles}
    assert list(by_id) == ["1o", "1-A", "1-A-BIS", "113", "113-E", "27"]
    assert by_id["1-A"] == "Están obligados a efectuar la retención."
    assert by_id["1-A-BIS"] == "Los contribuyentes residentes en México."
    assert by_id["113-E"] == "Los contribuyentes personas físicas."
    assert not any("-dup" in aid for aid in by_id)


@pytest.mark.parametrize(
    "text, derived, expected",
    [
        ("Artículo 1o.-A.- Texto", "1o", "1-A"),
        ("Artículo 5o.-D. Texto", "5o", "5-D"),
        ("Artículo 18-H BIS. Texto", "18", "18-H-BIS"),
        # Already suffixed, or a heading for a different number: unchanged.
        ("Artículo 113-E. Texto", "113-E", "113-E"),
        ("Artículo 28-A. Texto", "27", "27"),
        # A plain heading, or no heading.
        ("Artículo 27. Texto", "27", "27"),
        ("Las deducciones autorizadas", "27", "27"),
        ("", "27", "27"),
    ],
)
def test_suffixed_id_from_heading(text, derived, expected):
    assert suffixed_id_from_heading(text, derived) == expected
