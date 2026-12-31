"""
alert_repository.py - alerts in the database, behind the interface of the
in-memory `soc.alert_service.store.AlertStore`.

Sharing that interface is what lets `soc/alert_service/router.py` serve these
alerts unchanged.

Author: Colile
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable
from datetime import datetime

from sqlalchemy import Select, select, update
from sqlalchemy.orm import Session

from common.errors import NotFoundError
from common.events import Severity
from soc.alert_service.models import Alert, AlertStatus
from soc.rules.base import format_timestamp

from app.models import AlertEvent, AlertRecord, EventRecord, utc_now


class AlertRepository:
    """
    Purpose: read and change stored alerts.
    Inputs:  session - an open session; status changes commit, everything else
             leaves that to the caller. clock - replaced in tests.
    Output:  alerts in the published schema.
    """

    def __init__(self, session: Session, clock: Callable[[], datetime] = utc_now) -> None:
        self._session = session
        self._clock = clock

    def get(self, alert_id: str) -> Alert:
        """Purpose: one alert. Inputs: alert_id. Output: the alert.
        Raises: `NotFoundError` when there is none."""
        return self._published([self._record(alert_id)])[0]

    def list(
        self,
        *,
        severity: Severity | None = None,
        affected_service: str | None = None,
        status: AlertStatus | None = None,
    ) -> list[Alert]:
        """Purpose: the alert listing. Inputs: three optional exact filters.
        Output: alerts, newest first."""
        query = select(AlertRecord)
        if severity is not None:
            query = query.where(AlertRecord.severity == severity.value)
        if affected_service is not None:
            query = query.where(AlertRecord.affected_service == affected_service)
        if status is not None:
            query = query.where(AlertRecord.status == status.value)
        return self._find(query.order_by(AlertRecord.raised_at.desc(), AlertRecord.alert_id.desc()))

    def set_status(self, alert_id: str, status: AlertStatus) -> Alert:
        """Purpose: move an alert through its lifecycle. Inputs: alert_id and
        the new status. Output: the changed alert. Raises: `NotFoundError`."""
        record = self._record(alert_id)
        if record.status != status.value:
            record.status = status.value
            record.closed_at = self._clock() if status is AlertStatus.CLOSED else None
            record.revision += 1
            self._session.commit()
        return self._published([record])[0]

    def awaiting_graph(self, limit: int) -> list[tuple[Alert, int]]:
        """
        Purpose: alerts the graph has not got, or has in an older state. One
                 whose evidence is not in the graph yet waits, because its links
                 to that evidence could not be made.
        Inputs:  limit - the most to return.
        Output:  (alert, the revision read), oldest first.
        """
        missing_evidence = (
            select(AlertEvent.alert_id)
            .join(EventRecord, EventRecord.event_id == AlertEvent.event_id)
            .where(EventRecord.awaiting_graph)
        )
        records = self._session.scalars(
            select(AlertRecord)
            .where(
                AlertRecord.revision != AlertRecord.graph_revision,
                AlertRecord.alert_id.not_in(missing_evidence),
            )
            .order_by(AlertRecord.raised_at)
            .limit(limit)
        ).all()
        return [*zip(self._published(records), (record.revision for record in records), strict=True)]

    def mark_in_graph(self, loaded: Iterable[tuple[Alert, int]]) -> None:
        """Purpose: record what the graph now holds. The revision is the one
        read, so a change made meanwhile is loaded next time. Inputs: loaded -
        as `awaiting_graph` returned it. Output: None."""
        for alert, revision in loaded:
            self._session.execute(
                update(AlertRecord)
                .where(AlertRecord.alert_id == alert.alert_id)
                .values(graph_revision=revision)
            )

    def citing_between(self, start: datetime, end: datetime) -> list[Alert]:
        """Purpose: alerts with evidence in a period. Inputs: start and end,
        both included. Output: the alerts."""
        citing = (
            select(AlertEvent.alert_id)
            .join(EventRecord, EventRecord.event_id == AlertEvent.event_id)
            .where(EventRecord.occurred_at.between(start, end))
        )
        return self._find(select(AlertRecord).where(AlertRecord.alert_id.in_(citing)))

    def _record(self, alert_id: str) -> AlertRecord:
        """Purpose: one row. Inputs: alert_id. Output: it, or NotFoundError."""
        record = self._session.get(AlertRecord, alert_id)
        if record is None:
            raise NotFoundError(f"No alert with id {alert_id!r}.", {"alertId": alert_id})
        return record

    def _find(self, query: Select[tuple[AlertRecord]]) -> list[Alert]:
        """Purpose: run a query. Inputs: query. Output: its alerts."""
        return self._published(self._session.scalars(query).all())

    def _published(self, records: Iterable[AlertRecord]) -> list[Alert]:
        """Purpose: rows as published alerts, reading all their evidence in one
        query. Inputs: records. Output: alerts in the same order."""
        records = [*records]
        evidence: dict[str, list[str]] = defaultdict(list)
        rows = self._session.execute(
            select(AlertEvent.alert_id, AlertEvent.event_id)
            .join(EventRecord, EventRecord.event_id == AlertEvent.event_id)
            .where(AlertEvent.alert_id.in_([record.alert_id for record in records]))
            .order_by(EventRecord.occurred_at, EventRecord.id)
        )
        for alert_id, event_id in rows:
            evidence[alert_id].append(event_id)
        return [
            Alert(
                alert_id=record.alert_id,
                timestamp=format_timestamp(record.raised_at),
                rule_name=record.rule_name,
                subject=record.subject,
                severity=Severity(record.severity),
                status=AlertStatus(record.status),
                description=record.description,
                related_events=tuple(evidence[record.alert_id]),
                affected_service=record.affected_service,
                affected_user=record.affected_user,
                affected_entity=record.affected_entity,
                recommended_action=record.recommended_action,
            )
            for record in records
        ]
