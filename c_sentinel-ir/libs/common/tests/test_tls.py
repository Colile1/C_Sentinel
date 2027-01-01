"""
test_tls.py - sharing the certificate store must not switch checking off.

Author: Colile
"""

from __future__ import annotations

import ssl

from common.tls import shared_tls_context


def test_it_is_built_once_and_still_checks_certificates() -> None:
    """Purpose: fast, and as strict as httpx's own. Inputs: none. Output: none."""
    context = shared_tls_context()
    assert shared_tls_context() is context
    assert context.verify_mode is ssl.CERT_REQUIRED
    assert context.check_hostname
