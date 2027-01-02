"""
Tests for SearchView: query handling, filters, facets, pagination.

Covers:
  - Search with query returns results
  - Search with filters (tier, state, category, law_type, status)
  - Empty query returns empty results
  - Faceted search returns facet counts
  - Pagination works correctly
  - ES offline returns 503
"""

import uuid
from unittest.mock import MagicMock, patch

import pytest
from django.urls import reverse
from rest_framework.test import APIClient


def _extract_es_kwargs(mock_search):
    """Extract ES search kwargs, handling both body-based (ES 7) and keyword-based (ES 8) calls."""
    kwargs = mock_search.call_args[1]
    if "body" in kwargs:
        return kwargs["body"]
    # ES 8 keyword args: reconstruct a body-like dict
    body = {}
    if "query" in kwargs:
        body["query"] = kwargs["query"]
    if "from_" in kwargs:
        body["from"] = kwargs["from_"]
    elif "from" in kwargs:
        body["from"] = kwargs["from"]
    if "size" in kwargs:
        body["size"] = kwargs["size"]
    if "aggs" in kwargs:
        body["aggs"] = kwargs["aggs"]
    if "sort" in kwargs:
        body["sort"] = kwargs["sort"]
    return body


def _unwrap_bool_query(body):
    """Unwrap the bool query from its function_score and boosting wrappers."""
    query = body["query"]
    if "function_score" in query:
        query = query["function_score"]["query"]
    if "boosting" in query:
        query = query["boosting"]["positive"]
    return query["bool"]


def _build_es_response(hits, total=None, aggregations=None):
    """Helper to build a realistic ES search response."""
    if total is None:
        total = len(hits)
    response = {
        "hits": {
            "total": {"value": total},
            "hits": hits,
        },
    }
    if aggregations is not None:
        response["aggregations"] = aggregations
    return response


def _make_hit(
    doc_id,
    law_id,
    article,
    text,
    score=5.0,
    tier="federal",
    law_type=None,
    state=None,
    category=None,
    status=None,
    highlight=None,
):
    """Helper to build a single ES hit document."""
    source = {
        "law_id": law_id,
        "law_name": f"Ley {law_id}",
        "article": article,
        "text": text,
        "publication_date": "2024-01-01",
        "tier": tier,
        "law_type": law_type,
        "state": state,
        "municipality": None,
        "hierarchy": [],
        "book": None,
        "title": None,
        "chapter": None,
    }
    if category:
        source["category"] = category
    if status:
        source["status"] = status

    hit = {
        "_id": doc_id,
        "_score": score,
        "_source": source,
    }
    if highlight:
        hit["highlight"] = highlight
    else:
        hit["highlight"] = {"text": [f"<em>{text[:30]}</em>"]}
    return hit


