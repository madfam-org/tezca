"""GET /api/v1/law-index/ and /law-heads/: every law in one cached, separately throttled response."""

from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.api.law_index_views import (
    LAW_HEAD_FIELDS,
    LAW_HEADS_CACHE_KEY,
    LAW_INDEX_CACHE_KEY,
    LAW_INDEX_CACHE_SECONDS,
    LAW_INDEX_RATE,
    LawIndexThrottle,
)
from apps.api.models import Law

LOCMEM = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "law-index-tests",
    }
}


def _law(official_id: str) -> Law:
    return Law.objects.create(official_id=official_id, name=f"Ley {official_id}")


@pytest.fixture
def real_cache():
    """The suite runs on DummyCache (tests/conftest.py); caching needs a real one."""
    with override_settings(CACHES=LOCMEM):
        cache.clear()
        yield
        cache.clear()


@pytest.mark.django_db
class TestLawIndex:
    def setup_method(self):
        self.client = APIClient()
        self.url = reverse("law-index")

    def test_lists_every_law_with_its_update_time(self):
        for official_id in ["lft", "cpeum", "jalisco_ley_de_aguas"]:
            _law(official_id)
        stamp = datetime(2026, 11, 20, 8, 15, tzinfo=timezone.utc)
        Law.objects.filter(official_id="cpeum").update(updated_at=stamp)

        resp = self.client.get(self.url)

        assert resp.status_code == 200
        assert resp["Content-Type"] == "application/json"
        assert resp["Cache-Control"] == f"public, max-age={LAW_INDEX_CACHE_SECONDS}"
        body = resp.json()
        assert body["count"] == 3
        assert [law[0] for law in body["laws"]] == [
            "cpeum",
            "jalisco_ley_de_aguas",
            "lft",
        ]
        assert body["laws"][0] == ["cpeum", "2026-11-20T08:15:00Z"]
        assert all(law[1].endswith("Z") for law in body["laws"])
        assert body["generated_at"].endswith("Z")

    def test_empty_inventory(self):
        body = self.client.get(self.url).json()
        assert body["count"] == 0
        assert body["laws"] == []

    def test_is_public(self):
        assert self.client.get(self.url).status_code == 200

    def test_does_not_use_the_tier_throttle(self):
        with patch(
            "apps.api.tier_throttles.TieredRateThrottle.allow_request",
            return_value=False,
        ) as tiered:
            resp = self.client.get(self.url)
        assert resp.status_code == 200
        tiered.assert_not_called()


@pytest.mark.django_db
@pytest.mark.usefixtures("real_cache")
class TestLawIndexCache:
    def setup_method(self):
        self.client = APIClient()
        self.url = reverse("law-index")

    def test_second_call_is_served_from_the_cache_without_a_query(self):
        _law("cpeum")
        assert self.client.get(self.url).json()["count"] == 1
        assert cache.get(LAW_INDEX_CACHE_KEY) is not None

        _law("lft")  # not visible until the cached body expires
        with CaptureQueriesContext(connection) as queries:
            body = self.client.get(self.url).json()
        assert body["count"] == 1
        assert not [q for q in queries if "api_law" in q["sql"]]

    def test_rebuilds_after_the_cache_entry_is_gone(self):
        _law("cpeum")
        self.client.get(self.url)
        _law("lft")
        cache.delete(LAW_INDEX_CACHE_KEY)
        assert self.client.get(self.url).json()["count"] == 2

    def test_throttles_per_client_ip_with_its_own_limit(self):
        limit = int(LAW_INDEX_RATE.split("/")[0])
        for _ in range(limit):
            resp = self.client.get(self.url, REMOTE_ADDR="10.0.0.7")
            assert resp.status_code == 200
        blocked = self.client.get(self.url, REMOTE_ADDR="10.0.0.7")
        assert blocked.status_code == 429
        assert "Retry-After" in blocked

        # Another client has its own budget.
        assert self.client.get(self.url, REMOTE_ADDR="10.0.0.8").status_code == 200


def test_throttle_identity_is_the_client_ip():
    class Req:
        META = {"HTTP_X_FORWARDED_FOR": "203.0.113.9, 10.0.0.1", "REMOTE_ADDR": "x"}

    key = LawIndexThrottle().get_cache_key(Req(), None)
    assert key == "throttle_law_index_203.0.113.9"


# ── /law-heads/ ──────────────────────────────────────────────────────────────


