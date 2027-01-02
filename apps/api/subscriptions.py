"""
What a paid plan does to a person's API keys.

This is the only module that lets a subscription change `APIKey.tier`. A key
belongs to one person, so an event has to prove who bought, which purchase it
is and that it is news. The contract is in docs/guides/BILLING_EVENTS.md.

Every writer that depends on a person's plan (an event, a new key) first locks
that person's `KeyHolder` row, so two of them never interleave.
"""

import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .models import APIKey, KeyHolder, KeySubscription
from .tier_permissions import TIER_FREE_MEMBER, TIER_RANK, get_effective_tier

logger = logging.getLogger(__name__)

# Map Dhanam plan IDs to Tezca tier names
PLAN_TO_TIER = {
    "tezca_free_member": "free_member",
    "tezca_community": "community",
    "tezca_essentials": "essentials",
    "tezca_academic": "academic",
    "tezca_institutional": "institutional",
    "tezca_madfam": "madfam",
    # Legacy plan alias
    "tezca_pro": "academic",
    # Promotional plan aliases
    "tezca_essentials_promo": "essentials",
    "tezca_academic_promo": "academic",
    "tezca_institutional_promo": "institutional",
}
PLAN_PREFIX = "tezca_"
_INTERVAL_SUFFIX = re.compile(r"_(monthly|yearly|annual)$")

CREATED = "subscription.created"
UPDATED = "subscription.updated"
CANCELLED = "subscription.cancelled"
# A plan that ended and is active again under the same reference.
RESTORED = "subscription.restored"
HANDLED_EVENTS = {CREATED, UPDATED, CANCELLED, RESTORED}

# `data.status` values that may open or change a plan: the sender's plain
# echo of the event type, or a statement that the subscription is active.
PAID_STATUSES = ("created", "updated", "restored", "active")

# Refusal codes. None of them changes anything, and all are answered 422 so
# the sender keeps the event as undelivered.
SUBJECT_NOT_PROVEN = "BILLING_EVENT_SUBJECT_NOT_PROVEN"
SUBJECT_MISMATCH = "BILLING_EVENT_SUBJECT_MISMATCH"
ORDER_NOT_PROVEN = "BILLING_EVENT_ORDER_NOT_PROVEN"
REFERENCE_UNKNOWN = "BILLING_EVENT_REFERENCE_UNKNOWN"
PLAN_UNKNOWN = "BILLING_EVENT_PLAN_UNKNOWN"
NOT_PAID = "BILLING_EVENT_NOT_PAID"
TYPE_UNSUPPORTED = "BILLING_EVENT_TYPE_UNSUPPORTED"
REFERENCE_ENDED = "BILLING_EVENT_REFERENCE_ENDED"

# How far ahead of this clock an event may be dated.
CLOCK_TOLERANCE = timedelta(minutes=5)

# A key made with another key is owned by "apikey:<prefix of that key>".
KEY_OWNER_PREFIX = "apikey:"
_MAX_ID_LENGTH = 255


class EventRefused(Exception):
    """The event does not prove what Tezca needs to act on it."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Outcome:
    """What an accepted event did. `ignored` says why it changed nothing."""

    person: str
    tier: str = ""
    keys_updated: int = 0
    ignored: str = ""


def _rank(tier: str) -> int:
    return TIER_RANK.get(tier, 0)


def is_tezca_plan(plan) -> bool:
    return isinstance(plan, str) and plan.startswith(PLAN_PREFIX)


def concerns_tezca(data: dict) -> bool:
    """A Tezca plan, or a purchase already recorded here whatever plan it names."""
    if is_tezca_plan(data.get("plan_id")):
        return True
    reference = _identifier(data.get("subscription_id"))
    return bool(
        reference and KeySubscription.objects.filter(reference=reference).exists()
    )


def plan_tier(plan) -> str:
    """The tier a plan gives, whatever its billing interval."""
    name = _INTERVAL_SUFFIX.sub("", plan) if isinstance(plan, str) else ""
    tier = PLAN_TO_TIER.get(name)
    if tier is None:
        raise EventRefused(PLAN_UNKNOWN, "The plan is not one Tezca knows")
    return tier


def _identifier(value) -> str:
    """A usable identifier, or "" when the value cannot be one."""
    if not isinstance(value, str) or len(value) > _MAX_ID_LENGTH:
        return ""
    return value if value.strip() == value else ""


def _event_time(value) -> datetime | None:
    try:
        moment = parse_datetime(value) if isinstance(value, str) else None
    except ValueError:
        return None
    return moment if moment and timezone.is_aware(moment) else None


# ── Keys of a person ────────────────────────────────────────────────────


def _keys_of(person: str) -> set[int]:
    """Every key of a person: their own, and those made with one of them."""
    found: set[int] = set()
    owners = [person]
    while owners:
        rows = APIKey.objects.filter(janua_user_id__in=owners).exclude(pk__in=found)
        batch = list(rows.values_list("pk", "prefix"))
        found.update(pk for pk, _ in batch)
        owners = [f"{KEY_OWNER_PREFIX}{prefix}" for _, prefix in batch]
    return found


def person_of(owner: str) -> str:
    """Follow a key made with another key up to the person, or ""."""
    seen = set()
    while owner.startswith(KEY_OWNER_PREFIX) and owner not in seen:
        seen.add(owner)
        parent = APIKey.objects.filter(prefix=owner[len(KEY_OWNER_PREFIX) :]).first()
        owner = parent.janua_user_id if parent else ""
    return "" if owner.startswith(KEY_OWNER_PREFIX) else owner


def _lock(person: str) -> KeyHolder:
    """Take the person's row until the transaction ends."""
    KeyHolder.objects.get_or_create(janua_user_id=person)
    return KeyHolder.objects.select_for_update().get(janua_user_id=person)


