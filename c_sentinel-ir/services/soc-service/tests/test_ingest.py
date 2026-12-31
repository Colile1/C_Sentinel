"""
test_ingest.py - what is stored, what is ignored and what is refused.

Author: Colile
"""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import RejectedEvent
from app.services.ingest_service import IngestService


def test_a_repeated_event_is_stored_once(events, make_event):
    """A sender that got no answer sends the batch again, some of it new."""
    first, second = make_event(0), make_event(1)
    service = IngestService(events)
    assert service.receive([first.to_json_dict()]).to_dict() == {
        "stored": 1, "duplicates": 0, "rejected": 0}
    again = [first.to_json_dict(), second.to_json_dict(), second.to_json_dict()]
    assert service.receive(again).to_dict() == {"stored": 1, "duplicates": 2, "rejected": 0}
    assert events.newest(10) == [second, first]


@pytest.mark.parametrize(
    "change, reason",
    [
        ({"serviceName": "somebody-else"}, "service_name"),
        ({"extra": 1}, "non-schema keys"),
        ({"timestamp": "yesterday"}, "yesterday"),
        ({"userId": "a\x00b"}, "zero byte"),
        ({"userId": "\ud800"}, "surrogates"),
    ],
)
def test_a_bad_event_is_kept_apart_and_does_not_cost_the_good_one(
    session, events, make_event, change, reason
):
    """One bad value must neither be lost silently nor block its batch."""
    good = make_event(0)
    bad = {**make_event(1).to_json_dict(), **change}
    result = IngestService(events).receive([bad, good.to_json_dict()])
    session.commit()
    assert (result.stored, result.rejected) == (1, 1)
    refused = session.scalars(select(RejectedEvent)).one()
    assert reason in refused.reason
    assert "\x00" not in refused.raw
    refused.raw.encode("utf-8")


@pytest.mark.parametrize("value", ["text", 7, None, [], {"message": "a log line"}])
def test_values_that_are_not_events_are_refused(events, value):
    """The route takes any JSON, so anything may arrive."""
    assert IngestService(events).receive([value]).rejected == 1


def test_empty_objects_are_skipped(session, events):
    """Kong sends {} for a request it had nothing to report about."""
    assert IngestService(events).receive([{}, {}]).to_dict() == {
        "stored": 0, "duplicates": 0, "rejected": 0}
    assert session.scalars(select(RejectedEvent)).all() == []


def test_a_huge_bad_value_is_cut(session, events):
    """Refused values must not fill the database."""
    IngestService(events).receive([{"message": "x" * 100_000}])
    assert len(session.scalars(select(RejectedEvent)).one().raw) == 4000
