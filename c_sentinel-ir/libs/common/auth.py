"""
auth.py - the token check every service runs on every business route.

The gateway already refuses a request with no valid token. The services check
again because the gateway is not the only way to reach them: anything on the
same network can call a service port directly, and before this module such a
call could create and delete records with no token at all.

The signing settings come from `app.state.settings`, which
`create_service_app` sets, so a router only names the permission it needs.

Author: Colile
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request

from common.config import Settings
from common.errors import AuthenticationError, AuthorisationError
from common.permissions import Permission, Role, role_allows
from common.tokens import TokenClaims, decode_token, issue_token

_BEARER_PREFIX = "bearer "

# Long enough for one call and its retries, short enough that a leaked service
# token is worthless within minutes.
_SERVICE_TOKEN_MINUTES = 5


def get_bearer_token(request: Request) -> str:
    """
    Purpose: pull the raw JWT out of the Authorization header.
    Inputs:  request - the incoming request.
    Output:  the token, without its scheme.
    Raises:  `AuthenticationError` (401) when the header is absent or is not a
             bearer credential.
    """
    header = request.headers.get("Authorization", "")
    token = header[len(_BEARER_PREFIX):].strip()
    if not header.lower().startswith(_BEARER_PREFIX) or not token:
        raise AuthenticationError(
            "An `Authorization: Bearer <token>` header is required.",
            {"reason": "missing_bearer_token"},
        )
    return token


def get_current_claims(
    request: Request, token: Annotated[str, Depends(get_bearer_token)]
) -> TokenClaims:
    """
    Purpose: the authenticated caller's identity, for any protected route.
    Inputs:  request - reaches the service's settings. token - the raw JWT.
    Output:  the decoded `TokenClaims`.
    Raises:  `AuthenticationError` (401) for an expired or invalid token.
    """
    settings: Settings = request.app.state.settings
    return decode_token(
        token, secret=settings.jwt_secret, algorithm=settings.jwt_algorithm
    )


def require_permission(permission: Permission) -> Callable[..., TokenClaims]:
    """
    Purpose: build the dependency that guards one route.
    Inputs:  permission - what the route lets its caller do.
    Output:  a FastAPI dependency returning the caller's claims. It raises
             `AuthorisationError` (403, not 401: the identity was never in
             doubt) when the caller's role does not hold the permission.
    """

    def _guard(
        claims: Annotated[TokenClaims, Depends(get_current_claims)],
    ) -> TokenClaims:
        """Purpose: check one caller. Inputs: claims. Output: the same claims."""
        if not role_allows(claims.role, permission):
            raise AuthorisationError(
                "Your role does not allow this action.",
                {"required_permission": permission.value, "role": claims.role},
            )
        return claims

    return _guard


def caller_name(request: Request) -> str | None:
    """
    Purpose: the verified username behind a request, for the event stream.
    Inputs:  request - the incoming request.
    Output:  the token's `sub`, or None when there is no valid token. Never
             raises and never reads a name the client merely claims, because
             the detection rules group by this value.
    """
    if getattr(request.app.state, "settings", None) is None:
        return None
    try:
        return get_current_claims(request, get_bearer_token(request)).sub
    except AuthenticationError:
        return None


def service_token(settings: Settings) -> str:
    """
    Purpose: the credential one service presents to another.
    Inputs:  settings - names the calling service and supplies the signing key.
    Output:  a short-lived JWT with the read-only `service` role.
    """
    return issue_token(
        username=settings.service_name,
        role=Role.SERVICE.value,
        secret=settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
        expiry_minutes=_SERVICE_TOKEN_MINUTES,
    )
