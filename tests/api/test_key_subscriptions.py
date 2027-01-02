"""A paid plan reaches the one person whose key it raises, and leaves with them.

Everything goes through the real route, signed. The concurrency tests need a
database with row locks: they run on Postgres (the «Publication commands on
Postgres» job) and are skipped on SQLite.
"""

import hashlib
import hmac
import json
import threading
from datetime import timedelta
from itertools import permutations
from pathlib import Path
from unittest.mock import patch

import pytest
from django.apps import apps as django_apps
from django.core.management import call_command
from django.db import connection, transaction
from django.db.migrations.exceptions import IrreversibleError
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient, APIRequestFactory

from apps.api import subscriptions
from apps.api.apikeys import generate_api_key
from apps.api.middleware.combined_auth import CombinedAuthentication
from apps.api.middleware.janua_auth import JanuaUser
from apps.api.models import APIKey, KeyHolder, KeySubscription

SECRET = "synthetic-shared-secret-not-real"
BUYER = "0b7c1f9e-0000-4000-8000-00000000b001"
OTHER = "0b7c1f9e-0000-4000-8000-00000000b002"
AUTH = "apps.api.middleware.combined_auth.CombinedAuthentication.authenticate"

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _secret(settings):
    settings.DHANAM_WEBHOOK_SECRET = SECRET
    settings.TEZCA_DEPLOYMENT = "managed"


def event(kind, *, at, ref="sub_1", plan="tezca_essentials", buyer=BUYER, **over):
    data = {
        "customer_id": "customer-synthetic",
        "organization_id": "organization-synthetic",
        "subscription_id": ref,
        "plan_id": plan,
        "status": kind,
        "buyer_janua_user_id": buyer,
        **over,
    }
    return {
        "type": f"subscription.{kind}",
        "id": f"evt-{kind}-{ref}-{at}",
        "timestamp": f"2026-12-21T12:{at:02d}:00.000Z",
        "data": {k: v for k, v in data.items() if v is not None},
    }


def send(body):
    raw = json.dumps(body)
    digest = hmac.new(SECRET.encode(), raw.encode(), hashlib.sha256).hexdigest()
    return APIClient().post(
        "/api/v1/billing/webhook/",
        data=raw,
        content_type="application/json",
        HTTP_X_DHANAM_SIGNATURE=digest,
    )


def make_key(name, owner=BUYER, tier="free_member", **fields):
    full, prefix, hashed = generate_api_key()
    APIKey.objects.create(
        name=name,
        prefix=prefix,
        hashed_key=hashed,
        owner_email="someone@example.test",
        janua_user_id=owner,
        tier=tier,
        **fields,
    )
    return full


def tiers():
    return dict(APIKey.objects.values_list("name", "tier"))


@pytest.fixture
def two_people():
    make_key("buyer")
    make_key("other", owner=OTHER)
    make_key("unlinked", owner="", tier="essentials")


def expect(buyer):
    assert tiers() == {
        "buyer": buyer,
        "other": "free_member",
        "unlinked": "essentials",
    }


# ── What a proven event does ────────────────────────────────────────────


def test_a_purchase_raises_the_buyers_key_and_only_theirs(two_people):
    response = send(event("created", at=1))

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "tier": "essentials", "keys_updated": 1}
    expect("essentials")


def test_requests_with_the_key_gain_the_tier_and_lose_it():
    request = APIRequestFactory().get("/", HTTP_X_API_KEY=make_key("buyer"))

    def seen():
        return CombinedAuthentication().authenticate(request)[0].tier

    assert seen() == "free_member"
    send(event("created", at=1))
    assert seen() == "essentials"
    send(event("cancelled", at=2))
    assert seen() == "free_member"


def test_a_cancellation_lowers_it(two_people):
    send(event("created", at=1))
    response = send(event("cancelled", at=2))

    assert response.json()["tier"] == "free_member"
    expect("free_member")


def test_a_cancellation_of_a_recorded_plan_needs_no_buyer(two_people):
    send(event("created", at=1))

    assert send(event("cancelled", at=2, buyer=None)).status_code == 200
    expect("free_member")


