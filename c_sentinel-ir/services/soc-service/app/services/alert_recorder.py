"""
alert_recorder.py - decide whether a firing is a new alert or one already known.

The rules look at a sliding window, so one attack fires again with every event
it adds. Two firings are the same alert when rule and subject match and they
share evidence. A window drawn on the clock instead would split an attack that
crosses its edge.

Author: Colile
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import case, select
from sqlalchemy.orm import Session

from common.events import Severity
from soc.alert_service.models import Alert, AlertStatus
from soc.collector.store import parse_timestamp

from app.models import AlertEvent, AlertRecord, EventRecord

_SEVERITY_ORDER = [severity.value for severity in Severity]


class AlertRecorder:
    """
    Purpose: turn rule firings into stored alerts without repeats.
    Inputs:  session - an open session; the caller commits.
    Output:  `record` returns True when it raised a new alert.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def record(self, firing: Alert) -> bool:
        """
        Purpose: store one firing.
        Inputs:  firing - what a rule returned.
        Output:  True for a new alert; False when it added to a known one, or
                 only repeated what a closed one already covered.
        """
        known = self._same_alert(firing)
        if known is not None and known.status != AlertStatus.CLOSED.value:
            self._extend(known, firing)
            return False
        if known is not None and not self._goes_on_after(firing, known.closed_at):
            return False
        self._raise(firing)
        return True

    def _same_alert(self, firing: Alert) -> AlertRecord | None:
        """Purpose: the alert this firing belongs to. Inputs: firing.
        Output: it, an open one before a closed one, or None."""
        cites = select(AlertEvent.alert_id).where(AlertEvent.event_id.in_(firing.related_events))
        closed_last = case((AlertRecord.status == AlertStatus.CLOSED.value, 1), else_=0)
        return self._session.scalars(
            select(AlertRecord)
            .where(
                AlertRecord.rule_name == firing.rule_name,
                AlertRecord.subject == firing.subject,
                AlertRecord.alert_id.in_(cites),
            )
            .order_by(closed_last, AlertRecord.raised_at.desc())
            .limit(1)
        ).first()

    def _goes_on_after(self, firing: Alert, closed_at: datetime | None) -> bool:
        """Purpose: whether the attack continued after an analyst closed its
        alert. Inputs: firing, closed_at. Output: bool."""
        newer = select(EventRecord.id).where(
            EventRecord.event_id.in_(firing.related_events), EventRecord.occurred_at > closed_at
        )
        return self._session.scalars(newer.limit(1)).first() is not None

    def _raise(self, firing: Alert) -> None:
        """Purpose: store a new alert. Inputs: firing. Output: None."""
        self._session.add(
            AlertRecord(
                **firing.model_dump(exclude={"timestamp", "related_events"}, mode="json"),
                subject=firing.subject,
                raised_at=parse_timestamp(firing.timestamp),
                peak_events=len(firing.related_events),
            )
        )
        self._session.flush()
        self._cite(firing.alert_id, firing.related_events)

    def _extend(self, record: AlertRecord, firing: Alert) -> None:
        """Purpose: add what a further firing found. Its description replaces
        the old one only when it covers at least as many events, so an alert
        never reports a smaller attack than the one seen. Inputs: record,
        firing. Output: None."""
        cited = select(AlertEvent.event_id).where(AlertEvent.alert_id == record.alert_id)
        known = set(self._session.scalars(cited))
        new = [event_id for event_id in firing.related_events if event_id not in known]
        if not new:
            return
        self._cite(record.alert_id, new)
        record.severity = max(record.severity, firing.severity.value, key=_SEVERITY_ORDER.index)
        if len(firing.related_events) >= record.peak_events:
            record.peak_events = len(firing.related_events)
            record.description = firing.description
            record.affected_service = firing.affected_service
            record.affected_user = firing.affected_user
            record.affected_entity = firing.affected_entity
        record.revision += 1
        self._session.flush()

    def _cite(self, alert_id: str, event_ids: list[str] | tuple[str, ...]) -> None:
        """Purpose: link evidence. Inputs: alert_id, event_ids. Output: None."""
        self._session.add_all(
            AlertEvent(alert_id=alert_id, event_id=event_id) for event_id in event_ids
        )
        self._session.flush()
