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
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .models import APIKey, KeyHolder, KeySubscription
from .tier_permissions import TIER_FREE_MEMBER, TIER_RANK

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
HANDLED_EVENTS = {CREATED, UPDATED, CANCELLED}

# `data.status` values that may open or change a plan: the sender's plain
# echo of the event type, or a statement that the subscription is active.
PAID_STATUSES = ("created", "updated", "active")

# Refusal codes. None of them changes anything, and all are answered 422 so
# the sender keeps the event as undelivered.
SUBJECT_NOT_PROVEN = "BILLING_EVENT_SUBJECT_NOT_PROVEN"
SUBJECT_MISMATCH = "BILLING_EVENT_SUBJECT_MISMATCH"
ORDER_NOT_PROVEN = "BILLING_EVENT_ORDER_NOT_PROVEN"
REFERENCE_UNKNOWN = "BILLING_EVENT_REFERENCE_UNKNOWN"
PLAN_UNKNOWN = "BILLING_EVENT_PLAN_UNKNOWN"
NOT_PAID = "BILLING_EVENT_NOT_PAID"
TYPE_UNSUPPORTED = "BILLING_EVENT_TYPE_UNSUPPORTED"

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


def plan_tier(plan: str) -> str:
    """The tier a plan gives, whatever its billing interval."""
    tier = PLAN_TO_TIER.get(_INTERVAL_SUFFIX.sub("", plan))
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


def _paid_tier(subscriptions) -> str:
    """The best tier among the subscriptions still open."""
    tiers = [s.tier for s in subscriptions if s.ended_at is None]
    return max(tiers, key=_rank, default=TIER_FREE_MEMBER)


def _set_keys(person: str, tier: str, ceiling: int, clear_trial: bool) -> int:
    """
    Bring the person's keys to `tier`.

    A key above `ceiling` got its tier from somewhere else (an operator, an
    organization), so a subscription neither raises nor lowers it. Inactive
    keys are included: one that is switched on again must not bring back a
    tier that ended.
    """
    reachable = [name for name, rank in TIER_RANK.items() if rank <= ceiling]
    fields = {"tier": tier}
    if clear_trial:
        fields.update(trial_tier=None, trial_ends_at=None, trial_cc_provided=False)
    keys = APIKey.objects.filter(pk__in=_keys_of(person), tier__in=reachable)
    return keys.update(**fields)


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
    if event != CANCELLED and data.get("status") not in PAID_STATUSES:
        raise EventRefused(NOT_PAID, "The event does not say the plan is paid")
    # The end of a recorded subscription needs no plan name to be understood.
    ends_recorded = recorded and event == CANCELLED
    tier = recorded.tier if ends_recorded else plan_tier(data["plan_id"])

    holder = _lock(person)
    before = _paid_tier(holder.subscriptions.all())
    is_new = False
    if event == UPDATED:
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
                "plan": data["plan_id"],
                "tier": tier,
                "last_event_id": event_id,
                "last_event_at": event_at,
            },
        )
    if subscription.holder_id != person:
        raise EventRefused(
            SUBJECT_MISMATCH, "The subscription is recorded for another person"
        )

    if subscription.ended_at is not None:
        return Outcome(person, ignored="subscription_ended")
    if event == CREATED and not is_new:
        return Outcome(person, ignored="already_applied")
    if event == UPDATED and event_at <= subscription.last_event_at:
        return Outcome(person, ignored="not_newer")

    ending = subscription.tier
    if event == UPDATED:
        subscription.plan = data["plan_id"]
        subscription.tier = tier
    elif event == CANCELLED:
        subscription.ended_at = event_at
    subscription.last_event_id = event_id
    subscription.last_event_at = event_at
    subscription.save()

    after = _paid_tier(holder.subscriptions.all())
    ceiling = max(_rank(t) for t in (before, after, ending))
    updated = _set_keys(person, after, ceiling, clear_trial=event != CANCELLED)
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


def tier_for_new_key(person: str, read_offer: Callable[[], str]) -> str:
    """
    The tier a new key starts with. Call it inside the transaction that
    creates the key: the person stays locked until that commits.

    `read_offer` returns what the caller's token or key says, and is called
    once the person is locked. When a subscription is recorded for the person,
    the record decides, because a token issued before an exit still names the
    plan that ended. An offer above every recorded plan cannot come from one of
    them, so it stands.
    """
    if not person:
        return read_offer()
    subscriptions = list(_lock(person).subscriptions.all())
    offered = read_offer()
    if not subscriptions:
        return offered
    if _rank(offered) > max(_rank(s.tier) for s in subscriptions):
        return offered
    return _paid_tier(subscriptions)