@pytest.mark.django_db
class TestSearchViewBasic:
    """Basic search query and empty query tests."""

    def setup_method(self):
        self.client = APIClient()

    def test_empty_query_returns_empty_results(self):
        """GET /search/ with no q param returns empty results (not an error)."""
        url = reverse("search")
        response = self.client.get(url)

        assert response.status_code == 200
        data = response.json()
        assert data["results"] == []
        assert data["total"] == 0

    def test_empty_string_query_returns_empty(self):
        """GET /search/?q= (empty string) returns empty results."""
        url = reverse("search")
        response = self.client.get(url, {"q": ""})

        assert response.status_code == 200
        data = response.json()
        assert data["results"] == []
        assert data["total"] == 0

    @patch("apps.api.search_views.es_client")
    def test_search_param_alias(self, mock_es):
        """GET /search/?search=amparo works as alias for ?q=amparo."""
        mock_es.ping.return_value = True
        hits = [
            _make_hit("doc-1", "cpeum", "107", "Juicio de amparo.", score=8.0),
        ]
        mock_es.search.return_value = _build_es_response(
            hits,
            total=1,
            aggregations={
                "by_tier": {"buckets": []},
                "by_category": {"buckets": []},
                "by_status": {"buckets": []},
                "by_law_type": {"buckets": []},
                "by_state": {"buckets": []},
            },
        )

        url = reverse("search")
        response = self.client.get(url, {"search": "amparo"})

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1

    @patch("apps.api.search_views.es_client")
    def test_search_with_query_returns_results(self, mock_es):
        """Search with a valid query returns formatted results."""
        mock_es.ping.return_value = True
        hits = [
            _make_hit(
                "doc-1", "cpeum", "1", "Articulo sobre derechos humanos.", score=8.5
            ),
            _make_hit("doc-2", "cpeum", "2", "Articulo sobre garantias.", score=6.2),
        ]
        mock_es.search.return_value = _build_es_response(
            hits,
            total=2,
            aggregations={
                "by_tier": {"buckets": [{"key": "federal", "doc_count": 2}]},
                "by_category": {"buckets": []},
                "by_status": {"buckets": []},
                "by_law_type": {"buckets": []},
                "by_state": {"buckets": []},
            },
        )

        url = reverse("search")
        response = self.client.get(url, {"q": "derechos"})

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 2
        assert len(data["results"]) == 2

        first = data["results"][0]
        assert first["id"] == "doc-1"
        assert first["law_id"] == "cpeum"
        assert first["article"] == "Art. 1"
        assert "snippet" in first
        assert first["score"] == 8.5

    @patch("apps.api.search_views.es_client")
    def test_search_es_offline_returns_503(self, mock_es):
        """When ES ping fails, returns 503."""
        mock_es.ping.return_value = False

        url = reverse("search")
        response = self.client.get(url, {"q": "derechos"})

        assert response.status_code == 503
        data = response.json()
        assert "offline" in data.get("warning", "").lower()

    @patch("apps.api.search_views.es_client")
    def test_a_law_served_whole_is_cut_in_results(self, mock_es):
        """Its page has all of it; an article is never cut."""
        long_text = "a" * 60_000
        mock_es.search.return_value = _build_es_response(
            [
                _make_hit("x-full_text", "17_nl_1", "full_text", long_text),
                _make_hit("cpeum-123", "cpeum", "123", long_text),
            ],
            aggregations={},
        )

        response = self.client.get(reverse("search"), {"q": "instituto"})

        lengths = [len(r["text"]) for r in response.json()["results"]]
        assert lengths == [50_000, 60_000]


