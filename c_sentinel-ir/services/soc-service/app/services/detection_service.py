"""
detection_service.py - run the rules over new events as they arrive.

The rules are evaluated as of the second in which each new event happened, not
as of now. The outcome therefore does not depend on when the timer fires, and
events delivered late, after an outage, are still judged in their own time.

Author: Colile
"""

from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy.orm import Session

from soc.collector.store import EventStore, parse_timestamp
from soc.rules.catalogue import evaluate_all

from app.repositories.event_repository import EventRepository
from app.services.alert_recorder import AlertRecorder

_logger = logging.getLogger(__name__)

# At least as long as the longest window any rule uses; a test checks this.
LOOKBACK = timedelta(minutes=10)
BATCH_SIZE = 500


def detect(session: Session) -> bool:
    """
    Purpose: evaluate the rules for one batch of events they have not seen, and
             store the alerts. Everything is committed together, so a failure
             part-way is simply repeated.
    Inputs:  session - an open session.
    Output:  True when a full batch was handled and more may be waiting.
    """
    events = EventRepository(session)
    batch = events.awaiting_detection(BATCH_SIZE)
    if not batch:
        return False
    first, last = (parse_timestamp(batch[i].timestamp) for i in (0, -1))
    # An event that arrives late can complete a pattern with events that came
    # after it, so the seconds that follow are evaluated again as well.
    nearby = events.between(first - LOOKBACK, last + LOOKBACK)
    store = EventStore()
    store.extend(nearby)
    moments = {parse_timestamp(event.timestamp) for event in nearby}

    recorder = AlertRecorder(session)
    raised = 0
    for moment in sorted(moment for moment in moments if moment >= first):
        raised += sum(recorder.record(firing) for firing in evaluate_all(store, moment))
    events.mark(batch, "awaiting_detection")
    session.commit()
    if raised:
        _logger.warning("Detection raised %d new alerts", raised)
    return len(batch) == BATCH_SIZE
