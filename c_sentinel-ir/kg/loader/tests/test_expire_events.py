"""
test_expire_events.py - forgetting old events never takes an alert's evidence.

Author: Colile
"""

from __future__ import annotations

import os

import pytest

from kg.loader.connection import database_name, get_driver
from kg.loader.expire_events import forget_events


@pytest.mark.neo4j
def test_only_an_uncited_event_is_deleted() -> None:
    """Runs on a real graph inside a transaction that is never committed."""
    try:
        get_driver().verify_connectivity()
    except Exception as exc:  # noqa: BLE001 - any failure means there is no graph
        if os.environ.get("REQUIRE_LIVE_GRAPH") == "true":
            raise
        pytest.skip(f"no Neo4j to test against: {type(exc).__name__}")
    with get_driver().session(database=database_name()) as graph, graph.begin_transaction() as work:
        work.run(
            "CREATE (:Event {eventId: 'evt-test-plain'})-[:GENERATED_BY]->(:Service {name: 'test-only'}) "
            "CREATE (:Event {eventId: 'evt-test-cited'})-[:CREATED_ALERT]->(:Alert {alertId: 'alt-test'}) "
            "CREATE (:Event {eventId: 'evt-test-other'})"
        ).consume()
        for write in forget_events(["evt-test-plain", "evt-test-cited"]):
            work.run(write.cypher, **write.parameters).consume()
        left = work.run(
            "MATCH (e:Event) WHERE e.eventId STARTS WITH 'evt-test-' RETURN e.eventId AS id ORDER BY id"
        ).value("id")
        work.rollback()
    assert left == ["evt-test-cited", "evt-test-other"]
