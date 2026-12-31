"""
status.py - when the graph was last loaded, kept in the graph itself.

The hosted demo reloads its graph every day. This stamp is how a person, and the
job that does it, can see that yesterday's run really happened. It also counts
as the write that stops the free database from being paused for inactivity.

Author: Colile
"""

from __future__ import annotations

from neo4j import Session

from kg.loader.connection import run_query


def mark_loaded(session: Session) -> None:
    """Purpose: record that a load just finished. Inputs: an open session.
    Output: None; writes the one `GraphStatus` node."""
    session.run("MERGE (s:GraphStatus {name: 'load'}) SET s.loadedAt = datetime()").consume()


def last_loaded() -> str | None:
    """Purpose: when the graph was last loaded. Inputs: none.
    Output: an ISO-8601 time, or None when no load has been recorded."""
    rows = run_query("MATCH (s:GraphStatus {name: 'load'}) RETURN toString(s.loadedAt) AS at")
    return rows[0]["at"] if rows else None
