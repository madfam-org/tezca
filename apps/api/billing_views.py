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
    throttle_classes,
)
from rest_framework.response import Response

from .models import APIKey
from .posthog_analytics import track
from .subscriptions import (
    CANCELLED,
    EventRefused,
    apply_subscription_event,
    concerns_tezca,
    is_tezca_plan,
)

logger = logging.getLogger(__name__)

# Format guard for the X-Dhanam-Signature header. Reject anything that doesn't
# match before invoking constant-time comparison — protects compare_digest from
# pathologically long or malformed input and gives clearer failure logs.
_SIGNATURE_PREFIX = "sha256="
_SHA256_HEX_LENGTH = 64
_SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")

# The older body, {event, plan, user_id}, still reports a card added to a trial.
TRIAL_EVENTS = {"trial.cc_provided"}

# A subscription in the older body: it has no id, no time and no reference.
BODY_RETIRED = "BILLING_EVENT_BODY_RETIRED"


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


def _refused(code: str, message: str, event, event_id=None) -> Response:
    """422, never 2xx: the sender keeps the event as undelivered."""
    logger.error(
        "%s: %s event=%s changed no key: %s", code, event, event_id or "-", message
    )
    return Response(
        {"error": message, "code": code},
        status=status.HTTP_422_UNPROCESSABLE_ENTITY,
    )


def _handle_product_event(envelope: dict) -> Response:
    """
    Apply Dhanam's product webhook: {type, id, timestamp, data}.

    What `data` must prove, and what each event does, is in
    `apps/api/subscriptions.py`. An event about another product is ignored, unless
    it names a purchase recorded here.
    """
    event = envelope["type"]
    plan = envelope["data"].get("plan_id")
    if not str(event).startswith("subscription.") or not concerns_tezca(
        envelope["data"]
    ):
        logger.info("Billing webhook ignored event: %s plan=%s", event, plan)
        return Response({"status": "ignored", "event": event})

    try:
        outcome = apply_subscription_event(envelope)
    except EventRefused as refusal:
        return _refused(refusal.code, str(refusal), event, envelope.get("id"))

    if outcome.ignored:
        logger.info(
            "Billing webhook changed nothing: %s event=%s reason=%s",
            event,
            envelope["id"],
            outcome.ignored,
        )
        return Response(
            {"status": "ignored", "event": event, "reason": outcome.ignored}
        )

    if event == CANCELLED:
        track(
            outcome.person,
            "tier.downgraded",
            {"previous_tier": plan, "keys_updated": outcome.keys_updated},
        )
    else:
        track(
            outcome.person,
            "tier.upgraded",
            {
                "plan": plan,
                "new_tier": outcome.tier,
                "keys_updated": outcome.keys_updated,
            },
        )
    return Response(
        {"status": "ok", "tier": outcome.tier, "keys_updated": outcome.keys_updated}
    )


@api_view(["POST"])
@authentication_classes([])  # Server-to-server, no auth
@permission_classes([])  # No DRF permissions
@throttle_classes([])  # The signature is the gate; a purchase must not meet a limit
def billing_webhook(request):
    """
    Receive billing events from Dhanam and update API key tiers.

    A subscription arrives in the {type, id, timestamp, data} envelope. The
    older {event, plan, user_id} body can no longer change a tier; it is read
    only for `trial.cc_provided`.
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

    if not isinstance(data, dict):
        return Response(
            {"error": "Invalid JSON payload"}, status=status.HTTP_400_BAD_REQUEST
        )

    if "type" in data and isinstance(data.get("data"), dict):
        return _handle_product_event(data)

    event = data.get("event", "")
    user_id = data.get("user_id", "")

    if not event or not user_id:
        return Response(
            {"error": "Missing required fields: event, user_id"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if event in TRIAL_EVENTS:
        if not is_tezca_plan(data.get("plan")):
            # A trial of another product, or of none that it names.
            logger.info("Billing webhook ignored event: %s of another product", event)
            return Response({"status": "ignored", "event": event})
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

    if not str(event).startswith("subscription."):
        logger.debug("Billing webhook ignored event: %s", event)
        return Response({"status": "ignored", "event": event})

    return _refused(
        BODY_RETIRED,
        "This body cannot prove which purchase it is about or when it happened",
        event,
    )