def test_a_recorded_plan_ends_even_if_its_plan_name_is_no_longer_known(two_people):
    send(event("created", at=1))

    assert send(event("cancelled", at=2, plan="tezca_renamed")).status_code == 200
    expect("free_member")


@pytest.mark.parametrize("plan", [None, "", "essentials", "avala_institution", 7])
def test_the_reference_is_enough_to_end_a_recorded_plan(two_people, plan):
    send(event("created", at=1))

    assert send(event("cancelled", at=2, plan=plan)).json()["status"] == "ok"
    expect("free_member")


@pytest.mark.parametrize("plan", [None, "", "essentials", "avala_institution", 7])
def test_a_change_to_a_recorded_plan_must_name_a_tezca_plan(two_people, plan):
    send(event("created", at=1))
    response = send(event("updated", at=2, plan=plan))

    assert response.status_code == 422
    assert response.json()["code"] == subscriptions.PLAN_UNKNOWN
    expect("essentials")


def test_a_wrong_signature_ends_nothing(two_people):
    send(event("created", at=1))
    response = APIClient().post(
        "/api/v1/billing/webhook/",
        data=json.dumps(event("cancelled", at=2, buyer=None)),
        content_type="application/json",
        HTTP_X_DHANAM_SIGNATURE="0" * 64,
    )

    assert response.status_code == 403
    expect("essentials")
    assert KeySubscription.objects.get().ended_at is None


PLANS = {
    "tezca_free_member": "free_member",
    "tezca_community": "community",
    "tezca_essentials": "essentials",
    "tezca_academic": "academic",
    "tezca_institutional": "institutional",
    "tezca_madfam": "madfam",
    "tezca_pro": "academic",
    "tezca_essentials_promo": "essentials",
    "tezca_academic_promo": "academic",
    "tezca_institutional_promo": "institutional",
}


def test_every_plan_is_listed_here():
    assert PLANS == subscriptions.PLAN_TO_TIER


@pytest.mark.parametrize("suffix", ["", "_monthly", "_yearly", "_annual"])
@pytest.mark.parametrize("plan, tier", PLANS.items())
def test_every_form_of_a_plan_gives_its_tier(two_people, plan, tier, suffix):
    send(event("created", at=1, plan=plan + suffix))
    expect(tier)


def test_a_plan_change_follows_the_newest_event(two_people):
    send(event("created", at=1))
    send(event("updated", at=3, plan="tezca_academic"))
    expect("academic")

    late = send(event("updated", at=2, plan="tezca_institutional"))
    assert late.json()["reason"] == "not_newer"
    expect("academic")

    send(event("updated", at=4, plan="tezca_essentials"))
    expect("essentials")


def test_a_purchase_before_the_first_key_waits_for_it():
    assert send(event("created", at=1)).json()["keys_updated"] == 0
    assert create_key(BUYER, "free_member") == "essentials"


def test_a_purchase_ends_a_running_trial():
    now = timezone.now()
    make_key(
        "buyer",
        trial_tier="institutional",
        trial_started_at=now,
        trial_ends_at=now + timedelta(days=3),
    )
    send(event("created", at=1))

    key = APIKey.objects.get()
    assert (key.tier, key.trial_tier, key.trial_ends_at) == ("essentials", None, None)
    assert key.trial_started_at == now  # still counts as used


def test_only_an_event_that_changed_something_is_counted(two_people):
    with patch("apps.api.billing_views.track") as track:
        send(event("created", at=1))
        send(event("created", at=1))
        send(event("cancelled", at=2))
        send(event("created", at=3))
        send(event("created", at=4, ref="sub_2", buyer=None))
    assert [call.args for call in track.call_args_list] == [
        (
            BUYER,
            "tier.upgraded",
            {"plan": "tezca_essentials", "new_tier": "essentials", "keys_updated": 1},
        ),
        (
            BUYER,
            "tier.downgraded",
            {"previous_tier": "tezca_essentials", "keys_updated": 1},
        ),
    ]


# ── Order, repetition, repurchase ───────────────────────────────────────


