"""
test_auth.py - the shared token check, and the name put on the event stream.

Author: Colile
"""

from __future__ import annotations

from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from common.auth import caller_name, require_permission, service_token
from common.config import Settings
from common.error_handlers import install_error_handlers
from common.permissions import Permission, role_allows
from common.tokens import TokenClaims, issue_token

SETTINGS = Settings(
    service_name="incident-service",
    database_url="sqlite://",
    jwt_secret="test-secret-at-least-16-chars",
    consul_enabled=False,
)

# At module level because FastAPI resolves the route annotations from here.
GUARD = require_permission(Permission.EDIT_ASSETS)


@pytest.fixture
def client() -> TestClient:
    """Purpose: an app with one route needing EDIT_ASSETS and one open route
    that reports the caller. Inputs: none. Output: a TestClient."""
    app = FastAPI()
    app.state.settings = SETTINGS
    install_error_handlers(app)

    @app.get("/guarded")
    def guarded(claims: Annotated[TokenClaims, Depends(GUARD)]) -> str:
        """The caller's name, for callers who may edit assets."""
        return claims.sub

    @app.get("/who")
    def who(name: Annotated[str | None, Depends(caller_name)]) -> str | None:
        """The caller's name, for anybody."""
        return name

    return TestClient(app)


def _bearer(role: str, secret: str = SETTINGS.jwt_secret) -> dict[str, str]:
    """Purpose: a header for `role`. Inputs: role, key. Output: headers."""
    token = issue_token(
        username="colile", role=role, secret=secret, algorithm="HS256", expiry_minutes=5
    )
    return {"Authorization": f"Bearer {token}"}


def test_the_guard_tells_401_from_403(client: TestClient) -> None:
    """No or bad token is 401; a good token without the permission is 403."""
    assert client.get("/guarded").status_code == 401
    assert client.get("/guarded", headers={"Authorization": "Bearer "}).status_code == 401
    forged = _bearer("admin", secret="somebody-elses-secret-key")
    assert client.get("/guarded", headers=forged).status_code == 401
    assert client.get("/guarded", headers=_bearer("guest")).status_code == 403
    assert client.get("/guarded", headers=_bearer("analyst")).json() == "colile"


def test_only_a_verified_name_is_reported(client: TestClient) -> None:
    """A forged or absent token names nobody, and never fails the request."""
    assert client.get("/who", headers=_bearer("guest")).json() == "colile"
    assert client.get("/who").json() is None
    forged = _bearer("admin", secret="somebody-elses-secret-key")
    assert client.get("/who", headers=forged).json() is None


def test_a_service_token_can_only_read(client: TestClient) -> None:
    """One service calling another gets the read-only role."""
    headers = {"Authorization": f"Bearer {service_token(SETTINGS)}"}
    assert client.get("/who", headers=headers).json() == "incident-service"
    assert client.get("/guarded", headers=headers).status_code == 403


def test_an_unknown_role_holds_nothing() -> None:
    """A role the table does not name is refused, not trusted."""
    assert not any(role_allows("superuser", permission) for permission in Permission)
    assert all(role_allows("admin", permission) for permission in Permission)
