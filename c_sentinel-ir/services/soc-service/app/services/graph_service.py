"""
graph_service.py - copy new events and alerts into the knowledge graph.

The graph is a copy: the database stays the record, and every write is a
create-or-update. Whatever fails part-way is loaded again, with no repeats.

Author: Colile
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from sqlalchemy.orm import Session

from common.events import SecurityEvent
from kg.loader.load_events import INCIDENT_EVENT_TYPES, INCIDENT_WINDOW, events, incidents
from kg.loader.load_security_knowledge import knowledge, rule_threat_links
from kg.loader.load_topology import topology
from kg.loader.main import apply_schema
from kg.loader.status import mark_loaded
from kg.loader.writes import Write, apply
from soc.alert_service.models import Alert
from soc.alert_service.store import AlertStore
from soc.collector.store import EventStore, parse_timestamp

from app.repositories.alert_repository import AlertRepository
from app.repositories.event_repository import EventRepository

BATCH_SIZE = 200


def _stores(found: Iterable[SecurityEvent], raised: Iterable[Alert]) -> tuple[EventStore, AlertStore]:
    """Purpose: hand rows to the loader in the form it takes. Inputs: events
    and alerts. Output: the two in-memory stores."""
    event_store, alert_store = EventStore(), AlertStore()
    event_store.extend(found)
    alert_store.extend(list(raised))
    return event_store, alert_store


def prepare_graph(graph: Any) -> None:
    """Purpose: the fixed part of the graph: constraints, the services and how
    they depend on each other, and the security knowledge. Inputs: graph - an
    open Neo4j session. Output: None."""
    apply_schema(graph)
    apply(graph, topology())
    apply(graph, knowledge())


class GraphFeed:
    """
    Purpose: load what the graph does not have yet, one small batch at a time.
    Inputs:  session - an open database session.
    Output:  `load` writes to the graph and records that it did.
    """

    def __init__(self, session: Session) -> None:
        self._session = session
        self._events = EventRepository(session)
        self._alerts = AlertRepository(session)

    def load(self, graph: Any) -> bool:
        """
        Purpose: one batch. Events go first, because an alert is loaded only
                 once all of its evidence is there.
        Inputs:  graph - an open Neo4j session.
        Output:  True when a full batch was loaded and more may be waiting.
        """
        new_events = self._events.awaiting_graph(BATCH_SIZE)
        if new_events:
            apply(graph, events(*_stores(new_events, [])))
            self._events.mark(new_events, "awaiting_graph")
            self._session.commit()
        new_alerts = self._alerts.awaiting_graph(BATCH_SIZE)
        if new_alerts:
            apply(graph, events(*_stores([], [alert for alert, _ in new_alerts])))
            apply(graph, rule_threat_links())
        if new_events or new_alerts:
            apply(graph, self._incident_writes(new_events, [alert for alert, _ in new_alerts]))
            self._alerts.mark_in_graph(new_alerts)
            self._session.commit()
            mark_loaded(graph)
        return BATCH_SIZE in (len(new_events), len(new_alerts))

    def _incident_writes(self, new_events: list[SecurityEvent], new_alerts: list[Alert]) -> list[Write]:
        """
        Purpose: incidents these rows create or change. An incident is linked to
                 the alerts shortly before it, and either can be loaded first.
        Inputs:  new_events, new_alerts - the batch.
        Output:  the writes; empty when no incident is involved.
        """
        involved = {
            event.affected_entity for event in new_events
            if event.event_type.value in INCIDENT_EVENT_TYPES and event.affected_entity
        }
        if new_alerts:
            evidence = self._events.cited_by(alert.alert_id for alert in new_alerts)
            times = [parse_timestamp(event.timestamp) for event in evidence]
            involved |= {
                event.affected_entity
                for event in self._events.between(min(times), max(times) + INCIDENT_WINDOW)
                if event.event_type.value in INCIDENT_EVENT_TYPES and event.affected_entity
            }
        if not involved:
            return []
        history = self._events.about(involved, INCIDENT_EVENT_TYPES)
        times = [parse_timestamp(event.timestamp) for event in history]
        nearby = self._alerts.citing_between(min(times) - INCIDENT_WINDOW, max(times))
        evidence = self._events.cited_by(alert.alert_id for alert in nearby)
        return incidents(*_stores([*history, *evidence], nearby))