def test_a_repeat_after_the_exit_changes_nothing(two_people):
    purchase = event("created", at=1)
    send(purchase)
    send(event("cancelled", at=2))

    for body in (purchase, event("updated", at=31)):
        response = send(body)
        assert response.status_code == 200
        assert response.json()["reason"] == "subscription_ended"
        expect("free_member")


def test_a_purchase_of_an_ended_reference_is_kept_for_the_sender(two_people):
    """Newer than the end, it may be a repeat: a restore has its own event."""
    send(event("created", at=1))
    send(event("cancelled", at=2))

    for _ in range(2):
        response = send(event("created", at=30))
        assert response.status_code == 422
        assert response.json()["code"] == subscriptions.REFERENCE_ENDED
        expect("free_member")


def test_a_restore_sent_as_a_purchase_is_not_answered_as_done(two_people):
    captured = json.loads(
        (
            Path(__file__).parent.parent / "fixtures" / "billing_product_webhooks.json"
        ).read_text()
    )
    answers = []
    for name in ("created", "cancelled", "restored"):
        body = json.loads(captured["requests"][name]["body"])
        body["data"]["buyer_janua_user_id"] = BUYER
        answers.append(send(body))

    assert [a.status_code for a in answers] == [200, 200, 422]
    assert answers[-1].json()["code"] == subscriptions.REFERENCE_ENDED
    expect("free_member")


def test_a_restored_plan_raises_the_keys_again(two_people):
    send(event("created", at=1))
    send(event("cancelled", at=2))
    expect("free_member")

    restore = event("restored", at=3)
    answer = send(restore).json()
    assert (answer["status"], answer["tier"]) == ("ok", "essentials")
    expect("essentials")

    # A repeat, and the end it undid: neither changes anything.
    assert send(restore).json()["reason"] == "not_newer"
    assert send(event("cancelled", at=2)).json()["reason"] == "restored_since"
    expect("essentials")

    # It still ends like any other plan, and that end is not undone by a repeat.
    send(event("cancelled", at=4))
    expect("free_member")
    assert send(restore).json()["reason"] == "subscription_ended"
    expect("free_member")


def test_a_restore_has_the_same_result_whatever_order_it_arrives_in(two_people):
    """The sender keeps what is refused, so each event is sent until accepted."""
    story = [
        event("created", at=1),
        event("cancelled", at=2),
        event("restored", at=3),
    ]
    for order in permutations(story):
        pending = list(order)
        while pending:
            pending = [body for body in pending if send(body).status_code == 422]
        expect("essentials")
        KeySubscription.objects.all().delete()
        APIKey.objects.filter(janua_user_id=BUYER).update(
            tier="free_member", own_tier=""
        )


def test_a_restore_that_is_not_paid_opens_nothing(two_people):
    send(event("created", at=1))
    send(event("cancelled", at=2))
    response = send(event("restored", at=3, status="past_due"))

    assert response.status_code == 422
    assert response.json()["code"] == subscriptions.NOT_PAID
    expect("free_member")


def test_a_purchase_notice_meets_no_rate_limit(two_people):
    """A sender with many sales at once is one address. The signature is the gate."""
    for _ in range(15):
        assert send(event("created", at=1)).status_code == 200


def test_no_arrival_order_of_one_subscription_leaves_access_behind(two_people):
    story = [
        event("created", at=1),
        event("updated", at=2, plan="tezca_academic"),
        event("cancelled", at=3),
    ]
    for order in permutations(story):
        for body in order:
            send(body)
        for body in order:  # the sender retries what it still holds
            send(body)
        expect("free_member")
        KeySubscription.objects.all().delete()


def test_an_exit_that_arrives_first_closes_the_purchase(two_people):
    assert send(event("cancelled", at=2)).status_code == 200
    assert send(event("created", at=1)).json()["reason"] == "subscription_ended"
    expect("free_member")


def test_an_exit_with_no_recorded_purchase_touches_no_key():
    make_key("buyer", tier="essentials")
    response = send(event("cancelled", at=2))

    assert response.json()["keys_updated"] == 0
    assert KeySubscription.objects.get().ended_at
    assert tiers() == {"buyer": "essentials"}


