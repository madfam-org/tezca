"""
Tier-aware rate limiting using Django cache (Redis sliding window).

Tier-aware rate limiter that respects the user's API key tier.
"""

import logging
import math
import time

from django.conf import settings
from django.core.cache import cache
from rest_framework.throttling import BaseThrottle, SimpleRateThrottle

from .client_address import client_address
from .tier_permissions import RATE_LIMITS as TIER_RATE_LIMITS
from .tier_permissions import SITE_RATE_LIMIT

logger = logging.getLogger(__name__)


class AddressRateThrottle(SimpleRateThrottle):
    """A rate for each address, whoever the caller is.

    A subclass sets its `scope` and its `rate`.
    """

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": client_address(request),
        }


class TieredRateThrottle(BaseThrottle):
    """
    Sliding-window rate limiter using Redis cache.

    Identifies requests by API key prefix (authenticated) or IP (anonymous).
    Checks both per-minute and per-hour limits based on user tier.

    What the website's own pages ask is counted apart (`SITE_RATE_LIMIT`), so
    reading Tezca does not use up what a person's programs may ask.
    """

    def allow_request(self, request, view):
        tier = self._get_tier(request)
        identity = self._get_identity(request)
        limits = self._get_limits(request, tier)

        per_minute, per_hour = limits

        # Atomic check-and-increment for both windows
        minute_key = f"tezca:throttle:{identity}:min"
        if not self._check_and_increment(minute_key, per_minute, 60):
            self.wait_seconds = self._get_wait(minute_key, 60)
            return False

        hour_key = f"tezca:throttle:{identity}:hr"
        if not self._check_and_increment(hour_key, per_hour, 3600):
            self.wait_seconds = self._get_wait(hour_key, 3600)
            return False

        return True

    def wait(self):
        return getattr(self, "wait_seconds", 60)

    def _get_tier(self, request) -> str:
        user = getattr(request, "user", None)
        if user and getattr(user, "is_authenticated", False):
            return getattr(user, "tier", "essentials")
        return "anon"

    def _is_site_page(self, request) -> bool:
        """Whether a page of the website asks, and no API key is used."""
        if getattr(getattr(request, "user", None), "api_key_prefix", ""):
            return False
        return request.META.get("HTTP_ORIGIN", "") in settings.CORS_ALLOWED_ORIGINS

    def _get_identity(self, request) -> str:
        user = getattr(request, "user", None)
        site = "site:" if self._is_site_page(request) else ""
        if user and getattr(user, "is_authenticated", False):
            prefix = getattr(user, "api_key_prefix", "")
            if prefix:
                return f"key:{prefix}"
            return f"{site}user:{getattr(user, 'id', '')}"
        return f"{site}ip:{client_address(request)}"

    MAX_RATE_LIMIT_PER_HOUR = 100_000

    def _get_limits(self, request, tier: str) -> tuple[int, int]:
        """Get rate limits, respecting per-key overrides (capped)."""
        user = getattr(request, "user", None)
        if user and getattr(user, "is_authenticated", False):
            custom_hourly = getattr(user, "rate_limit_per_hour", None)
            if isinstance(custom_hourly, int) and custom_hourly > 0:
                default_minute, _ = TIER_RATE_LIMITS.get(tier, TIER_RATE_LIMITS["anon"])
                return (
                    default_minute,
                    min(custom_hourly, self.MAX_RATE_LIMIT_PER_HOUR),
                )
        limits = TIER_RATE_LIMITS.get(tier, TIER_RATE_LIMITS["anon"])
        if self._is_site_page(request):
            return (
                max(limits[0], SITE_RATE_LIMIT[0]),
                max(limits[1], SITE_RATE_LIMIT[1]),
            )
        return limits

    def _check_and_increment(self, key: str, limit: int, window: int) -> bool:
        """Atomically increment the counter and check against the limit."""
        try:
            count = cache.incr(key)
        except ValueError:
            # Key doesn't exist yet — set it with expiry
            cache.set(key, 1, window)
            cache.set(f"{key}:until", time.time() + window, window)
            return True
        return count <= limit

    def _get_wait(self, key: str, window: int) -> int:
        """Seconds until the window ends.

        Django's cache cannot say how long a key has left, so the end of the
        window is stored beside its counter.
        """
        until = cache.get(f"{key}:until")
        if until is None:
            return window
        return min(max(math.ceil(until - time.time()), 1), window)
