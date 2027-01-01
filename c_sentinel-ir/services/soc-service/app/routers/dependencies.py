"""
dependencies.py - what the routes need, built for each request.

Author: Colile
"""

from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from common.auth import get_current_claims
from common.errors import AuthenticationError, AuthorisationError
from common.event_sender import INGEST_TOKEN_HEADER
from common.permissions import Permission, role_allows
from common.tokens import TokenClaims

from app.database import get_session
from app.repositories.alert_repository import AlertRepository
from app.repositories.event_repository import EventRepository

DatabaseSession = Annotated[Session, Depends(get_session)]


def require_ingest_token(
    request: Request, token: Annotated[str, Header(alias=INGEST_TOKEN_HEADER)] = ""
) -> None:
    """
    Purpose: let in only the services and the gateway.
    Inputs:  request - reaches the configured secret. token - what was sent.
    Output:  None. Raises `AuthenticationError` (401) for a wrong token, and
             for every token while no secret is configured.
    """
    expected = request.app.state.settings.event_ingest_token
    if not expected or not secrets.compare_digest(token.encode(), expected.encode()):
        raise AuthenticationError("A valid ingest token is required.", {"reason": "ingest_token"})


def guard_alerts(
    request: Request, claims: Annotated[TokenClaims, Depends(get_current_claims)]
) -> None:
    """
    Purpose: guard the shared alert router, whose reads and changes need
             different permissions.
    Inputs:  request - its method. claims - the caller.
    Output:  None. Raises `AuthorisationError` (403).
    """
    reading = request.method in ("GET", "HEAD")
    needed = Permission.VIEW_SECURITY if reading else Permission.CHANGE_ALERTS
    if not role_allows(claims.role, needed):
        raise AuthorisationError(
            "Your role does not allow this action.",
            {"required_permission": needed.value, "role": claims.role},
        )


def get_event_repository(session: DatabaseSession) -> EventRepository:
    """Purpose: events for one request. Inputs: session. Output: it."""
    return EventRepository(session)


def get_alert_repository(session: DatabaseSession) -> AlertRepository:
    """Purpose: alerts for one request. Inputs: session. Output: it."""
    return AlertRepository(session)