@pytest.mark.parametrize("late", ["created", "updated"])
def test_late_news_of_an_ended_plan_shows_which_tier_ended(late):
    """The key was made with a token before Tezca heard of the plan."""
    assert create_key(BUYER, "academic") == "academic"
    make_key("community", tier="community")
    make_key("by_hand", tier="institutional")
    if late == "updated":
        send(event("created", at=1))
    send(event("cancelled", at=3))
    response = send(event(late, at=2, plan="tezca_academic"))

    assert response.json()["reason"] == "subscription_ended"
    assert tiers()["new"] == "free_member"
    assert tiers()["by_hand"] == "institutional"
    if late == "created":
        assert tiers()["community"] == "community"


def test_late_news_of_an_open_plan_shows_which_tier_it_had():
    assert create_key(BUYER, "academic") == "academic"
    send(event("created", at=1))
    send(event("updated", at=3))
    late = send(event("updated", at=2, plan="tezca_academic"))

    assert late.json()["reason"] == "not_newer"
    assert tiers() == {"new": "essentials"}


@pytest.mark.parametrize("order", [("free_member", "community"), ("community",) * 2])
def test_the_better_of_two_plans_of_one_rank_counts(two_people, order):
    for i, name in enumerate((order[0], order[1])):
        send(event("created", at=1 + i, ref=f"sub_{i}", plan=f"tezca_{name}"))
    expect("community")
    send(event("created", at=5, ref="sub_9", plan="tezca_free_member"))
    expect("community")


def test_a_repurchase_after_an_exit_is_granted(two_people):
    send(event("created", at=1))
    send(event("cancelled", at=2))
    send(event("created", at=3, ref="sub_2"))
    expect("essentials")

    # leftovers of the first purchase touch nothing
    send(event("cancelled", at=4))
    send(event("created", at=5))
    expect("essentials")

    send(event("cancelled", at=6, ref="sub_2"))
    expect("free_member")


def test_the_late_end_of_a_replaced_plan_keeps_the_new_one(two_people):
    send(event("created", at=1))
    send(event("created", at=2, ref="sub_2", plan="tezca_academic"))
    send(event("cancelled", at=3, ref="sub_1"))
    expect("academic")

    send(event("cancelled", at=4, ref="sub_2"))
    expect("free_member")


def test_an_end_reaches_up_to_the_best_tier_the_plan_ever_gave():
    send(event("created", at=1, plan="tezca_academic"))
    send(event("updated", at=2, plan="tezca_essentials"))
    make_key("at_the_best", tier="academic")
    make_key("above_it", tier="institutional")
    send(event("cancelled", at=3))

    assert tiers() == {"at_the_best": "free_member", "above_it": "institutional"}


def test_ending_the_better_of_two_plans_leaves_the_other(two_people):
    send(event("created", at=1))
    send(event("created", at=2, ref="sub_2", plan="tezca_academic"))
    send(event("cancelled", at=3, ref="sub_2"))
    expect("essentials")


# ── What is not proven ──────────────────────────────────────────────────


@pytest.mark.parametrize(
    "body, code",
    [
        (event("created", at=1, buyer=None), subscriptions.SUBJECT_NOT_PROVEN),
        (event("created", at=1, buyer=""), subscriptions.SUBJECT_NOT_PROVEN),
        (event("created", at=1, buyer=f" {BUYER}"), subscriptions.SUBJECT_NOT_PROVEN),
        (event("created", at=1, buyer=[BUYER]), subscriptions.SUBJECT_NOT_PROVEN),
        (event("created", at=1, buyer="apikey:abcd"), subscriptions.SUBJECT_NOT_PROVEN),
        (event("cancelled", at=1, buyer=None), subscriptions.SUBJECT_NOT_PROVEN),
        (event("created", at=1, ref=None), subscriptions.ORDER_NOT_PROVEN),
        ({**event("created", at=1), "id": None}, subscriptions.ORDER_NOT_PROVEN),
        ({**event("created", at=1), "timestamp": None}, subscriptions.ORDER_NOT_PROVEN),
        (
            {**event("created", at=1), "timestamp": "2026-12-21T12:00:00"},
            subscriptions.ORDER_NOT_PROVEN,
        ),
        (
            {**event("created", at=1), "timestamp": "2026-13-41T12:00:00Z"},
            subscriptions.ORDER_NOT_PROVEN,
        ),
        *(
            (
                {**event(kind, at=1), "timestamp": "2999-01-01T00:00:00Z"},
                subscriptions.ORDER_NOT_PROVEN,
            )
            for kind in ("created", "cancelled")
        ),
        (event("updated", at=1), subscriptions.REFERENCE_UNKNOWN),
        (event("created", at=1, plan="tezca_unknown"), subscriptions.PLAN_UNKNOWN),
        (event("created", at=1, status="past_due"), subscriptions.NOT_PAID),
        (event("created", at=1, status=None), subscriptions.NOT_PAID),
        (event("created", at=1, status={}), subscriptions.NOT_PAID),
        (event("paused", at=1), subscriptions.TYPE_UNSUPPORTED),
        (event("restored", at=1), subscriptions.REFERENCE_UNKNOWN),
    ],
)
def test_what_is_not_proven_is_refused_and_leaves_nothing(two_people, body, code):
    response = send(body)

    assert response.status_code == 422
    assert response.json()["code"] == code
    expect("free_member")
    assert not KeySubscription.objects.exists()
    assert not KeyHolder.objects.exists()


