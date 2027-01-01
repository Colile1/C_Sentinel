"""
tls.py - one certificate store for every HTTP client in a process.

httpx builds one for each new client, also for a plain http:// address. That
takes about a second on Windows, far longer than the request itself.

Author: Colile
"""

from __future__ import annotations

import ssl
from functools import lru_cache

import httpx


@lru_cache(maxsize=1)
def shared_tls_context() -> ssl.SSLContext:
    """Purpose: what to pass as `verify`. Certificates are checked as usual.
    Inputs: none. Output: the same context every time."""
    return httpx.create_ssl_context()
