"""
Dhanam billing webhook receiver.

POST /api/v1/billing/webhook/ — HMAC-SHA256 verified, no auth classes.
Updates API key tiers when subscriptions change via Dhanam.
"""

import hashlib
import hmac
import json
import logging
import re

from django.conf import settings
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.response import Response

from .models import APIKey
from .posthog_analytics import track

logger = logging.getLogger(__name__)

# Format guard for the X-Dhanam-Signature header. Reject anything that doesn't
# match before invoking constant-time comparison — protects compare_digest from
# pathologically long or malformed input and gives clearer failure logs.
_SIGNATURE_PREFIX = "sha256="
_SHA256_HEX_LENGTH = 64
_SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")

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

# Events that trigger an upgrade
UPGRADE_EVENTS = {"subscription.activated", "subscription.upgraded"}
# Events that trigger a downgrade
DOWNGRADE_EVENTS = {"subscription.cancelled", "subscription.downgraded"}
# Events related to trials
TRIAL_EVENTS = {"trial.cc_provided"}

# Log marker and response code for a Dhanam product event that names no Tezca user
SUBJECT_NOT_PROVEN = "BILLING_EVENT_SUBJECT_NOT_PROVEN"


def _verify_signature(payload_body: bytes, signature_header: str, secret: str) -> bool:
    """Verify HMAC-SHA256 signature from Dhanam.

    Expected format: 64 lowercase hex chars, which is what Dhanam sends, or
    the same with a "sha256=" prefix. Anything else is rejected before HMAC
    computation so we don't waste cycles on garbage input or risk subtle
    compare_digest behaviour with off-spec strings.
    """
    if not signature_header or not secret:
        return False
    expected = signature_header.removeprefix(_SIGNATURE_PREFIX)
    if len(expected) != _SHA256_HEX_LENGTH or not _SHA256_HEX_RE.match(expected):
        return False
    computed = hmac.new(
        secret.encode("utf-8"), payload_body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(computed, expected)


def _unknown_plan(plan) -> Response:
    return Response(
        {"error": f"Unknown plan: {plan}", "valid_plans": list(PLAN_TO_TIER)},
        status=status.HTTP_400_BAD_REQUEST,
    )


def _handle_product_event(envelope: dict) -> Response:
    """
    Answer Dhanam's product webhook without changing any key.

    The envelope is {type, id, timestamp, data: {plan_id, organization_id,
    customer_id, subscription_id, status}}. `organization_id` is a Janua
    organization and `customer_id` a customer in Dhanam's own records. A key
    belongs to a Janua user (`APIKey.janua_user_id`), and the envelope names
    none, so which keys the purchase covers cannot be known from it.

    A Tezca plan is refused with 422, never 2xx, so the sender keeps the event
    as undelivered instead of counting a purchase that changed nothing as done.
    """
    event = envelope["type"]
    plan = envelope["data"].get("plan_id")
    if plan not in PLAN_TO_TIER or not str(event).startswith("subscription."):
        logger.info("Billing webhook ignored event: %s plan=%s", event, plan)
        return Response({"status": "ignored", "event": event})

    logger.error(
        "%s: %s event=%s plan=%s names no Janua user; no key was changed",
        SUBJECT_NOT_PROVEN,
        event,
        envelope.get("id"),
        plan,
    )
    return Response(
        {
            "error": "The event names no Janua user, so no key was changed",
            "code": SUBJECT_NOT_PROVEN,
        },
        status=status.HTTP_422_UNPROCESSABLE_ENTITY,
    )


@api_view(["POST"])
@authentication_classes([])  # Server-to-server, no auth
@permission_classes([])  # No DRF permissions
def billing_webhook(request):
    """
    Receive billing events from Dhanam and update API key tiers.

    Expected payload:
        {
            "event": "subscription.activated",
            "plan": "tezca_pro",
            "user_id": "janua_user_id_here"
        }

    Dhanam's product webhook envelope is recognized too, and refused: see
    `_handle_product_event`.
    """
    secret = getattr(settings, "DHANAM_WEBHOOK_SECRET", "")
    if not secret:
        logger.error("DHANAM_WEBHOOK_SECRET not configured — rejecting webhook")
        return Response(
            {"error": "Webhook not configured"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    # Verify HMAC signature
    signature = request.META.get("HTTP_X_DHANAM_SIGNATURE", "")
    if not _verify_signature(request.body, signature, secret):
        return Response(
            {"error": "Invalid signature"}, status=status.HTTP_403_FORBIDDEN
        )

    # Parse payload
    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, ValueError):
        return Response(
            {"error": "Invalid JSON payload"}, status=status.HTTP_400_BAD_REQUEST
        )

    if "type" in data and isinstance(data.get("data"), dict):
        return _handle_product_event(data)

    event = data.get("event", "")
    plan = data.get("plan", "")
    user_id = data.get("user_id", "")

    if not event or not user_id:
        return Response(
            {"error": "Missing required fields: event, user_id"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if event in UPGRADE_EVENTS:
        new_tier = PLAN_TO_TIER.get(plan)
        if not new_tier:
            return _unknown_plan(plan)
        updated = APIKey.objects.filter(janua_user_id=user_id, is_active=True).update(
            tier=new_tier
        )
        # Clear trial fields on paid conversion
        APIKey.objects.filter(janua_user_id=user_id, is_active=True).update(
            trial_tier=None,
            trial_ends_at=None,
            trial_cc_provided=False,
        )
        logger.info(
            "Billing upgrade: user=%s plan=%s tier=%s keys_updated=%d",
            user_id,
            plan,
            new_tier,
            updated,
        )
        track(
            user_id,
            "tier.upgraded",
            {"plan": plan, "new_tier": new_tier, "keys_updated": updated},
        )
        return Response({"status": "ok", "tier": new_tier, "keys_updated": updated})

    elif event in DOWNGRADE_EVENTS:
        # The end of another product's plan never touches a Tezca key.
        if plan not in PLAN_TO_TIER:
            return _unknown_plan(plan)
        updated = APIKey.objects.filter(janua_user_id=user_id, is_active=True).update(
            tier="free_member"
        )
        logger.info("Billing downgrade: user=%s keys_updated=%d", user_id, updated)
        track(
            user_id, "tier.downgraded", {"previous_tier": plan, "keys_updated": updated}
        )
        return Response(
            {"status": "ok", "tier": "free_member", "keys_updated": updated}
        )

    elif event in TRIAL_EVENTS:
        # trial.cc_provided: extend trial to full duration from start
        from datetime import timedelta

        cc_days = getattr(settings, "TRIAL_DURATION_WITH_CC_DAYS", 21)
        api_keys = APIKey.objects.filter(
            janua_user_id=user_id, is_active=True, trial_tier__isnull=False
        )
        updated = 0
        for key in api_keys:
            if key.trial_started_at:
                key.trial_cc_provided = True
                key.trial_ends_at = key.trial_started_at + timedelta(days=cc_days)
                key.save(update_fields=["trial_cc_provided", "trial_ends_at"])
                updated += 1
        logger.info("Trial CC provided: user=%s keys_updated=%d", user_id, updated)
        track(user_id, "trial.cc_provided", {"keys_updated": updated})
        return Response({"status": "ok", "event": event, "keys_updated": updated})

    else:
        # Unrecognized event — acknowledge but no-op
        logger.debug("Billing webhook ignored event: %s", event)
        return Response({"status": "ignored", "event": event})