@pytest.mark.parametrize("kind", ["created", "updated", "cancelled", "restored"])
def test_a_recorded_purchase_never_moves_to_someone_else(two_people, kind):
    send(event("created", at=1))
    response = send(event(kind, at=2, buyer=OTHER))

    assert response.status_code == 422
    assert response.json()["code"] == subscriptions.SUBJECT_MISMATCH
    expect("essentials")


def test_a_time_ahead_of_the_clock_does_not_outrank_later_news(two_people):
    send(event("created", at=1))
    ahead = {**event("updated", at=2, plan="tezca_academic")}
    ahead["timestamp"] = (timezone.now() + timedelta(minutes=10)).isoformat()

    assert send(ahead).json()["code"] == subscriptions.ORDER_NOT_PROVEN
    expect("essentials")

    ahead["timestamp"] = (timezone.now() + timedelta(minutes=1)).isoformat()
    assert send(ahead).json()["status"] == "ok"
    expect("academic")


def test_without_a_secret_the_route_answers_as_before(two_people, settings):
    settings.DHANAM_WEBHOOK_SECRET = ""
    response = send(event("created", at=1))

    assert response.status_code == 500
    assert response.json() == {"error": "Webhook not configured"}
    expect("free_member")


# ── The other writers of a key's tier ───────────────────────────────────


def user_of(owner, tier):
    user = JanuaUser({"sub": owner, "email": "someone@example.test"})
    user.tier, user.scopes, user.allowed_domains = tier, [], []
    user.api_key_prefix = ""
    return user


def create_key(owner, token_tier, name="new"):
    with patch(AUTH, return_value=(user_of(owner, token_tier), "token")):
        response = APIClient().post(
            reverse("user-apikey-list-create"), {"name": name}, format="json"
        )
    assert response.status_code == 201
    return response.json()["tier"]


