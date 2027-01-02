"""What the website's own pages ask for a reader is counted apart.

The limits per tier are for programs. A page of the site has an allowance of its
own, 30 a minute and 500 an hour for each reader.
"""

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.core.cache.backends.locmem import LocMemCache
from rest_framework.test import APIRequestFactory

from apps.api.tier_permissions import RATE_LIMITS, SITE_RATE_LIMIT
from apps.api.tier_throttles import TieredRateThrottle

SITE = "https://site.example"
ADDRESS = "192.0.2.77"


@pytest.fixture(autouse=True)
def _cache_and_site(settings):
    """The suite's own cache stores nothing, so nothing would ever be refused."""
    settings.CORS_ALLOWED_ORIGINS = [SITE]
    cache = LocMemCache("site-allowance", {})
    cache.clear()
    with patch("apps.api.tier_throttles.cache", cache):
        yield
    cache.clear()


def _request(user=None, origin=None, address=ADDRESS):
    headers = {"HTTP_ORIGIN": origin} if origin else {}
    request = APIRequestFactory().get("/", REMOTE_ADDR=address, **headers)
    request.user = user
    return request


def _person(tier, key=""):
    return SimpleNamespace(
        is_authenticated=True,
        id="person-1",
        tier=tier,
        api_key_prefix=key,
        rate_limit_per_hour=None,
    )


def _allowed(count, **kwargs):
    """How many of `count` requests pass."""
    return sum(
        TieredRateThrottle().allow_request(_request(**kwargs), None)
        for _ in range(count)
    )


def _limits(**kwargs):
    request = _request(**kwargs)
    throttle = TieredRateThrottle()
    return throttle._get_limits(request, throttle._get_tier(request))


def test_the_allowance_is_the_ruled_one():
    assert SITE_RATE_LIMIT == (30, 500)


def test_a_reader_of_the_site_has_thirty_a_minute():
    assert _allowed(35, origin=SITE) == 30


def test_a_program_keeps_the_published_limit():
    assert _allowed(35) == RATE_LIMITS["anon"][0] == 10


@pytest.mark.parametrize("origin", ["https://other.example", "null", ""])
def test_another_site_is_a_program(origin):
    assert _limits(origin=origin) == RATE_LIMITS["anon"]


def test_reading_the_site_leaves_the_published_allowance_whole():
    assert _allowed(30, origin=SITE) == 30
    assert _allowed(10) == 10


def test_each_reader_has_their_own():
    assert _allowed(30, origin=SITE) == 30
    assert _allowed(30, origin=SITE, address="192.0.2.78") == 30


def test_a_free_account_is_not_worse_off_than_no_account():
    assert _limits(origin=SITE, user=_person("free_member")) == SITE_RATE_LIMIT


@pytest.mark.parametrize("tier", ["academic", "institutional", "community"])
def test_a_plan_that_allows_more_keeps_its_own(tier):
    assert _limits(origin=SITE, user=_person(tier)) == RATE_LIMITS[tier]


def test_a_key_has_its_own_limit_wherever_it_is_used():
    user = _person("free_member", key="abc12345")
    assert _limits(origin=SITE, user=user) == RATE_LIMITS["free_member"]
    assert (
        TieredRateThrottle()._get_identity(_request(origin=SITE, user=user))
        == "key:abc12345"
    )
