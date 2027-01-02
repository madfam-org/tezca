"""Django signals for webhook dispatch on Law/LawVersion changes."""

import logging

from django.db.models.signals import post_save
from django.dispatch import receiver

from .law_dates import known_publication_date

logger = logging.getLogger(__name__)


def _resolve_domains(law) -> list[str]:
    """Return domains from the law's domains field, with DOMAIN_MAP fallback."""
    if law.domains:
        return law.domains
    # Fallback for unclassified laws
    from .constants import DOMAIN_MAP

    category = law.category or ""
    if not category:
        return []
    return [d for d, cats in DOMAIN_MAP.items() if category in cats]


@receiver(post_save, sender="api.Law")
def law_changed(sender, instance, created, **kwargs):
    """Dispatch webhook when a Law is created or updated."""
    from .webhooks import dispatch_webhook_event

    event = "law.created" if created else "law.updated"
    dispatch_webhook_event(
        event,
        {
            "law_id": instance.official_id,
            "law_name": instance.name,
            "category": instance.category or "",
            "tier": instance.tier or "",
            "law_type": instance.law_type or "",
            "domains": _resolve_domains(instance),
        },
    )


def version_payload(version) -> dict:
    """What ``version.created`` says of a stored version of a law."""
    law = version.law
    return {
        "law_id": law.official_id,
        "law_name": law.name,
        "category": law.category or "",
        "publication_date": str(
            known_publication_date(version.publication_date) or ""
        ),
        "law_type": law.law_type or "",
        "domains": _resolve_domains(law),
    }


@receiver(post_save, sender="api.LawVersion")
def version_created(sender, instance, created, **kwargs):
    """Dispatch webhook when a new LawVersion is created."""
    if not created:
        return

    from .webhooks import dispatch_webhook_event

    dispatch_webhook_event("version.created", version_payload(instance))


@receiver(post_save, sender="api.FeatureInterest")
def interest_created(sender, instance, created, **kwargs):
    """Dispatch CRM event when a new FeatureInterest is created."""
    if not created:
        return

    from .crm_sync import dispatch_crm_event

    dispatch_crm_event(
        "interest.created",
        {
            "email": instance.email,
            "feature_key": instance.feature_key,
            "use_case": instance.use_case,
            "wishlist": instance.wishlist,
            "janua_user_id": instance.janua_user_id,
            "source_page": instance.source_page,
            "created_at": instance.created_at.isoformat(),
        },
    )
