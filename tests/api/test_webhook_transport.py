"""Webhooks are sent to the public address of their subscription."""

from unittest.mock import MagicMock, patch

import pytest
import requests

from apps.api.utils.url_validation import is_blocked_address
from apps.api.utils.webhook_transport import _PublicConnection, post_public

CONNECT = "urllib3.util.connection.create_connection"
URL = "https://receiver.example/hook"


def _post():
    return post_public(URL, data="{}", headers={}, timeout=1)


def _socket(address):
    sock = MagicMock()
    sock.getpeername.return_value = (address, 443)
    return sock


@pytest.mark.parametrize(
    "address, blocked",
    [
        ("8.8.8.8", False),
        ("2606:4700::1111", False),
        ("::ffff:8.8.8.8", False),
        ("10.0.0.10", True),
        ("::ffff:10.0.0.1", True),
        ("::", True),
        ("64:ff9b::a00:1", True),
        ("224.0.0.1", True),
        ("not an address", True),
    ],
)
def test_public_addresses(address, blocked):
    assert is_blocked_address(address) is blocked


def test_the_open_connection_is_checked_before_sending():
    sock = _socket("10.0.0.10")
    with patch(CONNECT, return_value=sock):
        with pytest.raises(requests.ConnectionError):
            _post()
    assert sock.close.called
    assert not sock.sendall.called


def test_a_public_connection_is_used():
    sock = _socket("8.8.8.8")
    with patch(CONNECT, return_value=sock):
        assert _PublicConnection("receiver.example")._new_conn() is sock


def test_only_https():
    with pytest.raises(requests.RequestException):
        post_public("http://receiver.example/hook", data="{}", headers={}, timeout=1)


def test_the_answer_of_the_url_is_the_answer():
    with patch("requests.Session.post") as post:
        _post()
    assert post.call_args.kwargs["allow_redirects"] is False
