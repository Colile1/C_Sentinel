"""
test_retention.py - old events go, evidence and incident history stay.

Author: Colile
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import func, select, update

from common.events import EventType

from app.models import EventRecord, RejectedEvent, utc_now
from app.services import retention
from app.services.retention import delete_expired

_LIMIT = utc_now() - timedelta(days=30)


class _Graph:
    """Purpose: stand in for a Neo4j session. Inputs: down - whether it fails.
    Output: `forgotten`, the event ids it was told to delete."""

    def __init__(self, down: bool = False) -> None:
        self.forgotten: list[str] = []
        self._down = down

    def execute_write(self, unit):
        """Purpose: one transaction. Inputs: unit. Output: its result."""
        if self._down:
            raise ConnectionError("graph is down")
        return unit(self)

    def run(self, _cypher, **parameters) -> None:
        """Purpose: one statement. Inputs: it. Output: None."""
        self.forgotten += parameters["eventIds"]


@pytest.fixture
def age(session):
    """Purpose: make every stored event old. Inputs: session. Output: a
    function that also says whether the graph has read them."""

    def _age(awaiting_graph: bool = False) -> None:
        """Purpose: one change. Inputs: awaiting_graph. Output: None."""
        session.execute(update(EventRecord).values(
            received_at=_LIMIT - timedelta(days=1),
            awaiting_detection=False, awaiting_graph=awaiting_graph,
        ))
        session.commit()

    return _age


def _stored(session) -> set[str]:
    """Purpose: what is left. Inputs: session. Output: event ids."""
    return set(session.scalars(select(EventRecord.event_id)))


def _ordinary(make_event, seconds: int = 0, **fields):
    """Purpose: an event no rule reacts to. Inputs: make_event, seconds and
    fields to change. Output: the event."""
    return make_event(seconds, **{"event_type": EventType.REQUEST_COMPLETED, "status_code": 200, **fields})


def test_an_old_event_leaves_the_database_and_the_graph(session, events, make_event, age):
    """Both copies go together."""
    old = _ordinary(make_event)
    events.add([old])
    age()
    recent = _ordinary(make_event, 5)
    events.add([recent])
    graph = _Graph()
    assert delete_expired(session, _LIMIT, graph) is False
    assert graph.forgotten == [old.event_id]
    assert _stored(session) == {recent.event_id}


def test_the_evidence_of_an_alert_is_kept(session, alerts, replay, make_event, age):
    """An alert must always be able to show why it was raised."""
    attack = [make_event(n) for n in range(5)]
    replay([*attack, _ordinary(make_event, 9)])
    age()
    delete_expired(session, _LIMIT, None)
    assert _stored(session) == {event.event_id for event in attack}
    assert all(len(alert.related_events) == 5 for alert in alerts.list())


@pytest.mark.parametrize("event_type", [EventType.INCIDENT_CREATED, EventType.INCIDENT_ESCALATED])
def test_the_history_of_an_incident_is_kept(session, events, make_event, age, event_type):
    """The graph rebuilds an incident from these when it changes again."""
    raised = _ordinary(make_event, event_type=event_type, affected_entity="incident-1")
    events.add([raised])
    age()
    delete_expired(session, _LIMIT, None)
    assert _stored(session) == {raised.event_id}


def test_an_event_still_waiting_for_the_graph_is_kept(session, events, make_event, age):
    """Otherwise a long graph outage would lose it. With no graph to wait for,
    it goes."""
    events.add([_ordinary(make_event)])
    age(awaiting_graph=True)
    delete_expired(session, _LIMIT, _Graph())
    assert len(_stored(session)) == 1
    delete_expired(session, _LIMIT, None)
    assert not _stored(session)


def test_nothing_is_deleted_while_the_graph_is_down(session, events, make_event, age):
    """The database must still name what the graph has to forget."""
    events.add([_ordinary(make_event)])
    age()
    with pytest.raises(ConnectionError):
        delete_expired(session, _LIMIT, _Graph(down=True))
    session.rollback()
    assert len(_stored(session)) == 1


def test_a_full_batch_asks_to_run_again(session, events, make_event, age, monkeypatch):
    """A large backlog is removed in small transactions."""
    monkeypatch.setattr(retention, "BATCH_SIZE", 2)
    events.add([_ordinary(make_event, n) for n in range(3)])
    age()
    assert [delete_expired(session, _LIMIT, None) for _ in range(2)] == [True, False]
    assert not _stored(session)


def test_old_rejected_events_go_too(session):
    """They are kept for inspection, not for ever."""
    session.add_all([
        RejectedEvent(raw="old", reason="x", received_at=_LIMIT - timedelta(days=1)),
        RejectedEvent(raw="new", reason="x"),
    ])
    delete_expired(session, _LIMIT, None)
    assert session.scalar(select(func.count()).select_from(RejectedEvent)) == 1