class TestNewKeys:
    def test_without_a_recorded_plan_the_token_decides_as_before(self):
        assert create_key(BUYER, "academic") == "academic"

    def test_a_token_from_before_the_exit_gives_nothing_back(self):
        send(event("created", at=1))
        send(event("cancelled", at=2))
        assert create_key(BUYER, "essentials") == "free_member"

    @pytest.mark.parametrize("offered", ["academic", "institutional", "madfam"])
    def test_once_a_plan_is_recorded_a_token_does_not_decide(self, offered):
        send(event("created", at=1))
        assert create_key(BUYER, offered) == "essentials"
        send(event("cancelled", at=2))
        assert create_key(BUYER, offered, name="later") == "free_member"
        assert tiers() == {"new": "free_member", "later": "free_member"}

    def test_a_key_made_after_a_plan_change_ends_with_the_plan(self):
        send(event("created", at=1, plan="tezca_academic"))
        send(event("updated", at=2, plan="tezca_essentials"))
        assert create_key(BUYER, "academic") == "essentials"
        send(event("cancelled", at=3))
        assert tiers() == {"new": "free_member"}

    def test_a_key_set_by_hand_passes_its_tier_to_a_key_made_with_it(self):
        send(event("created", at=1))
        by_hand = make_key("by_hand", tier="institutional")
        assert self._with_key(by_hand)["tier"] == "institutional"
        send(event("cancelled", at=2))
        assert tiers() == {"by_hand": "institutional", "child": "institutional"}

    def _with_key(self, full):
        response = APIClient().post(
            reverse("user-apikey-list-create"),
            {"name": "child"},
            format="json",
            HTTP_X_API_KEY=full,
        )
        assert response.status_code == 201
        return response.json()

    def test_a_key_made_with_a_key_follows_the_same_person(self):
        send(event("created", at=1))
        child = self._with_key(make_key("buyer", tier="essentials"))
        assert child["tier"] == "essentials"
        self._with_key(child["key"])

        send(event("cancelled", at=2))
        assert set(APIKey.objects.values_list("tier", flat=True)) == {"free_member"}

    def test_a_key_made_during_a_trial_does_not_keep_the_trial(self):
        now = timezone.now()
        full = make_key(
            "buyer",
            trial_tier="academic",
            trial_started_at=now,
            trial_ends_at=now + timedelta(days=3),
        )
        assert self._with_key(full)["tier"] == "free_member"


class TestOperators:
    def _patch(self, key, body):
        user = user_of("operator", "madfam")
        user.claims["is_admin"] = True
        with patch(
            "apps.api.middleware.janua_auth.JanuaJWTAuthentication.authenticate",
            return_value=(user, "token"),
        ):
            return APIClient().patch(
                f"/api/v1/admin/apikeys/{key.prefix}/", body, format="json"
            )

    def test_a_tier_set_by_hand_above_the_plan_is_left_alone(self):
        make_key("by_hand", tier="institutional")
        send(event("created", at=1))
        send(event("cancelled", at=2))
        assert tiers() == {"by_hand": "institutional"}

    def test_a_key_switched_on_again_does_not_bring_the_plan_back(self):
        make_key("buyer", is_active=False)
        send(event("created", at=1))
        send(event("cancelled", at=2))

        assert self._patch(APIKey.objects.get(), {"is_active": True}).status_code == 200
        assert tiers() == {"buyer": "free_member"}

    def test_an_edit_does_not_write_back_the_tier_it_read(self):
        make_key("buyer")
        send(event("created", at=1))
        read = APIKey.objects.get()
        send(event("cancelled", at=2))

        with patch.object(APIKey.objects, "get", return_value=read):
            assert self._patch(read, {"name": "renamed"}).status_code == 200
        assert tiers() == {"renamed": "free_member"}


