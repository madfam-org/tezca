"""Dhanam's product webhook, with requests recorded from the sender.

These recordings name an organization and a customer of Dhanam, never a Janua
user, and a key belongs to a Janua user. So no delivery of them, in any order
or number, may change a key; and a Tezca plan must not be answered as done.
Events that do name the buyer are in test_key_subscriptions.py.
"""

import hashlib
import hmac
import json
from datetime import timedelta
from pathlib import Path

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.api import billing_stream_consumer
from apps.api.models import APIKey, KeyHolder, KeySubscription
from apps.api.subscriptions import SUBJECT_NOT_PROVEN

CAPTURED = json.loads(
    (
        Path(__file__).parent.parent / "fixtures" / "billing_product_webhooks.json"
    ).read_text()
)
REQUESTS = CAPTURED["requests"]
IDS = CAPTURED["identities"]
TEZCA_REQUESTS = [name for name in REQUESTS if name != "wrong_product"]

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _secret(settings):
    settings.DHANAM_WEBHOOK_SECRET = CAPTURED["secret"]


@pytest.fixture
def keys():
    """Keys that resemble the purchase without being proven to belong to it."""
    common = {"hashed_key": "x", "owner_email": "someone@example.test"}
    rows = {
        "buyer": {"janua_user_id": IDS["buyer_janua_sub"], "tier": "free_member"},
        "same_id_as_customer": {
            "janua_user_id": IDS["dhanam_user"],
            "tier": "free_member",
        },
        "same_email": {"owner_email": IDS["buyer_email"], "tier": "free_member"},
        "same_organization": {"organization": IDS["org_a"], "tier": "essentials"},
        "unrelated": {"janua_user_id": "user_synthetic_09", "tier": "institutional"},
    }
    for i, (name, fields) in enumerate(rows.items()):
        APIKey.objects.create(name=name, prefix=f"syn{i}", **{**common, **fields})
    return _tiers()


def _tiers():
    return dict(APIKey.objects.values_list("name", "tier"))


def _deliver(name=None, body=None, signature=None):
    if name:
        body = body or REQUESTS[name]["body"]
        signature = signature or REQUESTS[name]["headers"]["X-Dhanam-Signature"]
    return APIClient().post(
        "/api/v1/billing/webhook/",
        data=body,
        content_type="application/json",
        HTTP_X_DHANAM_SIGNATURE=signature,
    )


def _signed(body: dict):
    raw = json.dumps(body)
    digest = hmac.new(CAPTURED["secret"].encode(), raw.encode(), hashlib.sha256)
    return {"body": raw, "signature": digest.hexdigest()}


@pytest.mark.parametrize("name", TEZCA_REQUESTS)
def test_a_tezca_event_changes_no_key_and_is_not_answered_as_done(name, keys):
    response = _deliver(name)

    assert response.status_code == 422
    assert response.json()["code"] == SUBJECT_NOT_PROVEN
    assert _tiers() == keys


@pytest.mark.parametrize(
    "sequence",
    [
        ("created", "created"),
        ("created", "created.same_purchase"),
        ("created.answered_503", "created.answered_503.replay"),
        ("created.timed_out", "created.timed_out.replay"),
        ("created", "cancelled", "created.timed_out.replay"),
        ("cancelled", "created"),
        ("created", "cancelled", "repurchased", "cancelled"),
        ("created", "created.other_org"),
    ],
    ids="+".join,
)
def test_no_order_or_repetition_changes_a_key(sequence, keys):
    for name in sequence:
        assert _deliver(name).status_code == 422
    assert _tiers() == keys
    assert not KeySubscription.objects.exists()
    assert not KeyHolder.objects.exists()


def test_the_refusal_is_recorded(keys, caplog):
    _deliver("created")

    event_id = json.loads(REQUESTS["created"]["body"])["id"]
    assert any(
        SUBJECT_NOT_PROVEN in r.message and event_id in r.message
        for r in caplog.records
    )


