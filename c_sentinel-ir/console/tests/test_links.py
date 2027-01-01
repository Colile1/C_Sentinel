"""
test_links.py - tool links work on this machine and in GitHub Codespaces.

Author: Colile
"""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlparse

import pytest

from console.links import browser_url
from console.stack_status import PROBES, console_config

_CODESPACE = {
    "CODESPACE_NAME": "fuzzy-guide-123",
    "GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN": "app.github.dev",
}
_DEVCONTAINER = Path(__file__).resolve().parents[3] / ".devcontainer" / "devcontainer.json"


def test_a_link_is_unchanged_outside_codespaces() -> None:
    """An ordinary install keeps its localhost addresses."""
    assert browser_url("http://localhost:9090/targets", {}) == "http://localhost:9090/targets"


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1"])
def test_a_codespace_link_names_the_port_and_keeps_the_path(host: str) -> None:
    """The path survives, so the link still opens the right page."""
    assert browser_url(f"http://{host}:9090/targets", _CODESPACE) == (
        "https://fuzzy-guide-123-9090.app.github.dev/targets"
    )


def test_another_host_is_left_alone() -> None:
    """Only this machine's ports are forwarded."""
    assert browser_url("https://grafana.example.com:3000/", _CODESPACE) == (
        "https://grafana.example.com:3000/"
    )


def test_every_linked_port_is_forwarded() -> None:
    """A link to a port the codespace does not forward would open nothing."""
    links = [probe.link for probe in PROBES] + [tool["url"] for tool in console_config()["tools"]]
    forwarded = json.loads(_DEVCONTAINER.read_text(encoding="utf-8"))["forwardPorts"]
    assert {urlparse(link).port for link in links} <= set(forwarded)
