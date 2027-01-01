"""
client_address.py - the caller's address, from a source the caller cannot forge.

`X-Forwarded-For` starts with whatever the client typed, so taking its first
entry let anyone put any address on the event stream. The gateway overwrites
`X-Real-IP` on every request it forwards, so that header is believed, but only
when the connection really comes from the gateway. Any other caller is recorded
under its own socket address.

Public addresses are masked before they are stored: detection needs to know that
two requests came from the same place, not which household it was.

Author: Colile
"""

from __future__ import annotations

import ipaddress
import socket
import time
from collections.abc import Callable

from starlette.requests import Request

_REAL_IP_HEADER = "X-Real-IP"

# How long a looked-up gateway address is reused. Short, because a restarted
# container can come back on a different address.
_LOOKUP_SECONDS = 5.0

# The part of a public address that is kept, in bits.
_KEPT_BITS = {4: 24, 6: 48}


def _lookup(host: str) -> set[str]:
    """Purpose: a host's addresses. Inputs: a name or an address.
    Output: its addresses as strings, empty when it does not resolve."""
    try:
        return {str(info[4][0]) for info in socket.getaddrinfo(host, None)}
    except OSError:
        return set()


class TrustedProxies:
    """
    Purpose: decide whether a connection comes from a proxy we run.
    Inputs:  hosts - names or addresses of those proxies; empty trusts nothing.
             lookup / clock - injectable for tests.
    Output:  an object answering `is_trusted(peer)`.
    """

    def __init__(
        self,
        hosts: tuple[str, ...] = (),
        *,
        lookup: Callable[[str], set[str]] = _lookup,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._hosts = hosts
        self._lookup = lookup
        self._clock = clock
        self._addresses: set[str] = set()
        self._expires_at = float("-inf")

    def is_trusted(self, peer: str) -> bool:
        """
        Purpose: whether `peer` is one of the trusted proxies right now.
        Inputs:  peer - the socket address of the connection.
        Output:  True when it is.
        """
        if not self._hosts:
            return False
        if self._clock() >= self._expires_at:
            self._addresses = set().union(*(self._lookup(h) for h in self._hosts))
            self._expires_at = self._clock() + _LOOKUP_SECONDS
        return peer in self._addresses


def mask_ip(address: str) -> str:
    """
    Purpose: remove the part of a public address that identifies one line.
    Inputs:  address - an IP address, or any other peer name.
    Output:  the network it belongs to, e.g. 8.8.8.8 -> 8.8.8.0. Private,
             loopback and documentation addresses name no person on the
             internet, so they are returned unchanged, as is a non-address.
    """
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return address
    if not parsed.is_global:
        return address
    network = ipaddress.ip_network(f"{parsed}/{_KEPT_BITS[parsed.version]}", strict=False)
    return str(network.network_address)


def client_ip(request: Request) -> str | None:
    """
    Purpose: the address recorded on every event.
    Inputs:  request - the incoming request.
    Output:  the masked client address, or None when there is no peer at all.
    """
    if request.client is None:
        return None
    peer = request.client.host
    proxies: TrustedProxies = getattr(
        request.app.state, "trusted_proxies", TrustedProxies()
    )
    if proxies.is_trusted(peer):
        return mask_ip(request.headers.get(_REAL_IP_HEADER, peer).strip())
    return mask_ip(peer)
