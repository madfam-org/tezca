"""
Sends a webhook to a public address, and to no other.

`validate_webhook_url` checks the addresses of a host before sending. Here the
address of the open connection is checked as well, before anything is sent over
it. Redirects are not followed: the subscription's URL is the one that receives.
"""

import requests
from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPSConnection
from urllib3.connectionpool import HTTPSConnectionPool
from urllib3.exceptions import NewConnectionError

from .url_validation import is_blocked_address


class _PublicConnection(HTTPSConnection):
    def _new_conn(self):
        sock = super()._new_conn()
        if is_blocked_address(sock.getpeername()[0]):
            sock.close()
            raise NewConnectionError(self, "not a public address")
        return sock


class _PublicPool(HTTPSConnectionPool):
    ConnectionCls = _PublicConnection


class _PublicAdapter(HTTPAdapter):
    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, **kwargs)
        self.poolmanager.pool_classes_by_scheme = {"https": _PublicPool}


def post_public(url: str, *, data, headers: dict, timeout: float) -> requests.Response:
    """POST to an https URL. Raises `requests.RequestException` when it cannot."""
    with requests.Session() as session:
        session.trust_env = False  # A proxy would be the address checked.
        session.adapters.clear()
        session.mount("https://", _PublicAdapter())
        return session.post(
            url, data=data, headers=headers, timeout=timeout, allow_redirects=False
        )
