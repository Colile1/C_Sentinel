"""
graph_load_api.py - reload the knowledge graph from the console.

Separate from graph_api.py because it is the one graph route that writes, and
the public demo must not have it.

Author: Colile
"""

from __future__ import annotations

import contextlib
import io
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from kg.loader.main import main as loader_main

from console.graph_api import require_graph
from console.settings import CAPTURED_EVENTS

router = APIRouter(prefix="/console/api/graph", tags=["graph"])


class LoadRequest(BaseModel):
    """Body of a graph load: the event source, and whether to only count."""

    source: str = "capture"
    dry_run: bool = False


@router.post("/load", summary="Reload the knowledge graph")
def load_graph(request: LoadRequest) -> Any:
    """
    Purpose: run the graph loader exactly as `python -m kg.loader.main` does,
             capturing what it prints.
    Inputs:  request - source (capture or live) and dry_run.
    Output:  {exitCode, output}. A dry run needs no Neo4j; a real load
             returns a 503 first when the graph is down.
    """
    argv = ["--file", str(CAPTURED_EVENTS)] if request.source == "capture" else []
    if request.dry_run:
        argv.append("--dry-run")
    elif (down := require_graph()) is not None:
        return down
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        exit_code = loader_main(argv)
    return {"exitCode": exit_code, "output": buffer.getvalue()}
