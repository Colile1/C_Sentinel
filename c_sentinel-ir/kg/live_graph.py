"""
live_graph.py - the graph the live tests run on, which must be a local one.

Loading it for a test starts by deleting everything in it. `NEO4J_URI` may
point at the hosted demo's database, so any graph that is not on this machine
is refused rather than wiped.

Author: Colile
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlparse

import pytest

from kg.loader.connection import close_driver, database_name, get_driver
from kg.loader.main import main as load

_ATTACK_CAPTURE = (
    Path(__file__).resolve().parents[1] / "docs" / "evidence" / "step15-attack-events.jsonl"
)
_LOCAL_HOSTS = (None, "localhost", "127.0.0.1", "::1")


def is_local(uri: str) -> bool:
    """Purpose: whether a graph is on this machine. Inputs: its URI; empty means
    the local default. Output: True when tests may clear it."""
    return urlparse(uri).hostname in _LOCAL_HOSTS


def _skip_without_local_graph() -> None:
    """Purpose: skip the calling test unless a local graph answers. Where
    REQUIRE_LIVE_GRAPH is set, as in CI, no answer is a failure instead.
    Inputs: none; reads NEO4J_URI. Output: None."""
    if not is_local(os.environ.get("NEO4J_URI", "")):
        pytest.skip("NEO4J_URI is not on this machine; these tests clear the graph")
    try:
        get_driver().verify_connectivity()
    except Exception as exc:  # any failure means there is nothing to test on
        reason = f"no Neo4j at NEO4J_URI ({type(exc).__name__})"
        if os.environ.get("REQUIRE_LIVE_GRAPH"):
            pytest.fail(reason)
        pytest.skip(reason)


@pytest.fixture(scope="module")
def loaded_graph() -> Iterator[None]:
    """
    Purpose: a graph holding exactly the committed attack capture.
    Inputs:  none.
    Output:  yields nothing; the graph is the side effect.
    """
    _skip_without_local_graph()
    with get_driver().session(database=database_name()) as session:
        session.run("MATCH (n) DETACH DELETE n").consume()
    if load(["--file", str(_ATTACK_CAPTURE)]) != 0:
        pytest.fail("the graph did not load")
    yield
    close_driver()
