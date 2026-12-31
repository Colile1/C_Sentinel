"""
event_router.py - where events arrive and where they are read.

Author: Colile
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Query

from common.auth import require_permission
from common.errors import ValidationError
from common.event_sender import INGEST_PATH
from common.permissions import Permission

from app.repositories.event_repository import EventRepository
from app.routers.dependencies import DatabaseSession, get_event_repository, require_ingest_token
from app.services.ingest_service import IngestService

_MAX_BATCH = 1000

router = APIRouter(prefix=INGEST_PATH, tags=["events"])


@router.post(
    "", status_code=202, summary="Receive events", dependencies=[Depends(require_ingest_token)]
)
def receive_events(
    session: DatabaseSession,
    events: Annotated[EventRepository, Depends(get_event_repository)],
    payload: Annotated[Any, Body()],
) -> dict[str, int]:
    """
    Purpose: take one event or a list of them from a service or the gateway.
    Inputs:  payload - in the schema of docs/soc-events.md.
    Output:  202 with how many were stored, repeated and rejected. 401 without
             the ingest token, 422 for a batch that is too large.
    """
    values = payload if isinstance(payload, list) else [payload]
    if len(values) > _MAX_BATCH:
        raise ValidationError(f"Send at most {_MAX_BATCH} events at once.", {"received": len(values)})
    result = IngestService(events).receive(values)
    session.commit()
    return result.to_dict()


@router.get(
    "", summary="List events", dependencies=[Depends(require_permission(Permission.VIEW_SECURITY))]
)
def list_events(
    events: Annotated[EventRepository, Depends(get_event_repository)],
    event_type: Annotated[str | None, Query(alias="eventType")] = None,
    service: Annotated[str | None, Query()] = None,
    user: Annotated[str | None, Query()] = None,
    correlation_id: Annotated[str | None, Query(alias="correlationId")] = None,
    limit: Annotated[int, Query(ge=1, le=5000)] = 1000,
) -> list[dict[str, Any]]:
    """
    Purpose: the stored events, newest first.
    Inputs:  four optional exact filters, and the most to return.
    Output:  200 with a JSON array in the published schema.
    """
    found = events.newest(
        limit, event_type=event_type, service_name=service, user_id=user, correlation_id=correlation_id
    )
    return [event.to_json_dict() for event in found]