def test_an_event_without_an_organization_changes_no_key(keys):
    envelope = json.loads(REQUESTS["created"]["body"])
    del envelope["data"]["organization_id"]

    assert _deliver(**_signed(envelope)).status_code == 422
    assert _tiers() == keys


def test_another_products_event_is_ignored(keys):
    response = _deliver("wrong_product")

    assert response.status_code == 200
    assert response.json()["status"] == "ignored"
    assert _tiers() == keys


# What a payment notice of another product may carry about its buyer.
ANOTHER_BUYER = {
    "customer_name": "Persona De Prueba",
    "customer_email": "persona@example.test",
    "tax_id": "XAXX010101000",
    "postal_code": "00000",
}


@pytest.mark.parametrize("plan", ["avala_pro", "voxa_family", "tezcaX_pro", "", None])
@pytest.mark.parametrize(
    "event",
    [
        "subscription.created",
        "subscription.updated",
        "subscription.cancelled",
        "subscription.restored",
        "payment.succeeded",
        "payment.failed",
    ],
)
def test_a_notice_about_another_product_changes_and_keeps_nothing(
    keys, caplog, event, plan
):
    """Whatever the sender sends. The signature is good: one secret serves all."""
    owner = APIKey.objects.first().janua_user_id
    envelope = {
        "type": event,
        "id": "evt_other_product",
        "timestamp": "2026-12-21T12:00:00Z",
        "data": {
            "plan_id": plan,
            "subscription_id": "sub_other_product",
            "buyer_janua_user_id": owner,
            "status": "active",
            **ANOTHER_BUYER,
        },
    }
    with caplog.at_level("DEBUG"):
        response = _deliver(**_signed(envelope))

    assert (response.status_code, response.json()["status"]) == (200, "ignored")
    assert _tiers() == keys
    assert not KeySubscription.objects.exists()
    assert not KeyHolder.objects.exists()
    told = caplog.text + response.content.decode()
    assert not [value for value in (owner, *ANOTHER_BUYER.values()) if value in told]


@pytest.mark.parametrize("plan", ["avala_pro", "", None])
def test_a_trial_of_another_product_extends_no_trial(keys, plan):
    started = timezone.now() - timedelta(days=1)
    ends = started + timedelta(days=3)
    APIKey.objects.update(
        trial_tier="academic", trial_started_at=started, trial_ends_at=ends
    )
    owner = APIKey.objects.first().janua_user_id
    body = {"event": "trial.cc_provided", "plan": plan, "user_id": owner}

    response = _deliver(**_signed(body))

    assert (response.status_code, response.json()["status"]) == (200, "ignored")
    assert not APIKey.objects.exclude(trial_ends_at=ends).exists()
    assert not APIKey.objects.filter(trial_cc_provided=True).exists()


def test_a_body_that_was_not_the_one_signed_is_refused(keys):
    body = REQUESTS["created"]["body"].replace("academic", "institutional")

    assert _deliver("created", body=body).status_code == 403
    assert _tiers() == keys


class TestBodiesWithoutAReference:
    """The older body and the stream cannot say which purchase they are about."""

    BODY = {"plan": "tezca_institutional", "user_id": "user_synthetic_09"}

    @pytest.mark.parametrize(
        "event", ["activated", "upgraded", "cancelled", "downgraded"]
    )
    def test_the_older_body_changes_no_key(self, event, keys):
        body = {**self.BODY, "event": f"subscription.{event}"}

        assert _deliver(**_signed(body)).status_code == 422
        assert _tiers() == keys

    @pytest.mark.parametrize("event", ["created", "cancelled"])
    def test_the_stream_changes_no_key(self, event, keys):
        for plan in ("tezca_institutional", "tezca_essentials", "avala_institution"):
            billing_stream_consumer._process_event(
                f"billing.subscription.{event}", {**self.BODY, "plan": plan}
            )
        assert _tiers() == keys
