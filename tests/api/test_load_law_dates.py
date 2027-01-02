"""``load_law_dates`` gives state laws the date and the status of the catalogue."""

import io
import json
from datetime import date
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.api.management.commands import load_law_dates
from apps.api.models import Law, LawVersion
from apps.api.storage import LocalStorageBackend

pytestmark = pytest.mark.django_db

MANIFEST = "ops-staging/state-laws.jsonl"
RECORDS = [
    ("11_1", "24 de Enero de 1960", "Abrogado"),
    ("11_2", "2 de Mayo de 2019", "Vigente"),
    ("11_3", "00 de de 0000", "Abrogado"),
    ("11_4", "3 de Marzo de 2001", "Abrogado"),  # dated already
    ("11_5", "3 de Marzo de 2001", "Abrogado"),  # two versions
    ("99_9", "3 de Marzo de 2001", "Abrogado"),  # not in the database
]


class FakeES:
    """Runs the update as the script does, over ``{index: {law_id: source}}``."""

    def __init__(self, law_ids):
        self.fail = False
        self.laws = {i: {"publication_date": "2023-01-01"} for i in law_ids}
        self.articles = {i: {"publication_date": "2023-01-01"} for i in law_ids}

    def options(self, **_):
        return self

    def update_by_query(self, index, query, script, refresh):
        ((field, ids),) = query["terms"].items()
        assert field == {"laws": "_id", "articles": "law_id"}[index]
        assert field in script["source"]
        for law_id in ids:
            change = script["params"]["laws"][law_id]
            doc = getattr(self, index)[law_id]
            if change["date"]:
                doc["publication_date"] = change["date"]
            if change["status"]:
                doc["status"] = change["status"]
        return {"failures": ["full"] if self.fail else []}


@pytest.fixture
def es(tmp_path, monkeypatch):
    storage = LocalStorageBackend(tmp_path)
    lines = [
        json.dumps({"id": i, "publication_date": day, "law_status": status})
        for i, day, status in RECORDS
    ]
    storage.put(MANIFEST, "\n".join(lines).encode())
    dates = {"11_4": ["1999-01-01"], "11_5": ["2023-01-01", "2024-01-01"]}
    ids = [record[0] for record in RECORDS[:-1]]
    for law_id in ids:
        law = Law.objects.create(
            official_id=law_id, name="Ley", tier="state", status="unknown"
        )
        for day in dates.get(law_id, ["2023-01-01"]):
            LawVersion.objects.create(law=law, publication_date=day)
    fake = FakeES(ids)
    monkeypatch.setattr(load_law_dates, "es_client", fake)
    monkeypatch.setattr(load_law_dates, "get_storage_backend", lambda: storage)
    return fake


def run(*args):
    out = io.StringIO()
    call_command("load_law_dates", "--manifest", MANIFEST, *args, stdout=out)
    return out.getvalue()


def state():
    return {
        law.official_id: (
            [str(v.publication_date) for v in law.versions.all()],
            law.status,
        )
        for law in Law.objects.order_by("official_id")
    }


LOADED = {
    "11_1": (["1960-01-24"], "abrogada"),
    "11_2": (["2019-05-02"], "unknown"),
    "11_3": (["2023-01-01"], "abrogada"),
    "11_4": (["1999-01-01"], "unknown"),
    "11_5": (["2024-01-01", "2023-01-01"], "unknown"),
}


def test_dry_run_counts_and_writes_nothing(es):
    before = state()
    out = run()
    assert "2 with its date" in out
    assert "1 without a usable date" in out
    assert "2 marked as repealed" in out
    assert "3 left as it is" in out
    assert "nothing was written" in out
    assert state() == before
    assert es.articles["11_1"] == {"publication_date": "2023-01-01"}


def test_apply_needs_the_guard_variable(es, monkeypatch):
    monkeypatch.delenv("LOCAL_LEGAL_DATA_OPS", raising=False)
    with pytest.raises(CommandError):
        run("--apply")


def test_apply_and_a_second_run(es, monkeypatch):
    monkeypatch.setenv("LOCAL_LEGAL_DATA_OPS", "yes")
    with patch("apps.api.webhooks.dispatch_webhook_event") as webhook:
        run("--apply")
        assert state() == LOADED
        assert "with its date" not in run("--apply")
    assert state() == LOADED
    assert not webhook.called
    for index in (es.articles, es.laws):
        assert index["11_1"] == {
            "publication_date": "1960-01-24",
            "status": "abrogada",
        }
        assert index["11_2"] == {"publication_date": "2019-05-02"}
        assert index["11_3"] == {
            "publication_date": "2023-01-01",
            "status": "abrogada",
        }
        assert index["11_4"] == {"publication_date": "2023-01-01"}


def test_what_the_index_refuses_is_loaded_by_the_next_run(es, monkeypatch):
    monkeypatch.setenv("LOCAL_LEGAL_DATA_OPS", "yes")
    before, es.fail = state(), True
    with pytest.raises(CommandError):
        run("--apply")
    assert state() == before
    es.fail = False
    run("--apply")
    assert state() == LOADED


@pytest.mark.parametrize(
    ("text", "day"),
    [
        ("24 de Enero de 1960", date(1960, 1, 24)),
        (" 5 de diciembre de 2018 ", date(2018, 12, 5)),
        ("00 de de 0000", None),
        ("31 de Febrero de 2001", None),
        ("5 de Mayo de 1216", None),
        ("5 de Mayo de 2916", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_source_date(text, day):
    assert load_law_dates.parse_source_date(text) == day
