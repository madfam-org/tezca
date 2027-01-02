"""``subscribe_webhook`` and ``resend_law_version``: a subscription whose secret nobody reads."""

import hashlib
import hmac
import json
from datetime import date
from io import StringIO
from unittest.mock import MagicMock, patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.api.apikeys import generate_api_key
from apps.api.models import APIKey, Law, LawVersion, WebhookSubscription

pytestmark = pytest.mark.django_db

URL = "https://api.example.com/webhooks/tezca"
SECRET = "not-a-real-secret-" + "x" * 25
VARIABLE = "WEBHOOK_SECRET_EXAMPLE"


@pytest.fixture(autouse=True)
def _world(monkeypatch):
    """Two laws, the secret in the environment, and no DNS."""
    monkeypatch.setenv(VARIABLE, SECRET)
    for module in (
        "apps.api.management.commands.subscribe_webhook",
        "apps.api.utils.url_validation",
    ):
        monkeypatch.setattr(f"{module}.validate_webhook_url", lambda url: None)
    with patch("apps.api.tasks.deliver_webhook.delay"):
        for law_id in ("lft", "cff"):
            Law.objects.create(official_id=law_id, name=law_id.upper(), tier="federal")
        yield


def subscribe(*flags, **changes):
    out = StringIO()
    options = {
        "name": "Example: law changes",
        "email": "ops@example.com",
        "url": URL,
        "events": "version.created",
        "laws": "lft, cff",
        "secret_env": VARIABLE,
        **changes,
    }
    call_command("subscribe_webhook", *flags, stdout=out, stderr=out, **options)
    return out.getvalue()


def test_a_dry_run_writes_nothing():
    assert "Dry run: nothing was written." in subscribe()
    assert not WebhookSubscription.objects.exists()
    assert not APIKey.objects.exists()


def test_it_subscribes_and_never_shows_the_secret_or_the_key():
    with patch(
        "apps.api.management.commands.subscribe_webhook.generate_api_key",
        return_value=("tzk_never-shown", "nevershw", "hash"),
    ):
        out = subscribe("--apply")
    subscription = WebhookSubscription.objects.get()
    assert (subscription.url, subscription.secret) == (URL, SECRET)
    assert subscription.events == ["version.created"]
    assert subscription.law_id_filter == ["lft", "cff"]
    assert subscription.is_active
    assert SECRET not in out
    assert "tzk_" not in out
    assert "nevershw" not in out


def test_nothing_can_sign_in_with_its_key():
    subscribe("--apply")
    key = APIKey.objects.get()
    assert not key.is_active
    assert key.scopes == []
    assert key.tier == "free_member"


def test_a_second_run_changes_the_one_subscription_and_turns_it_on(monkeypatch):
    subscribe("--apply")
    WebhookSubscription.objects.update(is_active=False, failure_count=10)
    monkeypatch.setenv(VARIABLE, "another-" + "y" * 40)

    out = subscribe("--apply", laws="lft")
    assert "turned off, 10 failures" in out
    subscription = WebhookSubscription.objects.get()
    assert subscription.secret == "another-" + "y" * 40
    assert subscription.law_id_filter == ["lft"]
    assert (subscription.is_active, subscription.failure_count) == (True, 0)
    assert APIKey.objects.count() == 1


def test_it_leaves_alone_what_somebody_subscribed_with_their_own_key():
    _, prefix, hashed = generate_api_key()
    key = APIKey.objects.create(
        prefix=prefix, hashed_key=hashed, name="Theirs", owner_email="a@example.com"
    )
    WebhookSubscription.objects.create(
        api_key=key, url=URL, events=["law.updated"], secret="theirs"
    )
    with pytest.raises(CommandError, match="an API key in use"):
        subscribe("--apply")
    assert WebhookSubscription.objects.get().secret == "theirs"


@pytest.mark.parametrize(
    ("value", "why"),
    [
        (None, "is not set"),
        ("", "is not set"),
        ("short", "between 32 and 64"),
        ("z" * 65, "between 32 and 64"),
        ("z" * 40 + "\n", "white space"),
    ],
)
def test_it_refuses_a_secret_that_would_not_work_without_showing_it(
    monkeypatch, value, why
):
    if value is None:
        monkeypatch.delenv(VARIABLE)
    else:
        monkeypatch.setenv(VARIABLE, value)
    with pytest.raises(CommandError, match=why) as refused:
        subscribe("--apply")
    assert not value or value.strip() not in str(refused.value)
    assert not WebhookSubscription.objects.exists()


@pytest.mark.parametrize(
    ("changes", "why"),
    [
        ({"events": "version.created,law.deleted"}, "Unknown events: law.deleted"),
        ({"events": ""}, "none given"),
        ({"laws": "lft,nope"}, "Unknown laws: nope"),
    ],
)
def test_it_refuses_what_tezca_does_not_have(changes, why):
    with pytest.raises(CommandError, match=why):
        subscribe("--apply", **changes)
    assert not WebhookSubscription.objects.exists()


def test_it_refuses_an_address_inside_the_network(monkeypatch):
    from apps.api.management.commands import subscribe_webhook
    from apps.api.utils.url_validation import UnsafeURLError

    def refuse(url):
        raise UnsafeURLError("private network")

    monkeypatch.setattr(subscribe_webhook, "validate_webhook_url", refuse)
    with pytest.raises(CommandError, match="private network"):
        subscribe("--apply")


class TestResend:
    @pytest.fixture(autouse=True)
    def _subscribed(self, _world):
        law = Law.objects.get(official_id="lft")
        for day in (date(2026, 5, 14), date(2024, 1, 1)):
            LawVersion.objects.create(law=law, publication_date=day)
        subscribe("--apply")

    @staticmethod
    def resend(*flags, law_id="lft", url=URL):
        out = StringIO()
        call_command("resend_law_version", *flags, url=url, law_id=law_id, stdout=out)
        return out.getvalue()

    def test_it_sends_nothing_unless_told_to(self):
        with patch("apps.api.tasks.http_requests.post") as post:
            out = self.resend()
        post.assert_not_called()
        assert '"publication_date": "2026-05-14"' in out
        assert "Dry run: nothing was sent." in out

    def test_it_sends_the_latest_version_signed(self):
        with patch("apps.api.tasks.http_requests.post") as post:
            post.return_value = MagicMock(status_code=200)
            out = self.resend("--send")
        assert "Delivered." in out
        body, headers = post.call_args[1]["data"], post.call_args[1]["headers"]
        assert headers["X-Tezca-Event"] == "version.created"
        signature = hmac.new(SECRET.encode(), body.encode(), hashlib.sha256).hexdigest()
        assert headers["X-Tezca-Signature"] == f"sha256={signature}"
        data = json.loads(body)["data"]
        assert (data["law_id"], data["publication_date"]) == ("lft", "2026-05-14")
        assert SECRET not in out

    def test_it_says_when_the_receiver_refuses(self):
        with patch("apps.api.tasks.http_requests.post") as post:
            post.return_value = MagicMock(status_code=401)
            with pytest.raises(CommandError, match="Not delivered: HTTP 401"):
                self.resend("--send")
        assert post.call_count == 1

    @pytest.mark.parametrize(
        ("changes", "why"),
        [
            ({"url": "https://other.example.com/hook"}, "No active subscription"),
            ({"law_id": "lisr"}, "does not ask for lisr"),
            ({"law_id": "cff"}, "no stored version"),
        ],
    )
    def test_it_refuses_what_the_subscription_does_not_cover(self, changes, why):
        with pytest.raises(CommandError, match=why):
            self.resend("--send", **changes)
