"""
event_repository.py - the only code that reads or writes the events tables.

Author: Colile
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import Select, delete, select, update
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from common.events import SecurityEvent
from kg.loader.load_events import INCIDENT_EVENT_TYPES
from soc.collector.reader import parse_event
from soc.collector.store import parse_timestamp

from app.models import AlertEvent, EventRecord, RejectedEvent, utc_now

_INSERTS = {"postgresql": postgresql.insert, "sqlite": sqlite.insert}


def _row(event: SecurityEvent, received_at: datetime) -> dict[str, Any]:
    """Purpose: the columns for one event. Inputs: event, received_at.
    Output: a dict keyed by column."""
    return {
        "event_id": event.event_id,
        "occurred_at": parse_timestamp(event.timestamp),
        "received_at": received_at,
        "service_name": event.service_name,
        "event_type": event.event_type.value,
        "user_id": event.user_id,
        "correlation_id": event.correlation_id,
        "affected_entity": event.affected_entity,
        "payload": event.to_json_dict(),
        "awaiting_detection": True,
        "awaiting_graph": True,
    }


class EventRepository:
    """
    Purpose: store events once each and answer the questions the API and the
             background jobs ask.
    Inputs:  session - an open SQLAlchemy session. The caller commits.
    Output:  events as `SecurityEvent`, oldest first unless a method says not.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, events: Sequence[SecurityEvent]) -> int:
        """
        Purpose: store events, ignoring any whose id is already stored. The
                 database decides, so two senders cannot both insert one.
        Inputs:  events - validated events.
        Output:  how many were new.
        """
        if not events:
            return 0
        insert = _INSERTS[self._session.get_bind().dialect.name]
        now = utc_now()
        statement = (
            insert(EventRecord)
            .values([_row(event, now) for event in events])
            .on_conflict_do_nothing(index_elements=["event_id"])
            .returning(EventRecord.event_id)
        )
        return len(self._session.scalars(statement).all())

    def reject(self, raw: str, reason: str) -> None:
        """Purpose: keep something that is not a valid event, for inspection.
        Inputs: raw - what arrived; reason. Output: None."""
        self._session.add(RejectedEvent(raw=raw, reason=reason))

    def newest(self, limit: int, **filters: str | None) -> list[SecurityEvent]:
        """
        Purpose: the listing the API serves.
        Inputs:  limit - the most to return; filters - column names and the
                 exact value wanted, None for any.
        Output:  events, newest first.
        """
        query = select(EventRecord)
        for column, value in filters.items():
            if value is not None:
                query = query.where(getattr(EventRecord, column) == value)
        order = (EventRecord.occurred_at.desc(), EventRecord.id.desc())
        return self._events(query.order_by(*order).limit(limit))

    def awaiting_detection(self, limit: int) -> list[SecurityEvent]:
        """Purpose: events the rules have not seen. Inputs: limit.
        Output: the oldest of them."""
        return self._oldest_first(select(EventRecord).where(EventRecord.awaiting_detection), limit)

    def awaiting_graph(self, limit: int) -> list[SecurityEvent]:
        """Purpose: events the graph does not have. Inputs: limit.
        Output: the oldest of them."""
        return self._oldest_first(select(EventRecord).where(EventRecord.awaiting_graph), limit)

    def between(self, start: datetime, end: datetime) -> list[SecurityEvent]:
        """Purpose: everything in a period. Inputs: start and end, both
        included. Output: the events."""
        return self._oldest_first(
            select(EventRecord).where(EventRecord.occurred_at.between(start, end))
        )

    def about(self, entities: Iterable[str], event_types: Iterable[str]) -> list[SecurityEvent]:
        """Purpose: the history of some entities. Inputs: entities, e.g.
        "incident-1"; event_types - the types wanted. Output: the events."""
        return self._oldest_first(
            select(EventRecord).where(
                EventRecord.affected_entity.in_(list(entities)),
                EventRecord.event_type.in_(list(event_types)),
            )
        )

    def cited_by(self, alert_ids: Iterable[str]) -> list[SecurityEvent]:
        """Purpose: the evidence of some alerts. Inputs: alert_ids.
        Output: the events, each once."""
        cited = select(AlertEvent.event_id).where(AlertEvent.alert_id.in_(list(alert_ids)))
        return self._oldest_first(select(EventRecord).where(EventRecord.event_id.in_(cited)))

    def mark(self, events: Iterable[SecurityEvent], column: str) -> None:
        """Purpose: record that a background job has read these events.
        Inputs: events; column - which job's flag to clear. Output: None."""
        ids = [event.event_id for event in events]
        self._session.execute(
            update(EventRecord).where(EventRecord.event_id.in_(ids)).values({column: False})
        )

    def expired(self, before: datetime, limit: int, *, in_graph: bool) -> list[str]:
        """
        Purpose: old events that nothing relies on: no alert cites them, they
                 are not an incident's history, and no job has still to read them.
        Inputs:  before - events that arrived earlier; limit - the most to
                 return; in_graph - whether the graph is one of those jobs.
        Output:  event ids, oldest first.
        """
        query = select(EventRecord.event_id).where(
            EventRecord.received_at < before,
            EventRecord.awaiting_detection.is_(False),
            EventRecord.event_type.not_in(INCIDENT_EVENT_TYPES),
            ~select(AlertEvent).where(AlertEvent.event_id == EventRecord.event_id).exists(),
        )
        if in_graph:
            query = query.where(EventRecord.awaiting_graph.is_(False))
        return [*self._session.scalars(query.order_by(EventRecord.id).limit(limit))]

    def delete(self, event_ids: Iterable[str]) -> None:
        """Purpose: remove events. Inputs: event_ids. Output: None."""
        self._session.execute(delete(EventRecord).where(EventRecord.event_id.in_([*event_ids])))

    def delete_rejected(self, before: datetime) -> None:
        """Purpose: remove old invalid events. Inputs: before - those that
        arrived earlier. Output: None."""
        self._session.execute(delete(RejectedEvent).where(RejectedEvent.received_at < before))

    def _oldest_first(
        self, query: Select[tuple[EventRecord]], limit: int | None = None
    ) -> list[SecurityEvent]:
        """Purpose: run a query in time order. Inputs: query, limit.
        Output: the events."""
        return self._events(query.order_by(EventRecord.occurred_at, EventRecord.id).limit(limit))

    def _events(self, query: Select[tuple[EventRecord]]) -> list[SecurityEvent]:
        """Purpose: run a query. Inputs: query. Output: its events."""
        payloads = self._session.scalars(query.with_only_columns(EventRecord.payload))
        return [parse_event(payload) for payload in payloads]
