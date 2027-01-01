"""
workspace.py - a private set of alerts for each visitor of the public demo.

Run locally, the console has one operator and one `AlertStore`. On the internet
that store would be shared: one visitor clearing it would empty another's
screen. In public mode each visitor therefore gets a random cookie and a store
of their own, held in memory only.

Author: Colile
"""

from __future__ import annotations

import secrets
from collections import OrderedDict
from collections.abc import Callable
from threading import Lock

from fastapi import Request, Response

from soc.alert_service.store import AlertStore

COOKIE_NAME = "sentinel_visitor"

# A store holds five or so alerts, so this many cost a few megabytes.
MAX_WORKSPACES = 500


class WorkspaceRegistry:
    """
    Purpose: hold every visitor's `AlertStore`, dropping the one left unused
             longest when there are too many.
    Inputs:  limit - how many to keep.
    Output:  an object with `find` and `create`, safe to call from any thread.
    """

    def __init__(self, limit: int = MAX_WORKSPACES) -> None:
        self._limit = limit
        self._stores: OrderedDict[str, AlertStore] = OrderedDict()
        self._lock = Lock()

    def __len__(self) -> int:
        """Purpose: how many workspaces are held. Inputs: none. Output: int."""
        return len(self._stores)

    def find(self, visitor_id: str | None) -> AlertStore | None:
        """
        Purpose: a visitor's store, marking it as just used.
        Inputs:  visitor_id - the cookie's value, or None.
        Output:  the store, or None when no workspace carries that id.
        """
        with self._lock:
            if visitor_id not in self._stores:
                return None
            self._stores.move_to_end(visitor_id)
            return self._stores[visitor_id]

    def create(self) -> tuple[str, AlertStore]:
        """
        Purpose: start a workspace under an id nobody can guess.
        Inputs:  none.
        Output:  (visitor id, empty store).
        """
        visitor_id, store = secrets.token_urlsafe(24), AlertStore()
        with self._lock:
            self._stores[visitor_id] = store
            while len(self._stores) > self._limit:
                self._stores.popitem(last=False)
        return visitor_id, store


def visitor_store(registry: WorkspaceRegistry) -> Callable[..., AlertStore]:
    """
    Purpose: build the dependency that replaces `get_alert_store` in public mode.
    Inputs:  registry - where the workspaces are kept.
    Output:  a FastAPI dependency returning the caller's own store.
    """

    def _store(request: Request, response: Response) -> AlertStore:
        """
        Purpose: the caller's store. A new one is kept only for a POST, which is
                 what puts something in it; otherwise every page view, and every
                 crawler, would push a real visitor's workspace out.
        Inputs:  request, response - the response receives the cookie.
        Output:  an `AlertStore`.
        """
        found = registry.find(request.cookies.get(COOKIE_NAME))
        if found is not None:
            return found
        if request.method != "POST":
            return AlertStore()
        visitor_id, store = registry.create()
        response.set_cookie(
            COOKIE_NAME, visitor_id, httponly=True, secure=True, samesite="lax"
        )
        return store

    return _store
