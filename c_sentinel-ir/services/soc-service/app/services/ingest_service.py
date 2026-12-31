"""
ingest_service.py - sort what arrives into stored, repeated and refused.

Author: Colile
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from typing import Any

from common.events import SecurityEvent
from soc.collector.reader import MalformedEventError, parse_event
from soc.collector.store import parse_timestamp

from app.repositories.event_repository import EventRepository

# Enough to recognise what was sent, without storing whatever size it was.
_KEPT_CHARACTERS = 4000


@dataclass
class IngestResult:
    """How many of the received values went where."""

    stored: int = 0
    duplicates: int = 0
    rejected: int = 0

    def to_dict(self) -> dict[str, int]:
        """Purpose: the response body. Inputs: none. Output: a dict."""
        return asdict(self)


def _check_storable(event: SecurityEvent) -> None:
    """
    Purpose: refuse the two things the schema allows and the database does not:
             a time in another format, and text PostgreSQL cannot hold. Left
             in, one such event would fail its whole batch on every retry.
    Inputs:  event - a schema-valid event.
    Output:  None. Raises `ValueError` naming the problem.
    """
    parse_timestamp(event.timestamp)
    for name, value in event.to_json_dict().items():
        if isinstance(value, str):
            if "\x00" in value:
                raise ValueError(f"{name} holds a zero byte")
            value.encode("utf-8")


class IngestService:
    """
    Purpose: validate received values and store the events among them.
    Inputs:  events - where to put them.
    Output:  `receive` reports what happened to each.
    """

    def __init__(self, events: EventRepository) -> None:
        self._events = events

    def receive(self, values: Iterable[Any]) -> IngestResult:
        """
        Purpose: take in one batch. One bad value never costs the others.
        Inputs:  values - decoded JSON. An empty object is skipped: Kong sends
                 one for each request it had nothing to report about.
        Output:  the counts.
        """
        result, valid = IngestResult(), []
        for value in values:
            if value == {}:
                continue
            try:
                event = parse_event(value)
                _check_storable(event)
                valid.append(event)
            except (MalformedEventError, ValueError) as exc:
                # ASCII with escapes, so this text can always be stored.
                raw, reason = json.dumps(value, default=str), ascii(str(exc))[1:-1]
                self._events.reject(raw[:_KEPT_CHARACTERS], reason[:_KEPT_CHARACTERS])
                result.rejected += 1
        result.stored = self._events.add(valid)
        result.duplicates = len(valid) - result.stored
        return result