@pytest.mark.django_db
class TestSearchViewFilters:
    """Search filter tests: tier/jurisdiction, state, category, law_type, status."""

    def setup_method(self):
        self.client = APIClient()

    @patch("apps.api.search_views.es_client")
    def test_filter_by_jurisdiction(self, mock_es):
        """Passing jurisdiction=federal adds tier filter to ES query."""
        mock_es.ping.return_value = True
        mock_es.search.return_value = _build_es_response(
            [],
            total=0,
            aggregations={
                "by_tier": {"buckets": []},
                "by_category": {"buckets": []},
                "by_status": {"buckets": []},
                "by_law_type": {"buckets": []},
                "by_state": {"buckets": []},
            },
        )

        url = reverse("search")
        self.client.get(url, {"q": "test", "jurisdiction": "federal"})

        body = _extract_es_kwargs(mock_es.search)
        query_str = str(body)
        assert "federal" in query_str

    @pytest.mark.parametrize(
        ("asked", "stored"),
        [
            ("Jalisco", "Jalisco"),
            ("jalisco", "Jalisco"),
            ("Yucatán", "Yucatán"),
            ("yucatan", "Yucatán"),
            ("ciudad_de_mexico", "Ciudad de México"),
            ("Atlantis", "Atlantis"),
        ],
    )
    @patch("apps.api.search_views.es_client")
    def test_filter_by_state(self, mock_es, asked, stored):
        """A state is looked for under the name that the index stores."""
        mock_es.ping.return_value = True
        mock_es.search.return_value = _build_es_response([], total=0)

        self.client.get(reverse("search"), {"q": "agua", "state": asked})

        query = str(_extract_es_kwargs(mock_es.search))
        assert str({"term": {"state": stored}}) in query
        assert "law_id" not in query

    @pytest.mark.parametrize(
        ("asked", "stored"),
        [
            ("laboral", "labor"),
            ("Constitucional", "constitutional"),
            ("labor", "labor"),
            ("ley", "ley"),
        ],
    )
    @patch("apps.api.search_views.es_client")
    def test_filter_by_category_in_spanish(self, mock_es, asked, stored):
        """The Spanish names that the site sent find the stored category."""
        mock_es.ping.return_value = True
        mock_es.search.return_value = _build_es_response([], total=0)

        self.client.get(reverse("search"), {"q": "agua", "category": asked})

        query = str(_extract_es_kwargs(mock_es.search))
        assert str({"term": {"category": stored}}) in query

    @patch("apps.api.search_views.es_client")
    def test_filter_by_category(self, mock_es):
        """Passing category=ley adds term filter."""
        mock_es.ping.return_value = True
        mock_es.search.return_value = _build_es_response(
            [],
            total=0,
            aggregations={
                "by_tier": {"buckets": []},
                "by_category": {"buckets": []},
                "by_status": {"buckets": []},
                "by_law_type": {"buckets": []},
                "by_state": {"buckets": []},
            },
        )

        url = reverse("search")
        self.client.get(url, {"q": "prueba", "category": "ley"})

        body = _extract_es_kwargs(mock_es.search)
        bool_query = _unwrap_bool_query(body)
        filters = bool_query.get("filter", [])
        assert any(f.get("term", {}).get("category") == "ley" for f in filters)

    @patch("apps.api.search_views.es_client")
    def test_filter_by_law_type(self, mock_es):
        """Passing law_type=legislative adds term filter."""
        mock_es.ping.return_value = True
        mock_es.search.return_value = _build_es_response(
            [],
            total=0,
            aggregations={
                "by_tier": {"buckets": []},
                "by_category": {"buckets": []},
                "by_status": {"buckets": []},
                "by_law_type": {"buckets": []},
                "by_state": {"buckets": []},
            },
        )

        url = reverse("search")
        self.client.get(url, {"q": "prueba", "law_type": "legislative"})

        body = _extract_es_kwargs(mock_es.search)
        bool_query = _unwrap_bool_query(body)
        filters = bool_query.get("filter", [])
        assert any(f.get("term", {}).get("law_type") == "legislative" for f in filters)

    @patch("apps.api.search_views.es_client")
    def test_filter_by_status(self, mock_es):
        """Passing status=vigente adds term filter."""
        mock_es.ping.return_value = True
        mock_es.search.return_value = _build_es_response(
            [],
            total=0,
            aggregations={
                "by_tier": {"buckets": []},
                "by_category": {"buckets": []},
                "by_status": {"buckets": []},
                "by_law_type": {"buckets": []},
                "by_state": {"buckets": []},
            },
        )

        url = reverse("search")
        self.client.get(url, {"q": "prueba", "status": "vigente"})

        body = _extract_es_kwargs(mock_es.search)
        bool_query = _unwrap_bool_query(body)
        filters = bool_query.get("filter", [])
        assert any(f.get("term", {}).get("status") == "vigente" for f in filters)


