"""
test_detection.py - each attack raises each alert once, however it arrives.

Author: Colile
"""

from __future__ import annotations

import random
from datetime import timedelta

import pytest

from common.events import EventType, Severity
from soc.alert_service.models import AlertStatus
from soc.rules import (
    rule_abnormal_rate, rule_failed_logins, rule_service_failure, rule_unauthorised_access,
)

from app.repositories.alert_repository import AlertRepository
from app.services import detection_service

_ATTACK = "step15-attack-events.jsonl"
_NORMAL = "step12-correlated-logs.jsonl"
_EXPECTED = [
    ("Abnormal Request Rate", "address:203.0.113.9", 8),
    ("Multiple Failed Logins", "address:203.0.113.9", 6),
    ("Multiple Failed Logins", "user:analyst-1", 6),
    ("Service Failure", "service:incident-service", 4),
    ("Unauthorised Endpoint Access", "caller:analyst-1", 3),
]


def _raised(alerts):
    """Purpose: what matters about the stored alerts. Inputs: the repository.
    Output: (rule, subject, evidence count), sorted."""
    return sorted((a.rule_name, a.subject, len(a.related_events)) for a in alerts.list())


@pytest.mark.parametrize("batch", [1, 3, 100])
def test_the_attack_raises_each_alert_once(alerts, replay, recording, batch):
    """However many events each run sees, the outcome is the same five alerts."""
    replay(recording(_ATTACK), batch)
    assert _raised(alerts) == _EXPECTED


def test_events_arriving_out_of_order_give_the_same_alerts(alerts, replay, recording):
    """Four senders deliver on their own time."""
    shuffled = recording(_ATTACK)
    random.Random(7).shuffle(shuffled)  # noqa: S311 - a repeatable order, not a secret
    replay(shuffled, 2)
    assert _raised(alerts) == _EXPECTED


def test_replaying_the_same_events_adds_nothing(alerts, replay, recording):
    """A redelivery is not a second attack."""
    replay(recording(_ATTACK), 5)
    ids = [alert.alert_id for alert in alerts.list()]
    replay(recording(_ATTACK), 5)
    assert [alert.alert_id for alert in alerts.list()] == ids


def test_ordinary_work_raises_nothing(alerts, replay, recording):
    """The recorded business workflow."""
    replay(recording(_NORMAL))
    assert alerts.list() == []


def test_an_attack_longer_than_the_window_is_one_alert(alerts, replay, make_event):
    """Twenty minutes of failures, four windows long, are one attack."""
    replay([make_event(30 * n) for n in range(41)])
    assert _raised(alerts) == [
        ("Multiple Failed Logins", "address:203.0.113.9", 41),
        ("Multiple Failed Logins", "user:analyst-1", 41),
    ]
    assert all(alert.timestamp == "2026-09-04T12:02:00Z" for alert in alerts.list())


def test_a_second_attack_later_is_a_second_alert(alerts, replay, make_event):
    """With a quiet period between, no evidence is shared."""
    replay([make_event(start + n) for start in (0, 3600) for n in range(5)])
    assert len(alerts.list()) == 4


def test_the_description_tells_of_the_largest_firing(alerts, replay, make_event):
    """A slow end to an attack must not shrink what is reported."""
    replay([make_event(n) for n in range(20)] + [make_event(310 + n) for n in range(4)])
    descriptions = {alert.subject: alert.description for alert in alerts.list()}
    assert descriptions["user:analyst-1"].startswith("20 failed logins")


def test_severity_rises_and_never_falls(alerts, replay, make_event):
    """A privileged route makes the alert HIGH, and it stays HIGH."""
    refused = {"event_type": EventType.UNAUTHORISED_ACCESS, "status_code": 403}
    paths = ["/api/v1/assets"] * 3 + ["/api/v1/auth/users"] + ["/api/v1/assets"] * 6
    replay([make_event(150 * n, endpoint=path, **refused) for n, path in enumerate(paths)])
    assert [alert.severity for alert in alerts.list()] == [Severity.HIGH]


def test_a_closed_alert_stays_closed_unless_the_attack_goes_on(session, replay, make_event):
    """Closing is respected for what was known, not for what comes after."""
    after_six_seconds = AlertRepository(session, clock=lambda: detection_time)
    detection_time = detection_service.parse_timestamp(make_event(6).timestamp)
    replay([make_event(n) for n in range(5)])
    first = {alert.alert_id for alert in after_six_seconds.list()}
    for alert_id in first:
        after_six_seconds.set_status(alert_id, AlertStatus.CLOSED)

    replay([make_event(5)])
    assert {alert.alert_id for alert in after_six_seconds.list()} == first

    replay([make_event(20), make_event(21)])
    opened = after_six_seconds.list(status=AlertStatus.OPEN)
    assert len(opened) == 2 and not first & {alert.alert_id for alert in opened}


def test_an_acknowledged_alert_grows_without_reopening(alerts, replay, make_event):
    """The analyst already has it."""
    replay([make_event(n) for n in range(5)])
    for alert in alerts.list():
        alerts.set_status(alert.alert_id, AlertStatus.ACKNOWLEDGED)
    replay([make_event(10)])
    assert {(a.status, len(a.related_events)) for a in alerts.list()} == {
        (AlertStatus.ACKNOWLEDGED, 6)}


def test_a_failed_run_is_repeated_in_full(monkeypatch, session, events, alerts, make_event):
    """Alerts and progress are saved together or not at all."""
    events.add([make_event(n) for n in range(5)])
    session.commit()
    with monkeypatch.context() as patch:
        patch.setattr(detection_service, "evaluate_all", lambda *_: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            detection_service.detect(session)
        session.rollback()
    detection_service.detect(session)
    assert len(alerts.list()) == 2


def test_the_lookback_covers_every_rule():
    """A rule with a longer window would silently miss events."""
    rules = (rule_abnormal_rate, rule_failed_logins, rule_service_failure, rule_unauthorised_access)
    longest = max(rule.DETECTION_WINDOW for rule in rules)
    assert timedelta(0) < longest <= detection_service.LOOKBACK
