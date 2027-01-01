"""
retention.py - delete old events, except the ones something still relies on.

Author: Colile
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from kg.loader.expire_events import forget_events
from kg.loader.writes import apply

from app.repositories.event_repository import EventRepository

_logger = logging.getLogger(__name__)

BATCH_SIZE = 500


def delete_expired(session: Session, before: datetime, graph: Any | None) -> bool:
    """
    Purpose: remove one batch of old events. The graph goes first: if that
             fails, the database still knows which events to try again.
    Inputs:  session - an open database session. before - delete what arrived
             earlier. graph - an open Neo4j session, or None without a graph.
    Output:  True when a full batch was removed and more may be waiting.
    """
    events = EventRepository(session)
    expired = events.expired(before, BATCH_SIZE, in_graph=graph is not None)
    if expired and graph is not None:
        apply(graph, forget_events(expired))
    events.delete(expired)
    events.delete_rejected(before)
    session.commit()
    if expired:
        _logger.info("Deleted %d old events", len(expired))
    return len(expired) == BATCH_SIZE