def _order(tier: str) -> tuple[int, bool]:
    """`community` and `free_member` share a rank: the default comes last."""
    return _rank(tier), tier != TIER_FREE_MEMBER


def _paid_tier(subscriptions) -> str:
    """The best tier among the subscriptions still open."""
    tiers = [s.tier for s in subscriptions if s.ended_at is None]
    return max(tiers, key=_order, default=TIER_FREE_MEMBER)


def _own_tier(key: APIKey, named: str, first_raise: bool) -> str:
    """
    The tier a key has without a plan.

    What an operator set stands. Any other tier may have come from a token that
    already named a plan, so it is the key's own only if it was there before the
    first plan raised it (`first_raise`: none was open) and no plan of the person
    is heard to give it (`named`, the tier of the event at hand).
    """
    if key.own_tier_by_operator:
        return key.own_tier
    own = key.own_tier or (key.tier if first_raise else TIER_FREE_MEMBER)
    return own if own != named else TIER_FREE_MEMBER


def _set_keys(
    person: str,
    paid: str,
    *,
    named: str,
    ceiling: int,
    above: int = -1,
    first_raise: bool = False,
    clear_trial: bool = False,
) -> int:
    """
    Bring the person's keys to the better of `paid` and the tier of their own.

    A key whose own tier is not known yet is left alone when it ranks over
    `ceiling`, because it got there from somewhere else, or not over `above`.
    Inactive keys are included: one that is switched on again must not bring
    back a tier that ended.

    Scopes stay as they were when the key was made.
    """
    updated = 0
    keys = APIKey.objects.filter(pk__in=_keys_of(person)).order_by("pk")
    for key in keys.select_for_update():
        if not key.own_tier and not above < _rank(key.tier) <= ceiling:
            continue
        was = key.tier
        key.own_tier = _own_tier(key, named, first_raise)
        key.tier = max(key.own_tier, paid, key=_order)
        fields = ["own_tier", "tier"]
        if clear_trial and key.tier == paid:
            key.trial_tier = key.trial_ends_at = None
            key.trial_cc_provided = False
            fields += ["trial_tier", "trial_ends_at", "trial_cc_provided"]
        key.save(update_fields=fields)
        updated += key.tier != was
    return updated


def _hear_late(subscription: KeySubscription, tier: str) -> None:
    """
    Take in news older than what was already applied.

    It cannot change the plan, but it shows a tier the subscription once gave,
    so keys still at that tier come down to what the person has now. The result
    is the one the same events give when they arrive in order.
    """
    subscription.highest_tier = max(subscription.highest_tier, tier, key=_rank)
    subscription.save(update_fields=["highest_tier"])
    now = _paid_tier(subscription.holder.subscriptions.all())
    updated = _set_keys(
        subscription.holder_id, now, named=tier, ceiling=_rank(tier), above=_rank(now)
    )
    logger.info(
        "Late subscription news: reference=%s tier=%s keys_updated=%d",
        subscription.reference,
        now,
        updated,
    )


# ── Events ──────────────────────────────────────────────────────────────