class TestTheTierOfTheKeyItself:
    """A plan raises a key for a while. Then it returns to the tier it had."""

    @staticmethod
    def _by_operator(name, tier):
        user = user_of("operator", "madfam")
        user.claims["is_admin"] = True
        with patch(
            "apps.api.middleware.janua_auth.JanuaJWTAuthentication.authenticate",
            return_value=(user, "token"),
        ):
            response = APIClient().post(
                "/api/v1/admin/apikeys/",
                {
                    "name": name,
                    "owner_email": "someone@example.test",
                    "janua_user_id": BUYER,
                    "tier": tier,
                },
                format="json",
            )
        assert response.status_code == 201
        return response.json()["key"]

    @pytest.mark.parametrize(
        "own, plan, during",
        [
            ("community", "essentials", "essentials"),
            ("essentials", "academic", "academic"),
            ("free_member", "academic", "academic"),
        ],
    )
    def test_a_key_returns_to_the_lower_tier_it_had(self, own, plan, during):
        make_key("buyer", tier=own)
        send(event("created", at=1, plan=f"tezca_{plan}"))
        assert tiers() == {"buyer": during}
        send(event("cancelled", at=2, plan=f"tezca_{plan}"))
        assert tiers() == {"buyer": own}

    @pytest.mark.parametrize("own", ["community", "essentials", "academic", "madfam"])
    def test_a_tier_an_operator_set_is_always_returned_to(self, own):
        self._by_operator("by_hand", own)
        send(event("created", at=1, plan="tezca_academic"))
        assert tiers() == {"by_hand": "madfam" if own == "madfam" else "academic"}
        send(event("updated", at=2, plan="tezca_essentials"))
        send(event("cancelled", at=3))
        assert tiers() == {"by_hand": own}

    def test_a_plan_below_the_operators_tier_does_not_lower_it(self):
        self._by_operator("by_hand", "academic")
        send(event("created", at=1, plan="tezca_institutional"))
        send(event("updated", at=2, plan="tezca_essentials"))
        assert tiers() == {"by_hand": "academic"}

    def test_an_operators_later_decision_is_the_one_returned_to(self):
        make_key("buyer")
        send(event("created", at=1, plan="tezca_academic"))
        TestOperators()._patch(APIKey.objects.get(), {"tier": "essentials"})
        assert tiers() == {"buyer": "essentials"}
        send(event("updated", at=2, plan="tezca_institutional"))
        send(event("cancelled", at=3))
        assert tiers() == {"buyer": "essentials"}

    def test_the_command_marks_its_tier_as_the_operators(self):
        call_command(
            "provision_api_key", name="cli", email="s@example.test", tier="essentials"
        )
        APIKey.objects.update(janua_user_id=BUYER)
        send(event("created", at=1))
        send(event("cancelled", at=2))
        assert tiers() == {"cli": "essentials"}

    def test_a_tier_the_plan_itself_gave_is_not_returned_to(self):
        """The token named the plan before Tezca heard of the purchase."""
        assert create_key(BUYER, "essentials") == "essentials"
        send(event("created", at=1))
        send(event("cancelled", at=2))
        assert tiers() == {"new": "free_member"}

    @pytest.mark.parametrize("last", ["sub_1", "sub_2"])
    def test_a_tier_another_plan_gave_is_not_returned_to(self, last):
        """The better plan is heard of first, then the one behind the token."""
        assert create_key(BUYER, "essentials") == "essentials"
        send(event("created", at=5, ref="sub_2", plan="tezca_academic"))
        send(event("created", at=1, ref="sub_1"))
        first = {"sub_1": "sub_2", "sub_2": "sub_1"}[last]
        send(event("cancelled", at=6, ref=first))
        send(event("cancelled", at=7, ref=last))
        assert tiers() == {"new": "free_member"}

    def test_late_news_of_another_plan_corrects_the_tier_returned_to(self):
        assert create_key(BUYER, "essentials") == "essentials"
        send(event("created", at=5, ref="sub_2", plan="tezca_academic"))
        send(event("cancelled", at=6, ref="sub_2"))
        send(event("cancelled", at=4, ref="sub_1"))
        send(event("created", at=1, ref="sub_1"))
        assert tiers() == {"new": "free_member"}

    def test_a_key_made_during_a_plan_never_keeps_it(self):
        send(event("created", at=1))
        assert create_key(BUYER, "essentials") == "essentials"
        send(event("updated", at=2, plan="tezca_academic"))
        send(event("cancelled", at=3))
        assert tiers() == {"new": "free_member"}

    def test_a_row_from_before_this_rule_does_not_keep_an_open_plan(self):
        make_key("buyer")
        send(event("created", at=1))
        APIKey.objects.update(own_tier="")
        send(event("updated", at=2, plan="tezca_academic"))
        send(event("cancelled", at=3))
        assert tiers() == {"buyer": "free_member"}

    def test_a_key_made_with_a_key_returns_with_it(self):
        community = make_key("community", tier="community")
        by_hand = self._by_operator("by_hand", "essentials")
        send(event("created", at=1, plan="tezca_academic"))
        for name, full in (("c1", community), ("h1", by_hand)):
            child = TestNewKeys()._with_key(full)
            assert child["tier"] == "academic"
            APIKey.objects.filter(prefix=child["prefix"]).update(name=name)
        send(event("cancelled", at=2))
        assert tiers() == {
            "community": "community",
            "c1": "community",
            "by_hand": "essentials",
            "h1": "essentials",
        }
        assert TestNewKeys()._with_key(community)["tier"] == "community"

    def test_a_second_purchase_returns_to_the_same_tier(self):
        make_key("buyer", tier="community")
        for i in (1, 2):
            send(event("created", at=i * 2, ref=f"s{i}"))
            send(event("cancelled", at=i * 2 + 1, ref=f"s{i}"))
        assert tiers() == {"buyer": "community"}


