"""``remove_law_id`` takes a retired or wrongly named id out of the corpus."""

import json
from unittest.mock import patch

import pytest
from django.core import serializers
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.api.management.commands import remove_law_id
from apps.api.models import (
    Annotation,
    APIKey,
    CrossReference,
    Law,
    LawVersion,
    UserAlert,
    UserPreference,
    WebhookSubscription,
)

pytestmark = pytest.mark.django_db

REGISTRY = {
    "lda": {"id": "lda", "status": "retired", "duplicate_of": "lagra"},
    "lftaip": {"id": "lftaip", "status": "retired"},
    "lie": {"id": "lie", "status": "active"},
    "lacp": {"id": "lacp", "status": "active"},
}


class FakeES:
    """The four calls the command makes, over a list of article law ids."""

    def __init__(self, articles):
        self.articles, self.laws = list(articles), set(articles)

    def count(self, index, query):
        return {"count": self.articles.count(query["term"]["law_id"])}

    def delete_by_query(self, index, query, **_):
        self.articles = [a for a in self.articles if a != query["term"]["law_id"]]

    def options(self, **_):
        return self

    def delete(self, index, id):
        self.laws.discard(id)


@pytest.fixture
def es():
    fake = FakeES(["lda"] * 3 + ["lagra"] * 3 + ["lie"] * 2 + ["lacp", "laassp"])

    class Registry:
        def get_by_id(self, law_id):
            return REGISTRY.get(law_id)

    with patch.object(remove_law_id, "es_client", fake), patch.object(
        remove_law_id, "LawRegistry", Registry
    ):
        yield fake


@pytest.fixture(autouse=True)
def corpus():
    for law_id in ("lda", "lagra", "lie", "lacp", "laassp", "lftaip"):
        law = Law.objects.create(official_id=law_id, name=f"Ley {law_id}")
        if law_id != "lftaip":
            LawVersion.objects.create(law=law, publication_date="1992-02-26")


@pytest.fixture
def allowed(monkeypatch):
    monkeypatch.setenv("LOCAL_LEGAL_DATA_OPS", "yes")


def reference(source, target):
    return CrossReference.objects.create(
        source_law_slug=source,
        source_article_id="1",
        target_law_slug=target,
        reference_text="la Ley",
        confidence=0.9,
        start_position=0,
        end_position=6,
    )


def test_dry_run_writes_nothing(es, capsys):
    call_command("remove_law_id", law_id="lda")
    out = capsys.readouterr().out
    assert "3 articles in the index: deleted" in out
    assert "nothing was written" in out
    assert Law.objects.filter(official_id="lda").exists()
    assert es.articles.count("lda") == 3


def test_apply_needs_the_guard_variable(es, monkeypatch):
    monkeypatch.delenv("LOCAL_LEGAL_DATA_OPS", raising=False)
    with pytest.raises(CommandError, match="LOCAL_LEGAL_DATA_OPS"):
        call_command("remove_law_id", law_id="lda", apply=True)
    assert Law.objects.filter(official_id="lda").exists()


def test_a_retired_id_leaves_everything_to_the_kept_one(es, allowed):
    to_it, from_it = reference("lft", "lda"), reference("lda", "lft")
    note = Annotation.objects.create(
        janua_user_id="u", law_id="lda", article_id="9", text="nota"
    )
    alert = UserAlert.objects.create(
        janua_user_id="u", law_id="lda", alert_type="law_updated"
    )
    prefs = UserPreference.objects.create(
        janua_user_id="u",
        bookmarks=[{"id": "lda", "name": "Ley Agraria"}, {"id": "lft"}],
        recently_viewed=["lagra", "lda"],
    )
    hook = WebhookSubscription.objects.create(
        api_key=APIKey.objects.create(name="k", prefix="p", hashed_key="h"),
        url="https://example.test/hook",
        events=["law.updated"],
        law_id_filter=["lda"],
        secret="a" * 64,
    )

    call_command("remove_law_id", law_id="lda", apply=True)

    assert not Law.objects.filter(official_id="lda").exists()
    assert es.articles.count("lda") == 0 and "lda" not in es.laws
    assert es.articles.count("lagra") == 3 and "lagra" in es.laws
    for row in (to_it, note, alert, prefs, hook):
        row.refresh_from_db()
    assert to_it.target_law_slug == "lagra"
    assert not CrossReference.objects.filter(pk=from_it.pk).exists()
    assert (note.law_id, alert.law_id) == ("lagra", "lagra")
    assert prefs.bookmarks == [{"id": "lagra", "name": "Ley Agraria"}, {"id": "lft"}]
    assert prefs.recently_viewed == ["lagra"]
    assert hook.law_id_filter == ["lagra"]


def test_the_removed_rows_can_be_loaded_again(es, allowed, capsys):
    call_command("remove_law_id", law_id="lda", apply=True)
    fixture = next(
        line for line in capsys.readouterr().out.splitlines() if line.startswith("[{")
    )
    assert len(json.loads(fixture)) == 2
    for row in serializers.deserialize("json", fixture):
        row.save()
    assert Law.objects.get(official_id="lda").versions.count() == 1


def test_running_it_again_finishes_a_half_done_removal(es, allowed):
    Law.objects.get(official_id="lda").delete()
    call_command("remove_law_id", law_id="lda", apply=True)
    assert es.articles.count("lda") == 0


def test_the_last_copy_of_a_law_is_never_removed(es, allowed):
    """``28`` holds the only text of its law until ``lce`` is ingested."""
    LawVersion.objects.filter(law__official_id="lagra").delete()
    with pytest.raises(CommandError, match="ingest it first"):
        call_command("remove_law_id", law_id="lda", apply=True)

    law = Law.objects.get(official_id="lagra")
    LawVersion.objects.create(law=law, publication_date="1992-02-26")
    es.articles = ["lda"]
    with pytest.raises(CommandError, match="no articles in the index"):
        call_command("remove_law_id", law_id="lda", apply=True)
    assert Law.objects.filter(official_id="lda").exists()


def test_a_live_id_is_refused_without_reset(es, allowed):
    with pytest.raises(CommandError, match="not retired"):
        call_command("remove_law_id", law_id="lie", apply=True)
    with pytest.raises(CommandError, match="not in data/law_registry.json"):
        call_command("remove_law_id", law_id="nope", reset=True)
    with pytest.raises(CommandError, match="without --reset"):
        call_command("remove_law_id", law_id="lda", reset=True)


def test_reset_unlinks_references_to_the_law_it_was_named_as(es, allowed):
    ref = reference("lft", "lie")
    note = Annotation.objects.create(
        janua_user_id="u", law_id="lie", article_id="5", text="nota"
    )
    call_command("remove_law_id", law_id="lie", reset=True, apply=True)
    ref.refresh_from_db()
    note.refresh_from_db()
    assert ref.target_law_slug is None
    assert note.law_id == "lie"  # the text it was written on stays under this id
    assert not Law.objects.filter(official_id="lie").exists()


def test_reset_can_send_them_to_the_id_of_that_law(es, allowed):
    ref = reference("lft", "lacp")
    call_command(
        "remove_law_id", law_id="lacp", reset=True, move_to="laassp", apply=True
    )
    ref.refresh_from_db()
    assert ref.target_law_slug == "laassp"


def test_a_retired_id_with_no_twin_is_unlinked(es, allowed):
    ref = reference("lft", "lftaip")
    call_command("remove_law_id", law_id="lftaip", apply=True)
    ref.refresh_from_db()
    assert ref.target_law_slug is None