@transaction.atomic
def apply_subscription_event(envelope: dict) -> Outcome:
    """
    Apply one signed event about a Tezca plan, or raise `EventRefused`.

    A refusal leaves nothing behind: the transaction rolls back.
    """
    event = envelope["type"]
    data = envelope["data"]
    subject = _identifier(data.get("buyer_janua_user_id"))
    reference = _identifier(data.get("subscription_id"))

    recorded = (
        KeySubscription.objects.filter(reference=reference).first()
        if reference
        else None
    )
    # Only an end may lean on the person recorded when the plan was opened:
    # it can take access away, never give it.
    person = subject or (recorded.holder_id if recorded and event == CANCELLED else "")
    if not person or person.startswith(KEY_OWNER_PREFIX):
        raise EventRefused(
            SUBJECT_NOT_PROVEN, "The event names no Janua user, so no key was changed"
        )
    if event not in HANDLED_EVENTS:
        raise EventRefused(TYPE_UNSUPPORTED, f"{event} does not change a key")

    event_id = _identifier(envelope.get("id"))
    event_at = _event_time(envelope.get("timestamp"))
    if not reference or not event_id or not event_at:
        raise EventRefused(
            ORDER_NOT_PROVEN,
            "The event needs a subscription_id, an id and a timestamp with offset",
        )
    if event_at > timezone.now() + CLOCK_TOLERANCE:
        raise EventRefused(ORDER_NOT_PROVEN, "The event is dated in the future")
    if event != CANCELLED and data.get("status") not in PAID_STATUSES:
        raise EventRefused(NOT_PAID, "The event does not say the plan is paid")
    # The end of a recorded subscription needs no plan name to be understood.
    ends_recorded = recorded and event == CANCELLED
    tier = recorded.tier if ends_recorded else plan_tier(data.get("plan_id"))

    holder = _lock(person)
    earlier = list(holder.subscriptions.all())
    before = _paid_tier(earlier)
    is_new = False
    if event in (UPDATED, RESTORED):
        subscription = KeySubscription.objects.filter(reference=reference).first()
        if subscription is None:
            raise EventRefused(
                REFERENCE_UNKNOWN, "The subscription was never opened here"
            )
    else:
        subscription, is_new = KeySubscription.objects.get_or_create(
            reference=reference,
            defaults={
                "holder": holder,
                "plan": data.get("plan_id"),
                "tier": tier,
                # An end that arrives first shows no tier the plan ever gave.
                "highest_tier": "" if event == CANCELLED else tier,
                "last_event_id": event_id,
                "last_event_at": event_at,
            },
        )
    if subscription.holder_id != person:
        raise EventRefused(
            SUBJECT_MISMATCH, "The subscription is recorded for another person"
        )

    restored_at = subscription.restored_at
    if event == CANCELLED and restored_at and event_at <= restored_at:
        # The end that the restore undid, repeated or arriving after it.
        return Outcome(person, ignored="restored_since")
    if event == RESTORED and event_at > subscription.last_event_at:
        # Kept even when the end it undoes has not arrived yet.
        subscription.restored_at = event_at
    elif subscription.ended_at is not None:
        if event != CANCELLED and event_at <= subscription.ended_at:
            _hear_late(subscription, tier)
        elif event == CREATED:
            # A restore has its own event, so this may be a repeat written
            # later. Refused, so the sender keeps it.
            raise EventRefused(
                REFERENCE_ENDED, "The subscription ended before this event"
            )
        return Outcome(person, ignored="subscription_ended")
    if event == CREATED and not is_new:
        return Outcome(person, ignored="already_applied")
    if event in (UPDATED, RESTORED) and event_at <= subscription.last_event_at:
        _hear_late(subscription, tier)
        return Outcome(person, ignored="not_newer")

    if event in (UPDATED, RESTORED):
        subscription.ended_at = None
        subscription.plan = data["plan_id"]
        subscription.tier = tier
        subscription.highest_tier = max(subscription.highest_tier, tier, key=_rank)
    elif event == CANCELLED:
        subscription.ended_at = event_at
    subscription.last_event_id = event_id
    subscription.last_event_at = event_at
    subscription.save()

    after = _paid_tier(holder.subscriptions.all())
    updated = 0
    if not (event == CANCELLED and is_new):  # it never raised a key
        ceiling = max(_rank(t) for t in (before, after, subscription.highest_tier))
        updated = _set_keys(
            person,
            after,
            named=tier,
            ceiling=ceiling,
            first_raise=not any(s.ended_at is None for s in earlier),
            clear_trial=event != CANCELLED,
        )
    logger.info(
        "Subscription event applied: %s event=%s reference=%s tier=%s keys_updated=%d",
        event,
        event_id,
        reference,
        after,
        updated,
    )
    return Outcome(person, tier=after, keys_updated=updated)


# ── New keys ────────────────────────────────────────────────────────────


def tiers_for_new_key(person: str, token_tier: str, parent_prefix: str) -> dict:
    """
    The tier fields a new key starts with. Call it inside the transaction that
    creates the key: the person stays locked until that commits.

    Once a subscription is recorded for the person, open or ended, the record
    decides and a token does not: it was issued earlier, and it does not say
    whether its tier came from this plan.

    A key made with another key (`parent_prefix`) is different, because the tier
    of that key is Tezca's own record. It follows that key, without its trial,
    and returns to the same tier.
    """
    subscriptions = list(_lock(person).subscriptions.all()) if person else []
    paid = _paid_tier(subscriptions)
    if not parent_prefix:
        if subscriptions:
            return {"tier": paid, "own_tier": TIER_FREE_MEMBER}
        return {"tier": token_tier}

    parent = APIKey.objects.get(prefix=parent_prefix)
    tier = get_effective_tier(parent.tier)
    return {
        "tier": max(tier, paid, key=_order) if subscriptions else tier,
        "own_tier": parent.own_tier,
        "own_tier_by_operator": parent.own_tier_by_operator,
    }
