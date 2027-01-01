"""
links.py - the address a person's browser can use for a local tool.

On an ordinary machine that is the same localhost address the console uses. In
GitHub Codespaces the browser runs somewhere else, and each port has its own web
address.

Author: Colile
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from urllib.parse import urlparse

_LOOPBACK = ("127.0.0.1", "localhost")


def browser_url(url: str, environment: Mapping[str, str] = os.environ) -> str:
    """
    Purpose: translate a localhost address for the person's browser.
    Inputs:  url - an address the console itself can reach. environment - the
             process environment, where Codespaces describes itself.
    Output:  the codespace's address for that port, or `url` unchanged outside
             Codespaces and for any other host.
    """
    name = environment.get("CODESPACE_NAME")
    domain = environment.get("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN")
    parsed = urlparse(url)
    if not name or not domain or parsed.hostname not in _LOOPBACK or parsed.port is None:
        return url
    return parsed._replace(scheme="https", netloc=f"{name}-{parsed.port}.{domain}").geturl()