@pytest.mark.django_db
class TestLawHeads:
    def setup_method(self):
        self.client = APIClient()
        self.url = reverse("law-heads")

    def test_lists_every_law_with_what_a_page_head_needs(self):
        Law.objects.create(
            official_id="30_75167",
            name="Ley Número 573 de los Derechos de Niñas, Niños y Adolescentes",
            tier="state",
            category="ley",
            state="Veracruz",
            status="vigente",
            source_url="https://example.gob.mx/ley-573.pdf",
        )
        Law.objects.create(
            official_id="cpeum", name="Constitución Política", tier="federal"
        )
        stamp = datetime(2026, 11, 20, 8, 15, tzinfo=timezone.utc)
        Law.objects.filter(official_id="cpeum").update(updated_at=stamp)

        resp = self.client.get(self.url)

        assert resp.status_code == 200
        assert resp["Content-Type"] == "application/json"
        assert resp["Cache-Control"] == f"public, max-age={LAW_INDEX_CACHE_SECONDS}"
        body = resp.json()
        assert body["count"] == 2
        assert body["fields"] == list(LAW_HEAD_FIELDS)
        assert body["generated_at"].endswith("Z")
        rows = [dict(zip(body["fields"], row, strict=True)) for row in body["laws"]]
        assert [row["id"] for row in rows] == ["30_75167", "cpeum"]
        assert rows[0] == {
            "id": "30_75167",
            "updated_at": rows[0]["updated_at"],
            "name": "Ley Número 573 de los Derechos de Niñas, Niños y Adolescentes",
            "short_name": None,
            "tier": "state",
            "category": "ley",
            "state": "Veracruz",
            "status": "vigente",
            "source_url": "https://example.gob.mx/ley-573.pdf",
        }
        assert rows[1]["updated_at"] == "2026-11-20T08:15:00Z"
        assert rows[1]["name"] == "Constitución Política"

    def test_an_empty_column_is_null_not_an_empty_string(self):
        Law.objects.create(
            official_id="lft", name="Ley Federal del Trabajo", category=""
        )
        row = dict(
            zip(
                LAW_HEAD_FIELDS,
                self.client.get(self.url).json()["laws"][0],
                strict=True,
            )
        )
        assert row["category"] is None
        assert row["short_name"] is None
        assert row["source_url"] is None

    def test_every_field_is_a_column_the_detail_endpoint_also_returns(self):
        _law("cpeum")
        detail = self.client.get(reverse("law-detail", args=["cpeum"])).json()
        assert set(LAW_HEAD_FIELDS) - {"updated_at"} <= set(detail)

    def test_empty_inventory(self):
        body = self.client.get(self.url).json()
        assert body["count"] == 0
        assert body["laws"] == []
        assert body["fields"] == list(LAW_HEAD_FIELDS)

    def test_is_public_and_does_not_use_the_tier_throttle(self):
        with patch(
            "apps.api.tier_throttles.TieredRateThrottle.allow_request",
            return_value=False,
        ) as tiered:
            resp = self.client.get(self.url)
        assert resp.status_code == 200
        tiered.assert_not_called()


@pytest.mark.django_db
@pytest.mark.usefixtures("real_cache")
class TestLawHeadsCache:
    def setup_method(self):
        self.client = APIClient()
        self.url = reverse("law-heads")

    def test_second_call_is_served_from_the_cache_without_a_query(self):
        _law("cpeum")
        assert self.client.get(self.url).json()["count"] == 1
        assert cache.get(LAW_HEADS_CACHE_KEY) is not None
        assert cache.get(LAW_INDEX_CACHE_KEY) is None  # its own key

        _law("lft")
        with CaptureQueriesContext(connection) as queries:
            body = self.client.get(self.url).json()
        assert body["count"] == 1
        assert not [q for q in queries if "api_law" in q["sql"]]

    def test_shares_the_law_index_budget_per_client_ip(self):
        limit = int(LAW_INDEX_RATE.split("/")[0])
        index = reverse("law-index")
        for call in range(limit):
            url = self.url if call % 2 else index
            assert self.client.get(url, REMOTE_ADDR="10.0.0.7").status_code == 200
        blocked = self.client.get(self.url, REMOTE_ADDR="10.0.0.7")
        assert blocked.status_code == 429
        assert "Retry-After" in blocked
        assert self.client.get(self.url, REMOTE_ADDR="10.0.0.8").status_code == 200