# ── Going back ──────────────────────────────────────────────────────────


def test_the_exit_is_on_the_key_itself(two_people):
    """The previous build reads only APIKey: what it finds is already lowered."""
    send(event("created", at=1))
    send(event("cancelled", at=2))
    assert APIKey.objects.get(name="buyer").tier == "free_member"


@pytest.mark.parametrize(
    "name, guard",
    [
        ("0040_key_subscriptions", "keep_recorded_exits"),
        ("0041_keysubscription_highest_tier", "keep_recorded_tiers"),
        ("0042_apikey_own_tier", "keep_own_tiers"),
    ],
)
def test_the_record_cannot_be_dropped_by_a_reverse_migration(two_people, name, guard):
    from importlib import import_module

    keep = getattr(import_module(f"apps.api.migrations.{name}"), guard)
    keep(django_apps, None)  # empty: allowed

    send(event("created", at=1))
    send(event("cancelled", at=2))
    with pytest.raises(IrreversibleError):
        keep(django_apps, None)


def test_a_row_from_before_the_column_starts_from_its_recorded_tier():
    from importlib import import_module

    send(event("created", at=1, plan="tezca_academic"))
    KeySubscription.objects.update(highest_tier="")
    migration = import_module("apps.api.migrations.0041_keysubscription_highest_tier")
    migration.start_from_the_recorded_tier(django_apps, None)
    assert KeySubscription.objects.get().highest_tier == "academic"


# ── Real concurrency ────────────────────────────────────────────────────


@pytest.mark.django_db(transaction=True)
class TestAtTheSameTime:
    @pytest.fixture(autouse=True)
    def _row_locks(self):
        if connection.vendor != "postgresql":
            pytest.skip("needs row locks")

    @staticmethod
    def _together(*calls):
        barrier = threading.Barrier(len(calls))
        results, errors = [], []

        def run(call):
            try:
                barrier.wait(timeout=10)
                results.append(call())
            except Exception as exc:  # noqa: BLE001 - reported by the assert below
                errors.append(exc)
            finally:
                connection.close()

        threads = [threading.Thread(target=run, args=(c,)) for c in calls]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=20)
        assert not errors
        return results

    @pytest.mark.parametrize("round_", range(8))
    def test_a_purchase_and_its_exit(self, round_):
        make_key("buyer")
        self._together(
            lambda: send(event("created", at=1)),
            lambda: send(event("cancelled", at=2)),
            lambda: send(event("created", at=3)),
        )
        assert tiers() == {"buyer": "free_member"}
        assert KeySubscription.objects.get().ended_at

    @pytest.mark.parametrize("round_", range(8))
    def test_one_reference_claimed_for_two_people(self, round_):
        make_key("buyer")
        make_key("other", owner=OTHER)
        responses = self._together(
            lambda: send(event("created", at=1)),
            lambda: send(event("created", at=1, buyer=OTHER)),
        )
        assert sorted(r.status_code for r in responses) == [200, 422]
        assert sorted(tiers().values()) == ["essentials", "free_member"]

    @pytest.mark.parametrize("round_", range(8))
    def test_an_old_exit_and_a_repurchase(self, round_):
        make_key("buyer")
        send(event("created", at=1))
        self._together(
            lambda: send(event("cancelled", at=2)),
            lambda: send(event("created", at=3, ref="sub_2")),
        )
        assert tiers() == {"buyer": "essentials"}

    def test_an_exit_waits_for_a_key_being_made(self):
        """Deterministic: the exit starts while the new key is not committed."""
        send(event("created", at=1))
        done = threading.Event()

        def leave():
            try:
                send(event("cancelled", at=2))
                done.set()
            finally:
                connection.close()

        leaving = threading.Thread(target=leave)
        with transaction.atomic():
            assert create_key(BUYER, "essentials") == "essentials"
            leaving.start()
            assert not done.wait(timeout=1)
        leaving.join(timeout=20)

        assert done.is_set()
        assert tiers() == {"new": "free_member"}