@pytest.mark.django_db
class TestSearchViewFacets:
    """Faceted search returns aggregation buckets."""

    def setup_method(self):
        self.client = APIClient()

    @patch("apps.api.search_views.es_client")
    def test_facets_returned_in_response(self, mock_es):
        """Search response includes facets from ES aggregations."""
        mock_es.ping.return_value = True
        mock_es.search.return_value = _build_es_response(
            hits=[
                _make_hit("doc-1", "cpeum", "1", "Articulo uno.", score=5.0),
            ],
            total=1,
            aggregations={
                "by_tier": {
                    "buckets": [
                        {"key": "federal", "doc_count": 100},
                        {"key": "state", "doc_count": 50},
                    ]
                },
                "by_category": {
                    "buckets": [
                        {"key": "ley", "doc_count": 80},
                        {"key": "codigo", "doc_count": 70},
                    ]
                },
                "by_status": {
                    "buckets": [
                        {"key": "vigente", "doc_count": 120},
                        {"key": "abrogada", "doc_count": 30},
                    ]
                },
                "by_law_type": {
                    "buckets": [
                        {"key": "legislative", "doc_count": 110},
                    ]
                },
                "by_state": {
                    "buckets": [
                        {"key": "Jalisco", "doc_count": 25},
                        {"key": "Colima", "doc_count": 15},
                    ]
                },
            },
        )

        url = reverse("search")
        response = self.client.get(url, {"q": "articulo"})

        assert response.status_code == 200
        data = response.json()

        assert "facets" in data
        facets = data["facets"]

        # Verify by_tier facet
        assert "by_tier" in facets
        tier_keys = [b["key"] for b in facets["by_tier"]]
        assert "federal" in tier_keys
        assert "state" in tier_keys

        # Verify by_category facet
        assert "by_category" in facets
        cat_keys = [b["key"] for b in facets["by_category"]]
        assert "ley" in cat_keys

        # Verify by_status facet
        assert "by_status" in facets

        # Verify by_state facet
        assert "by_state" in facets
        state_keys = [b["key"] for b in facets["by_state"]]
        assert "Jalisco" in state_keys


@pytest.mark.django_db
class TestSearchViewPagination:
    """Pagination via page and page_size parameters."""

    def setup_method(self):
        self.client = APIClient()

    @patch("apps.api.search_views.es_client")
    def test_default_pagination(self, mock_es):
        """Default page=1, page_size=10 are applied."""
        mock_es.ping.return_value = True
        mock_es.search.return_value = _build_es_response(
            hits=[
                _make_hit(f"doc-{i}", "cpeum", str(i), f"Art {i}.") for i in range(10)
            ],
            total=25,
            aggregations={
                "by_tier": {"buckets": []},
                "by_category": {"buckets": []},
                "by_status": {"buckets": []},
                "by_law_type": {"buckets": []},
                "by_state": {"buckets": []},
            },
        )

        url = reverse("search")
        response = self.client.get(url, {"q": "articulo"})

        data = response.json()
        assert data["page"] == 1
        assert data["page_size"] == 10
        assert data["total"] == 25
        assert data["total_pages"] == 3  # ceil(25/10)

    @patch("apps.api.search_views.es_client")
    def test_custom_page_and_size(self, mock_es):
        """Custom page and page_size are respected."""
        mock_es.ping.return_value = True
        mock_es.search.return_value = _build_es_response(
            hits=[_make_hit("doc-1", "cpeum", "21", "Art 21.")],
            total=50,
            aggregations={
                "by_tier": {"buckets": []},
                "by_category": {"buckets": []},
                "by_status": {"buckets": []},
                "by_law_type": {"buckets": []},
                "by_state": {"buckets": []},
            },
        )

        url = reverse("search")
        response = self.client.get(
            url, {"q": "articulo", "page": "3", "page_size": "20"}
        )

        data = response.json()
        assert data["page"] == 3
        assert data["page_size"] == 20
        assert data["total_pages"] == 3  # ceil(50/20)

        # Verify ES was called with correct offset
        body = _extract_es_kwargs(mock_es.search)
        assert body["from"] == 40  # (3-1) * 20
        assert body["size"] == 20

    @patch("apps.api.search_views.es_client")
    def test_page_size_capped_at_max_for_tier(self, mock_es):
        """page_size > tier max is capped (anon max = 25)."""
        mock_es.ping.return_value = True
        mock_es.search.return_value = _build_es_response(
            hits=[],
            total=0,
            aggregations={
                "by_tier": {"buckets": []},
                "by_category": {"buckets": []},
                "by_status": {"buckets": []},
                "by_law_type": {"buckets": []},
                "by_state": {"buckets": []},
            },
        )

        url = reverse("search")
        response = self.client.get(url, {"q": "test", "page_size": "500"})

        data = response.json()
        assert data["page_size"] == 25
        assert data["max_page_size"] == 25

    @patch("apps.api.search_views.es_client")
    def test_a_page_past_the_window_is_refused_with_a_reason(self, mock_es):
        """Elasticsearch reads 10,000 results. Past them the API answered 500."""
        mock_es.ping.return_value = True

        res = self.client.get(
            reverse("search"), {"q": "ley", "page": 401, "page_size": 25}
        )

        assert res.status_code == 400
        assert "10,000" in res.data["error"]
        mock_es.search.assert_not_called()

    @patch("apps.api.search_views.es_client")
    def test_the_last_page_stops_at_the_window(self, mock_es):
        mock_es.ping.return_value = True
        mock_es.search.return_value = _build_es_response([], total=10_000)

        res = self.client.get(
            reverse("search"), {"q": "ley", "page": 417, "page_size": 24}
        )

        assert res.status_code == 200
        body = _extract_es_kwargs(mock_es.search)
        assert (body["from"], body["size"]) == (9_984, 16)

    @patch("apps.api.search_views.es_client")
    def test_negative_page_defaults_to_1(self, mock_es):
        """Negative page number defaults to page 1."""
        mock_es.ping.return_value = True
        mock_es.search.return_value = _build_es_response(
            hits=[],
            total=0,
            aggregations={
                "by_tier": {"buckets": []},
                "by_category": {"buckets": []},
                "by_status": {"buckets": []},
                "by_law_type": {"buckets": []},
                "by_state": {"buckets": []},
            },
        )

        url = reverse("search")
        response = self.client.get(url, {"q": "test", "page": "-1"})

        data = response.json()
        assert data["page"] == 1


