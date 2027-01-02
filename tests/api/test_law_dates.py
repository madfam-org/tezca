"""The filler date of undated laws never leaves the API, and is never added twice."""

from datetime import date
from unittest.mock import patch

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.api import law_dates
from apps.api.export_views import _law_context
from apps.api.middleware.janua_auth import JanuaUser
from apps.api.models import Law, LawVersion

pytestmark = pytest.mark.django_db
FILLER = "2023-01-01"


def make_law(official_id, *dates):
    law = Law.objects.create(official_id=official_id, name="Ley de Aguas", tier="state")
    for day in dates:
        LawVersion.objects.create(law=law, publication_date=day)
    return law


@pytest.mark.parametrize(
    ("value", "known"),
    [
        (date(2023, 1, 1), None),
        (FILLER, None),
        ("2023-01-01T00:00:00", None),
        (None, None),
        ("", None),
        (date(1960, 1, 24), date(1960, 1, 24)),
        ("2023-01-02", "2023-01-02"),
    ],
)
def test_known_publication_date(value, known):
    assert law_dates.known_publication_date(value) == known


class TestIngest:
    def write(self, law, publication_date):
        return law_dates.get_or_create_version(law, publication_date, defaults={})

    @pytest.mark.parametrize("nothing", [None, "", FILLER])
    def test_an_undated_ingest_does_not_hide_the_dated_version(self, nothing):
        law = make_law("11_1", "1960-01-24")
        version, created = self.write(law, nothing)
        assert (version, created) == (law.versions.get(), False)

    def test_a_date_takes_the_place_of_the_filler(self):
        law = make_law("11_1", FILLER)
        version, created = self.write(law, "1960-01-24")
        assert not created
        assert law.versions.get() == version
        assert law.versions.get().publication_date == date(1960, 1, 24)

    def test_a_new_date_is_a_new_version(self):
        law = make_law("11_1", "1960-01-24")
        assert self.write(law, "2024-05-02")[1]
        assert law.versions.count() == 2

    def test_a_new_law_without_a_date_gets_the_filler(self):
        version, created = self.write(make_law("11_1"), None)
        assert created
        assert version.publication_date == law_dates.UNKNOWN_PUBLICATION_DATE


class TestWhatTheApiSends:
    client = APIClient()

    @pytest.mark.parametrize(("day", "sent"), [(FILLER, None), ("1960-01-24",) * 2])
    @patch("apps.api.law_views.es_client")
    def test_detail(self, es, day, sent):
        es.ping.return_value = False
        make_law("11_1", day)
        law = self.client.get(reverse("law-detail", args=["11_1"])).json()
        assert law["versions"][0]["publication_date"] == sent

    @pytest.mark.parametrize("sort", ["date_desc", "date_asc"])
    def test_the_list_puts_undated_laws_last(self, sort):
        make_law("11_1", FILLER)
        make_law("11_2", "1960-01-24")
        make_law("11_3", "2024-05-02")
        found = self.client.get(reverse("law-list"), {"sort": sort}).json()["results"]
        ids = [law["id"] for law in found]
        dated = ["11_3", "11_2"] if sort == "date_desc" else ["11_2", "11_3"]
        assert ids == [*dated, "11_1"]

    def test_changelog(self):
        make_law("11_1", FILLER)
        user = JanuaUser({"sub": "u", "email": "u@test.com", "tier": "academic"})
        user.scopes, user.allowed_domains, user.api_key_prefix = ["read"], [], ""
        client = APIClient()
        client.force_authenticate(user)
        found = client.get(reverse("changelog"), {"since": "2020-01-01"}).json()
        assert [c["publication_date"] for c in found["changes"]] == [None]

    def test_exports(self):
        undated = _law_context(make_law("11_1", FILLER), [])
        assert "Fecha: sin dato." in undated["notice"]
        dated = _law_context(make_law("11_2", "1960-01-24"), [])
        assert "Publicación: 24 de enero de 1960." in dated["notice"]

    def test_index(self):
        # Not at the top: test_index_laws.py must be the first to import it.
        from apps.api.management.commands.index_laws import _published

        undated, dated = make_law("11_1", FILLER), make_law("11_2", "1960-01-24")
        assert _published(undated.versions.get()) is None
        assert _published(dated.versions.get()) == "1960-01-24"

    def test_webhook(self):
        with patch("apps.api.webhooks.dispatch_webhook_event") as send:
            make_law("11_1", date(2023, 1, 1))
        (sent,) = [c.args[1] for c in send.call_args_list if c.args[0][:7] == "version"]
        assert sent["publication_date"] == ""


class TestSearch:
    def search(self, es, **params):
        es.ping.return_value = True
        es.search.return_value = {
            "hits": {
                "total": {"value": 2},
                "hits": [
                    {
                        "_id": law_id,
                        "_score": 1.0,
                        "_source": {
                            "law_id": law_id,
                            "article": "1",
                            "text": "agua",
                            "publication_date": day,
                        },
                    }
                    for law_id, day in (("11_1", FILLER), ("11_2", "1960-01-24"))
                ],
            }
        }
        found = APIClient().get(reverse("search"), {"q": "agua", **params}).json()
        return found["results"], es.search.call_args.kwargs

    @patch("apps.api.search_views.es_client")
    def test_results_carry_only_known_dates(self, es):
        results, _ = self.search(es)
        assert [r["date"] for r in results] == [None, "1960-01-24"]

    @pytest.mark.parametrize(
        "date_range", ["this_year", "last_year", "last_5_years", "older"]
    )
    @patch("apps.api.search_views.es_client")
    def test_a_date_filter_leaves_undated_laws_out(self, es, date_range):
        _, sent = self.search(es, date_range=date_range, sort="date_desc")
        assert law_dates.ONLY_DATED in sent["query"]["bool"]["filter"]

    @patch("apps.api.search_views.es_client")
    def test_without_a_date_filter_they_stay(self, es):
        _, sent = self.search(es, date_range="all", sort="date_desc")
        assert law_dates.ONLY_DATED not in sent["query"]["bool"].get("filter", [])

    @pytest.mark.parametrize("order", ["asc", "desc"])
    @patch("apps.api.search_views.es_client")
    def test_sorted_by_date_they_go_last(self, es, order):
        _, sent = self.search(es, sort=f"date_{order}")
        undated_last, by_date = sent["sort"]
        assert undated_last["_script"]["order"] == "asc"
        # 2023-01-01T00:00:00Z
        params = undated_last["_script"]["script"]["params"]
        assert params == {"filler": 1672531200000}
        assert by_date == {"publication_date": {"order": order}}
