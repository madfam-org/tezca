"""The address that requests without an account are counted by."""

import pytest
from django.test import override_settings
from rest_framework.test import APIRequestFactory

from apps.api.client_address import client_address
from apps.api.interest_views import InterestThrottle
from apps.api.law_index_views import LawIndexThrottle
from apps.api.newsletter_views import NewsletterThrottle


def _request(**meta):
    request = APIRequestFactory().get("/")
    request.META.pop("REMOTE_ADDR", None)
    request.META.update(meta)
    return request


@pytest.mark.parametrize(
    "meta, expected",
    [
        # The header that the edge sets comes first.
        (
            {
                "HTTP_CF_CONNECTING_IP": "203.0.113.5",
                "HTTP_X_FORWARDED_FOR": "198.51.100.1",
                "REMOTE_ADDR": "10.0.0.7",
            },
            "203.0.113.5",
        ),
        # A read by the web server carries its reader's address.
        (
            {"HTTP_X_FORWARDED_FOR": "203.0.113.9", "REMOTE_ADDR": "10.0.0.7"},
            "203.0.113.9",
        ),
        # Otherwise, the last public address.
        ({"HTTP_X_FORWARDED_FOR": "198.51.100.1, 203.0.113.9"}, "203.0.113.9"),
        ({"HTTP_X_FORWARDED_FOR": " 203.0.113.9 , 10.0.0.1"}, "203.0.113.9"),
        ({"HTTP_X_FORWARDED_FOR": "::ffff:203.0.113.9"}, "203.0.113.9"),
        # A connection with IPv6 counts as its network.
        ({"HTTP_CF_CONNECTING_IP": "2001:db8:1:2:aaaa::1"}, "2001:db8:1:2::"),
        ({"HTTP_X_FORWARDED_FOR": "2001:db8:1:2:bbbb::9"}, "2001:db8:1:2::"),
        # Without either header, the connection itself.
        ({"REMOTE_ADDR": "10.0.0.7"}, "10.0.0.7"),
        ({"HTTP_X_FORWARDED_FOR": "unknown", "REMOTE_ADDR": "10.0.0.7"}, "10.0.0.7"),
        ({}, "127.0.0.1"),
    ],
)
def test_client_address(meta, expected):
    assert client_address(_request(**meta)) == expected


@override_settings(CLIENT_ADDRESS_HEADER="")
def test_an_installation_without_an_edge_header():
    request = _request(
        HTTP_CF_CONNECTING_IP="203.0.113.5", HTTP_X_FORWARDED_FOR="198.51.100.1"
    )
    assert client_address(request) == "198.51.100.1"


@pytest.mark.parametrize(
    "throttle", [InterestThrottle, LawIndexThrottle, NewsletterThrottle]
)
def test_every_limit_by_address_counts_the_same_one(throttle):
    request = _request(
        HTTP_CF_CONNECTING_IP="203.0.113.5", HTTP_X_FORWARDED_FOR="198.51.100.1"
    )
    key = throttle().get_cache_key(request, None)
    assert key == f"throttle_{throttle.scope}_203.0.113.5"


def test_the_public_forms_have_separate_limits():
    assert InterestThrottle.scope != NewsletterThrottle.scope
