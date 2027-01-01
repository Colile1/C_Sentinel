"""
health_watch.py - turn a failing Consul health check into an event.

A service that has stopped cannot report itself, so Consul is asked. A check
that has only just started failing is left alone: every service is briefly
"critical" between registering and its first check.

Author: Colile
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import datetime
from typing import Any

from common.events import SecurityEvent
from soc.collector.health import events_from_checks

from app.models import utc_now

_FAILING_FOR_SECONDS = 15
_REPORT_EVERY_SECONDS = 60


class HealthWatch:
    """
    Purpose: remember how long each check has been failing.
    Inputs:  read_checks - returns Consul's critical checks. clock - replaced
             in tests.
    Output:  `poll` returns the events to store.
    """

    def __init__(
        self, read_checks: Callable[[], list[dict[str, Any]]], clock: Callable[[], datetime] = utc_now
    ) -> None:
        self._read_checks = read_checks
        self._clock = clock
        self._failing_since: dict[str, datetime] = {}

    def poll(self) -> list[SecurityEvent]:
        """
        Purpose: look once.
        Inputs:  none.
        Output:  one event per check that keeps failing. Its id is made from the
                 check and the minute, so storing it again adds nothing.
        """
        now = self._clock()
        checks = {str(check.get("CheckID")): check for check in self._read_checks()}
        self._failing_since = {
            check_id: self._failing_since.get(check_id, now) for check_id in checks
        }
        period = int(now.timestamp()) // _REPORT_EVERY_SECONDS
        found = []
        for check_id, since in self._failing_since.items():
            if (now - since).total_seconds() < _FAILING_FOR_SECONDS:
                continue
            digest = hashlib.sha256(f"{check_id}|{period}".encode()).hexdigest()[:12]
            found += [
                event.model_copy(update={"event_id": f"evt-{digest}"})
                for event in events_from_checks([checks[check_id]])
            ]
        return found
