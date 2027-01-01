"""
test_graph_service.py - what is sent to the graph, and when.

The graph is a stand-in that records statements; `kg` tests the Cypher itself
and tests/integration the whole path.

Author: Colile
"""

from __future__ import annotations

import pytest

from common.events import EventType, Severity
from soc.alert_service.models import AlertStatus

from app.services import graph_service
from app.services.graph_service import GraphFeed


class _Graph:
    """
    Purpose: stand in for a Neo4j session.
    Inputs:  none.
    Output:  `ran`, the (statement, parameters) pairs of committed work.
    """

    def __init__(self) -> None:
        self.ran: list[tuple[str, dict]] = []
        self.down = False

    def execute_write(self, unit):
        """Purpose: one transaction. Inputs: unit. Output: what it returns."""
        if self.down:
            raise ConnectionError("graph is down")
        return unit(self)

    def run(self, cypher, **parameters):
        """Purpose: one statement. Inputs: it. Output: a result to consume."""
        self.ran.append((cypher, parameters))
        return self

    def consume(self) -> None:
        """Purpose: finish a result. Inputs: none. Output: None."""

    def values(self, part: str, key: str) -> list:
        """Purpose: a parameter of matching statements. Inputs: part of the
        statement, key. Output: its values, in order."""
        return [parameters[key] for cypher, parameters in self.ran if part in cypher]


@pytest.fixture
def graph() -> _Graph:
    """Purpose: an empty graph. Inputs: none. Output: the stand-in."""
    return _Graph()


def test_the_graph_gets_the_databases_own_alert_ids(session, alerts, replay, graph, make_event):
    """The console and the graph must name an alert the same way."""
    replay([make_event(n) for n in range(5)])
    GraphFeed(session).load(graph)
    stored = {alert.alert_id for alert in alerts.list()}
    assert set(graph.values("MERGE (a:Alert ", "alertId")) == stored
    assert len(graph.values("CREATED_ALERT", "eventId")) == 10
    statements = [cypher for cypher, _ in graph.ran]
    last_alert = max(n for n, text in enumerate(statements) if "MERGE (a:Alert " in text)
    assert any("INDICATES" in text for text in statements[last_alert:])


def test_nothing_is_loaded_twice(session, replay, graph, make_event):
    """A quiet system sends the graph nothing."""
    replay([make_event(n) for n in range(5)])
    GraphFeed(session).load(graph)
    count = len(graph.ran)
    GraphFeed(session).load(graph)
    assert len(graph.ran) == count


def test_a_changed_alert_is_loaded_again(session, alerts, replay, graph, make_event):
    """More evidence, or an analyst's decision, reaches the graph."""
    replay([make_event(n) for n in range(5)])
    GraphFeed(session).load(graph)
    alert_id = alerts.list()[0].alert_id
    alerts.set_status(alert_id, AlertStatus.CLOSED)
    graph.ran.clear()
    GraphFeed(session).load(graph)
    assert graph.values("MERGE (a:Alert ", "alertId") == [alert_id]
    assert graph.values("MERGE (a:Alert ", "status") == ["CLOSED"]


def test_an_alert_waits_for_its_evidence(monkeypatch, session, replay, graph, make_event):
    """Links to an event the graph does not have would be lost silently."""
    monkeypatch.setattr(graph_service, "BATCH_SIZE", 3)
    replay([make_event(n) for n in range(5)])
    assert GraphFeed(session).load(graph) is True
    assert graph.values("MERGE (a:Alert ", "alertId") == []
    GraphFeed(session).load(graph)
    assert len(graph.values("MERGE (a:Alert ", "alertId")) == 2


def test_an_outage_loses_nothing(session, events, replay, graph, make_event):
    """What was not written is still waiting."""
    replay([make_event(n) for n in range(5)])
    graph.down = True
    with pytest.raises(ConnectionError):
        GraphFeed(session).load(graph)
    session.rollback()
    assert len(events.awaiting_graph(10)) == 5
    graph.down = False
    GraphFeed(session).load(graph)
    assert events.awaiting_graph(10) == []


@pytest.mark.parametrize("incident_known_first", [True, False])
def test_an_incident_is_linked_to_the_alerts_before_it(
    session, events, replay, graph, make_event, incident_known_first
):
    """Whichever of the two reaches the graph first."""
    incident = make_event(
        60, service_name="incident-service", event_type=EventType.INCIDENT_CREATED,
        severity=Severity.HIGH, status_code=201, affected_entity="incident-1",
        message="Incident 1 created with severity HIGH for asset 'core-auth-db'.",
    )
    attack = [make_event(n) for n in range(5)]
    parts = [[incident], attack] if incident_known_first else [attack, [incident]]
    for part in parts:
        replay(part)
        GraphFeed(session).load(graph)
    assert set(graph.values("CONTAINS", "alertId")) == set(graph.values("MERGE (a:Alert ", "alertId"))
    assert set(graph.values("AFFECTS", "asset")) == {"core-auth-db"}


def test_an_escalation_alone_keeps_the_incidents_title(session, events, graph, make_event):
    """Built from the whole history, not only from the newest event."""
    about = {"service_name": "incident-service", "affected_entity": "incident-1"}
    events.add([make_event(0, event_type=EventType.INCIDENT_CREATED, message="Created", **about)])
    GraphFeed(session).load(graph)
    events.add([make_event(9, event_type=EventType.INCIDENT_ESCALATED, message="Raised",
                           severity=Severity.CRITICAL, **about)])
    GraphFeed(session).load(graph)
    assert graph.values("MERGE (i:Incident ", "title")[-1] == "Created"
    assert graph.values("MERGE (i:Incident ", "severity")[-1] == "CRITICAL"
