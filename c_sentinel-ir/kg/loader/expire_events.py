"""
expire_events.py - remove old events from the graph.

Author: Colile
"""

from __future__ import annotations

from kg.loader.writes import Write


def forget_events(event_ids: list[str]) -> list[Write]:
    """
    Purpose: delete the named events and their links. One that an alert cites
             is left, because it is that alert's evidence.
    Inputs:  event_ids - the events to forget. Any the graph lacks are ignored.
    Output:  a list of `Write`.
    """
    return [
        Write(
            "MATCH (e:Event) WHERE e.eventId IN $eventIds "
            "AND NOT (e)-[:CREATED_ALERT]->() DETACH DELETE e",
            {"eventIds": event_ids},
            "expiry",
        )
    ]
