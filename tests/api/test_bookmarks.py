"""Favourite laws kept in the account (ruling TZS-5)."""

from unittest.mock import patch

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.api.middleware.janua_auth import JanuaUser
from apps.api.models import Law, UserPreference
from apps.api.preference_views import MAX_BOOKMARKS

pytestmark = pytest.mark.django_db
DAY = "2027-01-01T00:00:00+00:00"


@pytest.fixture
def client():
    user = JanuaUser({"sub": "ana", "email": "ana@test.com", "tier": "community"})
    with patch(
        "apps.api.middleware.combined_auth.CombinedAuthentication.authenticate",
        return_value=(user, "a-token"),
    ):
        yield APIClient()


def change(client, **body):
    return client.patch(reverse("user-bookmarks"), body, format="json")


def test_gives_each_law_with_its_name_and_its_day(client):
    Law.objects.create(official_id="lisr", name="Ley del ISR")
    UserPreference.objects.create(
        janua_user_id="ana",
        # An older row holds only the id, and a law can be gone.
        bookmarks=["lisr", {"id": "gone", "bookmarkedAt": DAY}],
    )
    assert client.get(reverse("user-bookmarks")).json() == {
        "bookmarks": ["lisr", "gone"],
        "laws": [
            {"id": "lisr", "name": "Ley del ISR", "bookmarkedAt": None},
            {"id": "gone", "name": None, "bookmarkedAt": DAY},
        ],
    }
    preferences = client.get(reverse("user-preferences")).json()
    assert preferences["bookmarks"] == ["lisr", "gone"]


def test_joins_the_list_of_a_browser_and_loses_nothing(client):
    change(client, action="add", law_id="lisr")
    answer = change(
        client,
        action="join",
        laws=[
            {"id": "lft", "bookmarkedAt": DAY},
            {"id": "lisr", "bookmarkedAt": DAY},
            {"id": ""},
            7,
        ],
    )
    assert answer.json()["bookmarks"] == ["lisr", "lft"]
    stored = UserPreference.objects.get(janua_user_id="ana").bookmarks
    assert stored[1] == {"id": "lft", "bookmarkedAt": DAY}
    assert stored[0]["bookmarkedAt"] != DAY


def test_reading_writes_nothing(client):
    assert client.get(reverse("user-bookmarks")).json()["laws"] == []
    assert not UserPreference.objects.exists()


@pytest.mark.parametrize(
    "body",
    [
        {"action": "join"},
        {"action": "add"},
        {"action": "add", "law_id": "x" * 201},
        {"action": "join", "laws": [str(n) for n in range(MAX_BOOKMARKS + 1)]},
    ],
)
def test_refuses_what_is_not_a_change(client, body):
    assert change(client, **body).status_code == 400
