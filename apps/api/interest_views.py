"""Feature interest capture endpoints (public, rate-limited)."""

import logging

from rest_framework import status
from rest_framework.decorators import api_view, throttle_classes
from rest_framework.response import Response

from .egress_views import _resolve_principal
from .models import FeatureInterest
from .tier_throttles import AddressRateThrottle

logger = logging.getLogger(__name__)


class InterestThrottle(AddressRateThrottle):
    scope = "interest"
    rate = "10/hour"


@api_view(["POST"])
@throttle_classes([InterestThrottle])
def register_interest(request):
    """Register interest in a gated feature.

    The form is public. When the caller is signed in, the row it creates is filed
    under their account, as the authentication layer resolved it. A
    ``janua_user_id`` in the body, which older clients send, is ignored.
    """
    email = (request.data.get("email") or "").strip().lower()
    if not email or "@" not in email:
        return Response(
            {"error": "A valid email is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    feature_key = (request.data.get("feature_key") or "").strip()
    if feature_key not in FeatureInterest.ALLOWED_FEATURES:
        return Response(
            {
                "error": f"Invalid feature_key. Must be one of: {', '.join(FeatureInterest.ALLOWED_FEATURES)}"
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    use_case = (request.data.get("use_case") or "").strip()
    janua_user_id, _ = _resolve_principal(request)
    source_page = (request.data.get("source_page") or "").strip()
    wishlist = (request.data.get("wishlist") or "").strip()[:2000]

    interest, created = FeatureInterest.objects.get_or_create(
        email=email,
        feature_key=feature_key,
        defaults={
            "use_case": use_case,
            "janua_user_id": janua_user_id or "",
            "source_page": source_page,
            "wishlist": wishlist,
        },
    )

    if not created:
        # Update supplementary fields if provided on re-registration. The account
        # is not one of them: the row belongs to whoever created it.
        updated = False
        if use_case and not interest.use_case:
            interest.use_case = use_case
            updated = True
        if source_page and not interest.source_page:
            interest.source_page = source_page
            updated = True
        if wishlist and not interest.wishlist:
            interest.wishlist = wishlist
            updated = True
        if updated:
            interest.save()
        return Response({"status": "already_registered"})

    return Response({"status": "registered"}, status=status.HTTP_201_CREATED)
