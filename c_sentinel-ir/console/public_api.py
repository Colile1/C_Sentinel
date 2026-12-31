"""
public_api.py - what the public demo tells the browser about itself.

The local console's `/status` and `/config` list every internal address and the
admin's username. These two answer the same questions for a stranger: which
screens exist, whether AI answers are available, and whether the graph is up.

Author: Colile
"""

from __future__ import annotations

import os

from fastapi import APIRouter

from console.stack_status import bolt_reachable

router = APIRouter(prefix="/console/api", tags=["status"])

#: The screens a visitor can open, first one shown first.
PUBLIC_SCREENS = ("start", "events", "alerts", "graph", "ask")


@router.get("/config", summary="Which screens the demo offers")
def public_config() -> dict[str, object]:
    """
    Purpose: tell the page to run in public mode.
    Inputs:  none.
    Output:  the screens and whether AI phrasing is configured. No address,
             username or version.
    """
    return {
        "publicMode": True,
        "screens": list(PUBLIC_SCREENS),
        "aiAvailable": bool(os.environ.get("GEMINI_API_KEY")),
        "tools": [],
    }


@router.get("/status", summary="Whether the demo is fully working")
def public_status() -> dict[str, object]:
    """
    Purpose: the health of the two parts a visitor uses.
    Inputs:  none.
    Output:  the same shape as the local `/status`, without links.
    """
    graph_up = bolt_reachable()
    components = [
        {"name": "Console", "up": True},
        {"name": "Knowledge graph", "up": graph_up},
    ]
    return {"components": components, "up": 1 + graph_up, "total": len(components)}
