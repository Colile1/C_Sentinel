"""
dependencies.py - the FastAPI wiring auth-service's routes depend on.

Routers stay HTTP-only by taking their collaborators from here: a session and
the services built on it. The token check and the role check are shared with the
other services and live in `common.auth`.

Author: Colile
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from common.config import Settings, get_settings
from common.correlation import get_correlation_id

from app.database import SERVICE_NAME, get_session
from app.repositories.user_repository import UserRepository
from app.services.auth_service import AuthService
from app.services.user_admin_service import UserAdminService


def get_service_settings() -> Settings:
    """
    Purpose: this service's settings, as a dependency so tests can override it
             without touching the environment.
    Inputs:  none.
    Output:  the cached `Settings` for auth-service.
    """
    return get_settings(SERVICE_NAME)


def get_auth_service(
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_service_settings)],
) -> AuthService:
    """
    Purpose: build the business-logic object for one request.
    Inputs:  the request-scoped session and the service settings.
    Output:  an `AuthService` over a repository bound to that session.
    """
    return AuthService(UserRepository(session), settings)


def get_user_admin_service(
    session: Annotated[Session, Depends(get_session)],
) -> UserAdminService:
    """
    Purpose: build the account-management object for one request. It needs no
             settings: creating a user signs nothing.
    Inputs:  the request-scoped session.
    Output:  a `UserAdminService` over a repository bound to that session.
    """
    return UserAdminService(UserRepository(session))


def get_request_correlation_id() -> str:
    """
    Purpose: the correlation id bound to this request by the middleware, so the
             authentication events join the rest of the workflow.
    Inputs:  none.
    Output:  the current correlation id.
    """
    return get_correlation_id()
