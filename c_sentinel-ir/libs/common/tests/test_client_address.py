"""
test_client_address.py - whose address goes on an event.

The address must come from the connection or from our own gateway, never from a
header a stranger typed, and a public address is masked before it is stored.

Author: Colile
"""

from __future__ import annotations

import pytest
from starlette.applications import Starlette
from starlette.requests import Request

from common.client_address import TrustedProxies, client_ip, mask_ip


def _request(peer: str, headers: dict[str, str], trusted: tuple[str, ...]) -> Request:
    """Purpose: a request from `peer` to a service trusting `trusted`.
    Inputs: the peer, its headers, the trusted hosts. Output: a Request."""
    app = Starlette()
    app.state.trusted_proxies = TrustedProxies(trusted, lookup=lambda host: {host})
    raw = [(name.lower().encode(), value.encode()) for name, value in headers.items()]
    return Request({"type": "http", "headers": raw, "client": (peer, 1), "app": app})


def test_a_forged_header_from_a_stranger_is_ignored() -> None:
    """Only the gateway's word is taken for the client's address."""
    forged = {"X-Real-IP": "6.6.6.6", "X-Forwarded-For": "6.6.6.6"}
    assert client_ip(_request("172.18.0.9", forged, ("172.18.0.2",))) == "172.18.0.9"
    assert client_ip(_request("172.18.0.9", forged, ())) == "172.18.0.9"


def test_the_gateway_is_believed() -> None:
    """X-Real-IP is used when the connection comes from the gateway, and the
    client-supplied part of X-Forwarded-For still is not."""
    headers = {"X-Real-IP": "203.0.113.7", "X-Forwarded-For": "6.6.6.6, 203.0.113.7"}
    assert client_ip(_request("172.18.0.2", headers, ("172.18.0.2",))) == "203.0.113.7"


def test_the_gateway_without_the_header_is_recorded_itself() -> None:
    """A missing header falls back to the connection rather than to nothing."""
    assert client_ip(_request("172.18.0.2", {}, ("172.18.0.2",))) == "172.18.0.2"


@pytest.mark.parametrize(
    "address,stored",
    [
        ("8.8.8.8", "8.8.8.0"),
        ("2606:4700:4700::1111", "2606:4700:4700::"),
        ("172.18.0.1", "172.18.0.1"),
        ("127.0.0.1", "127.0.0.1"),
        ("not-an-address", "not-an-address"),
    ],
)
def test_public_addresses_are_masked(address: str, stored: str) -> None:
    """A public address loses its last part; a private one names nobody."""
    assert mask_ip(address) == stored


def test_a_restarted_gateway_is_found_again() -> None:
    """The lookup is reused briefly, then repeated."""
    now, addresses, calls = [0.0], {"kong": {"10.0.0.1"}}, []

    def lookup(host: str) -> set[str]:
        """Purpose: a fake DNS. Inputs: host. Output: its addresses."""
        calls.append(host)
        return addresses[host]

    proxies = TrustedProxies(("kong",), lookup=lookup, clock=lambda: now[0])
    assert proxies.is_trusted("10.0.0.1")
    addresses["kong"] = {"10.0.0.2"}
    assert proxies.is_trusted("10.0.0.1") and len(calls) == 1
    now[0] = 6.0
    assert proxies.is_trusted("10.0.0.2") and not proxies.is_trusted("10.0.0.1")
