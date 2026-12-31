"""
test_live_graph.py - the live tests never clear a hosted graph.

Author: Colile
"""

from __future__ import annotations

import pytest

from kg.live_graph import is_local


@pytest.mark.parametrize("uri", ["", "bolt://localhost:7687", "bolt://127.0.0.1:7687", "neo4j://[::1]:7687"])
def test_a_graph_on_this_machine_may_be_cleared(uri: str) -> None:
    """Every way of writing the local address."""
    assert is_local(uri)


@pytest.mark.parametrize(
    "uri", ["neo4j+s://abc123.databases.neo4j.io", "bolt://10.0.0.5:7687", "bolt://localhost.example.com"]
)
def test_any_other_graph_is_refused(uri: str) -> None:
    """The hosted demo, another machine, and a name that only looks local."""
    assert not is_local(uri)
