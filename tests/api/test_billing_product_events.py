"""Dhanam's product webhook, with requests recorded from the sender.

The envelope names an organization and a customer of Dhanam, never a Janua
user, and a key belongs to a Janua user. So no delivery of it, in any order or
number, may change a key; and a Tezca plan must not be answered as done.
"""

import hashlib
import hmac
import json
from pathlib import Path

import pytest
from rest_framework.test import APIClient

from apps.api import billing_stream_consumer
from apps.api.billing_views import SUBJECT_NOT_PROVEN
from apps.api.models import APIKey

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


def test_a_body_that_was_not_the_one_signed_is_refused(keys):
    body = REQUESTS["created"]["body"].replace("academic", "institutional")

    assert _deliver("created", body=body).status_code == 403
    assert _tiers() == keys


class TestTheEndOfAnotherProductsPlan:
    """It never takes a Tezca key down."""

    BODY = {
        "event": "subscription.cancelled",
        "plan": "avala_institution",
        "user_id": "user_synthetic_09",
    }

    def test_on_the_webhook(self, keys):
        assert _deliver(**_signed(self.BODY)).status_code == 400
        assert _tiers() == keys

    def test_on_the_stream(self, keys):
        billing_stream_consumer._process_event(
            "billing.subscription.cancelled", self.BODY
        )
        assert _tiers() == keys

    def test_a_tezca_plan_still_does(self, keys):
        body = {**self.BODY, "plan": "tezca_institutional"}

        assert _deliver(**_signed(body)).status_code == 200
        assert _tiers() == {**keys, "unrelated": "free_member"}
