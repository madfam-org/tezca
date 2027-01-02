"""
Webhook dispatch system.

Sends HMAC-signed payloads to subscriber URLs when events occur.
Uses Celery for async dispatch with retry logic.
"""

import logging

from django.utils import timezone

from .key_subjects import key_may_read
from .middleware.apikey_auth import APIKeyUser
from .tier_permissions import check_feature

logger = logging.getLogger(__name__)


def may_receive(api_key) -> bool:
    """Whether the subscriptions of this key are served.

    A subscription lasts as long as its key and the plan that includes webhooks.

    `subscribe_webhook` hangs the subscriptions of our own services from a key
    that nobody can sign in with: it is not active, and it was never used. A key
    that its owner revoked was used, because the subscription was made with it.
    """
    if not api_key.is_active:
        return api_key.last_used_at is None
    if api_key.expires_at and api_key.expires_at <= timezone.now():
        return False
    return check_feature(APIKeyUser(api_key).tier, "webhooks")


def dispatch_webhook_event(event: str, payload: dict):
    """
    Find matching subscriptions and dispatch webhooks via Celery.

    Called from ingestion pipeline when laws/versions are created or updated.
    """
    from .models import WebhookSubscription
    from .tasks import deliver_webhook

    # Fetch active subscriptions and filter by event in Python
    # (events__contains requires PostgreSQL; this works on all backends)
    all_subs = WebhookSubscription.objects.filter(
        is_active=True,
    ).select_related("api_key")
    subscriptions = [s for s in all_subs if event in (s.events or [])]

    for sub in subscriptions:
        if not may_receive(sub.api_key) or not key_may_read(
            sub.api_key.allowed_domains,
            payload.get("category"),
            payload.get("domains"),
        ):
            continue

        # Check domain filter against the domains array
        if sub.domain_filter:
            event_domains = payload.get("domains", [])
            if not event_domains or not any(
                d in sub.domain_filter for d in event_domains
            ):
                continue

        # Check law_id filter
        if sub.law_id_filter:
            event_law_id = payload.get("law_id", "")
            if event_law_id and event_law_id not in sub.law_id_filter:
                continue

        deliver_webhook.delay(sub.pk, event, payload)
