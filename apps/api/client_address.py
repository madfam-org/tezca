"""
The address a request is counted by when its caller has no account.

Every limit that counts by address reads it here: the tier limits, downloads,
the law inventories and the public forms.

`settings.CLIENT_ADDRESS_HEADER` names the header that the edge sets. When it is
missing, as in a read that the web server makes inside the cluster, the address
is the last public one of `X-Forwarded-For`. The web server follows the same
order (`clientAddress` in `apps/web/lib/law-text.ts`).

A connection with IPv6 holds a whole /64 network, so that network is counted as
one caller.
"""

import ipaddress

from django.conf import settings

UNKNOWN_ADDRESS = "127.0.0.1"
IPV6_PREFIX = 64


def _parse(value: str | None):
    try:
        address = ipaddress.ip_address((value or "").strip())
    except ValueError:
        return None
    return getattr(address, "ipv4_mapped", None) or address


def _is_internal(address) -> bool:
    """An address of the platform's own network, or of the machine itself."""
    return (
        address.is_loopback
        or address.is_link_local
        or address.is_unspecified
        or any(address in network for network in _INTERNAL_NETWORKS)
    )


_INTERNAL_NETWORKS = [
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("fc00::/7"),
]


def _counted(address) -> str:
    if address.version == 6:
        network = ipaddress.ip_network((address, IPV6_PREFIX), strict=False)
        return str(network.network_address)
    return str(address)


def client_address(request) -> str:
    """The address to count this request by."""
    header = getattr(settings, "CLIENT_ADDRESS_HEADER", "")
    if header:
        edge = _parse(request.META.get(f"HTTP_{header.upper().replace('-', '_')}"))
        if edge and not _is_internal(edge):
            return _counted(edge)

    for hop in reversed(request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")):
        address = _parse(hop)
        if address and not _is_internal(address):
            return _counted(address)

    connection = _parse(request.META.get("REMOTE_ADDR"))
    return _counted(connection) if connection else UNKNOWN_ADDRESS
