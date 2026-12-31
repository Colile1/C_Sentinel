"""
permissions.py - who may do what, as one table every service reads.

A router names the permission a route needs; this file alone decides which
roles hold it. Keeping the table in one place is what stops the three services
from drifting into three different ideas of what an analyst may do.

Pure: no HTTP, no settings, no FastAPI.

Author: Colile
"""

from __future__ import annotations

from enum import Enum


class Role(str, Enum):
    """
    Every role a token may carry. `SERVICE` belongs to a service calling another
    service and is never given to a person: auth-service's own account schema
    does not offer it.
    """

    GUEST = "guest"
    ANALYST = "analyst"
    ADMIN = "admin"
    SERVICE = "service"


class Permission(str, Enum):
    """The actions a route can require."""

    VIEW = "view"
    CREATE_INCIDENT = "create_incident"
    CHANGE_OWN_INCIDENT = "change_own_incident"
    CHANGE_ANY_INCIDENT = "change_any_incident"
    EDIT_ASSETS = "edit_assets"
    DELETE = "delete"
    MANAGE_USERS = "manage_users"
    VIEW_SECURITY = "view_security"
    CHANGE_ALERTS = "change_alerts"


_GUEST = frozenset(
    {Permission.VIEW, Permission.CREATE_INCIDENT, Permission.CHANGE_OWN_INCIDENT}
)
_ANALYST = _GUEST | {
    Permission.CHANGE_ANY_INCIDENT,
    Permission.EDIT_ASSETS,
    Permission.VIEW_SECURITY,
    Permission.CHANGE_ALERTS,
}

ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.GUEST: _GUEST,
    Role.ANALYST: _ANALYST,
    Role.ADMIN: frozenset(Permission),
    Role.SERVICE: frozenset({Permission.VIEW}),
}


def role_allows(role: str, permission: Permission) -> bool:
    """
    Purpose: whether a role holds a permission.
    Inputs:  role - the role string from a token. permission - the action.
    Output:  True when the table grants it. An unknown role holds nothing, so a
             token carrying one is refused rather than trusted.
    """
    try:
        return permission in ROLE_PERMISSIONS[Role(role)]
    except ValueError:
        return False