@pytest.mark.django_db
class TestSearchViewZeroResultRescue:
    """Zero-result rescue retries with relaxed query."""

    def setup_method(self):
        self.client = APIClient()

    @patch("apps.api.search_views.es_client")
    def test_zero_result_rescue_retries(self, mock_es):
        """When first search returns 0 results on relevance sort, retry with fuzzy query."""
        mock_es.ping.return_value = True
        empty_aggs = {
            "by_tier": {"buckets": []},
            "by_category": {"buckets": []},
            "by_status": {"buckets": []},
            "by_law_type": {"buckets": []},
            "by_state": {"buckets": []},
        }
        rescued_hit = _make_hit("doc-r", "cpeum", "1", "Articulo rescatado.")
        mock_es.search.side_effect = [
            _build_es_response([], total=0, aggregations=empty_aggs),
            _build_es_response([rescued_hit], total=1, aggregations=empty_aggs),
        ]

        url = reverse("search")
        response = self.client.get(url, {"q": "constitucion"})

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data.get("rescued") is True
        assert mock_es.search.call_count == 2

    @patch("apps.api.search_views.es_client")
    def test_no_rescue_with_date_sort(self, mock_es):
        """Rescue should NOT trigger on non-relevance sorts."""
        mock_es.ping.return_value = True
        empty_aggs = {
            "by_tier": {"buckets": []},
            "by_category": {"buckets": []},
            "by_status": {"buckets": []},
            "by_law_type": {"buckets": []},
            "by_state": {"buckets": []},
        }
        mock_es.search.return_value = _build_es_response(
            [], total=0, aggregations=empty_aggs
        )

        url = reverse("search")
        response = self.client.get(url, {"q": "xyz", "sort": "date_desc"})

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 0
        assert data.get("rescued") is None
        assert mock_es.search.call_count == 1
