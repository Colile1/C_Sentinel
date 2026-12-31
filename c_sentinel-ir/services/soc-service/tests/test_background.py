"""
test_background.py - the timer survives failures, and health becomes events.

Author: Colile
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone

from app.services.health_watch import HealthWatch
from app.services.worker import Worker

_CHECK = {
    "CheckID": "service:asset-1", "Name": "asset", "ServiceName": "asset-service",
    "Status": "critical", "Output": "connection refused",
}


def test_a_failing_job_is_retried_and_logged_once(caplog):
    """An hour without a database must not write an hour of log lines."""
    outcomes = [ValueError("no"), ValueError("no"), ValueError("no"), None]

    def _job() -> bool:
        """Purpose: fail three times. Inputs: none. Output: False."""
        outcome = outcomes.pop(0)
        if outcome:
            raise outcome
        return False

    worker = Worker("detection", 1, _job)
    with caplog.at_level(logging.WARNING):
        for _ in range(4):
            worker.run_once()
    assert [record.getMessage() for record in caplog.records] == [
        "detection is failing and will keep trying: no", "detection works again"]


def test_a_backlog_is_worked_off_without_waiting_and_stop_ends_it():
    """The interval is for idle times only."""
    runs = []

    def _job() -> bool:
        """Purpose: ask for five runs. Inputs: none. Output: bool."""
        runs.append(1)
        return len(runs) < 5

    worker = Worker("detection", 60, _job)
    started = time.monotonic()
    worker.start()
    while len(runs) < 5 and time.monotonic() - started < 5:
        time.sleep(0.005)
    worker.stop()
    assert len(runs) == 5
    assert time.monotonic() - started < 5


class _Clock:
    """A clock the test moves. Inputs: none. Output: a callable."""

    def __init__(self) -> None:
        self.now = datetime(2026, 9, 4, 12, 0, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        """Purpose: the time. Inputs: none. Output: it."""
        return self.now

    def forward(self, seconds: int) -> None:
        """Purpose: let time pass. Inputs: seconds. Output: None."""
        self.now += timedelta(seconds=seconds)


def test_only_a_check_that_keeps_failing_is_reported():
    """A service is critical for a moment every time it starts."""
    clock, critical = _Clock(), [_CHECK]
    watch = HealthWatch(lambda: critical, clock)
    assert watch.poll() == []
    clock.forward(10)
    assert watch.poll() == []
    clock.forward(10)
    assert [event.service_name for event in watch.poll()] == ["asset-service"]

    critical.clear()
    assert watch.poll() == []
    critical.append(_CHECK)
    clock.forward(60)
    assert watch.poll() == []


def test_a_long_failure_is_one_event_a_minute():
    """Its id repeats within the minute, so the database keeps one."""
    clock = _Clock()
    watch = HealthWatch(lambda: [_CHECK], clock)
    watch.poll()
    ids = []
    for _ in range(36):
        clock.forward(5)
        ids += [event.event_id for event in watch.poll()]
    assert 3 <= len(set(ids)) <= 4
