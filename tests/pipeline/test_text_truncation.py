"""
Tests for text truncation behavior during ES indexing.

A law served whole is one document and is cut where Elasticsearch stops
highlighting, with a note that says so; AKN-extracted articles do NOT have this
cap. These tests verify that boundary and document the asymmetry.
"""

from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from apps.api.management.commands.index_laws import Command
from apps.api.models import Law, LawVersion
from apps.parsers.raw_text import RAW_TEXT_CUT_NOTE, RAW_TEXT_MAX

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

AKN_NS = "http://docs.oasis-open.org/legaldocml/ns/akn/3.0"
# index.highlight.max_analyzed_offset, Elasticsearch's default
HIGHLIGHT_LIMIT = 1_000_000


def _make_command() -> Command:
    """Instantiate the management Command with silenced I/O."""
    from django.core.management.color import no_style

    cmd = Command()
    cmd.style = no_style()
    cmd.stdout = MagicMock()
    cmd.stderr = MagicMock()
    return cmd


def _build_akn_xml(article_text: str) -> str:
    """Return minimal AKN XML wrapping *article_text* in a single article."""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<akomaNtoso xmlns="{AKN_NS}">\n'
        '  <act name="test">\n'
        "    <body>\n"
        '      <article eId="art_1">\n'
        "        <num>Articulo 1.</num>\n"
        "        <content>\n"
        f"          <p>{article_text}</p>\n"
        "        </content>\n"
        "      </article>\n"
        "    </body>\n"
        "  </act>\n"
        "</akomaNtoso>"
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.spotcheck
class TestTextTruncation:
    """Verify truncation rules for raw-text vs AKN article indexing."""

    @staticmethod
    def _index(text, **kwargs):
        law = Law.objects.create(
            official_id="test-trunc", name="Ley de Truncamiento", tier="state"
        )
        version = LawVersion.objects.create(
            law=law, publication_date=date(2023, 1, 1), xml_file_path="data/x.txt"
        )
        cmd, es, captured = _make_command(), MagicMock(), []
        es.delete_by_query.return_value = {"deleted": 0}
        with patch(
            "apps.api.management.commands.index_laws.helpers.bulk",
            side_effect=lambda _es, actions: captured.extend(actions),
        ):
            count = cmd._index_raw_text(law, version, text, es=es, **kwargs)
        return count, captured, cmd, es

    # -- 1. Raw text is whole up to the highlight limit ------------------------

    def test_raw_text_over_50k_is_whole(self):
        """`17_nl_86884` has 209,717 characters; only 50,000 would be served."""
        text = "Lineamiento primero. \n" * 9_600

        count, captured, cmd, _ = self._index(text)

        assert count == 1
        assert captured[0]["_source"]["text"] == text
        cmd.stderr.write.assert_not_called()

    def test_raw_text_over_the_highlight_limit_is_cut_and_says_so(self):
        _, captured, cmd, _ = self._index("Renglón del presupuesto.\n" * 50_000)

        text = captured[0]["_source"]["text"]
        assert len(text) < HIGHLIGHT_LIMIT
        assert len(text) > RAW_TEXT_MAX - 100
        assert text.endswith("presupuesto." + RAW_TEXT_CUT_NOTE)
        cmd.stderr.write.assert_called_once()

    def test_a_document_without_line_breaks_is_cut_too(self):
        _, captured, _, _ = self._index("á" * 1_200_000)

        text = captured[0]["_source"]["text"]
        assert text == "á" * RAW_TEXT_MAX + RAW_TEXT_CUT_NOTE

    def test_a_pdf_or_word_file_is_not_served_as_text(self):
        """`9_173552476` showed «%PDF-1.5 …» as the text of the law."""
        count, captured, cmd, _ = self._index("%PDF-1.5\n%\u00e2\u00e3\x00")

        assert count == 0
        assert [doc["_index"] for doc in captured] == ["laws"]  # the name stays
        cmd.stderr.write.assert_called_once()

    def test_pruning_keeps_only_the_whole_text(self):
        _, _, _, es = self._index("Texto.", prune_stale=True)

        query = es.delete_by_query.call_args.kwargs["query"]["bool"]
        assert query["filter"] == [{"term": {"law_id": "test-trunc"}}]
        assert query["must_not"] == [{"ids": {"values": ["test-trunc-full_text"]}}]

    # -- 2. AKN articles are NOT truncated -------------------------------------

    def test_akn_articles_not_truncated(self):
        """extract_articles_from_xml must preserve article text without any cap."""
        long_body = "B" * 60_000  # a long article
        xml = _build_akn_xml(long_body)

        cmd = _make_command()
        articles = cmd.extract_articles_from_xml(xml, "test-akn-no-trunc")

        assert len(articles) == 1
        assert len(articles[0]["text"]) == 60_000, (
            "AKN article text must NOT be truncated -- "
            "only the raw-text fallback path applies a cap"
        )

    # -- 3. Raw-text fallback sets article field to "full_text" -----------------

    def test_full_text_articles_are_raw_fallback(self):
        """_index_raw_text must set the article field to 'full_text'."""
        law = Law.objects.create(
            official_id="test-fulltext-marker",
            name="Ley Marcador",
            tier="federal",
        )
        version = LawVersion.objects.create(
            law=law,
            publication_date=date(2023, 6, 15),
        )

        cmd = _make_command()
        captured_actions: list[dict] = []

        def _capture_bulk(_es, actions):
            captured_actions.extend(actions)

        with patch(
            "apps.api.management.commands.index_laws.helpers.bulk",
            side_effect=_capture_bulk,
        ):
            cmd._index_raw_text(law, version, "contenido de ejemplo", es=MagicMock())

        article_doc = captured_actions[0]
        assert article_doc["_source"]["article"] == "full_text"
        assert article_doc["_id"] == "test-fulltext-marker-full_text"
        assert "raw_text" in article_doc["_source"]["tags"]
