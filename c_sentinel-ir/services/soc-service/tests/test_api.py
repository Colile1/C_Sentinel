"""
test_api.py - the running application: who may do what, and detection by itself.

Author: Colile
"""

from __future__ import annotations

import time

import pytest


def _alerts_about(client, headers, user: str) -> list[dict]:
    """Purpose: wait for the background job. Inputs: client, headers, user.
    Output: that user's alerts; empty after five seconds without any."""
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        found = client.get("/api/v1/alerts", headers=headers).json()
        mine = [alert for alert in found if alert["affectedUser"] == user]
        if mine:
            return mine
        time.sleep(0.05)
    return []


def test_five_failed_logins_become_an_alert_with_nobody_asking(client, ingest, token_for, make_event):
    """The point of this service."""
    attack = [make_event(n, user_id="victim", source_ip=None) for n in range(5)]
    assert ingest([event.to_json_dict() for event in attack]).json()["stored"] == 5
    (alert,) = _alerts_about(client, token_for("analyst"), "victim")
    assert alert["ruleName"] == "Multiple Failed Logins"
    assert alert["relatedEvents"] == [event.event_id for event in attack]
    assert "subject" not in alert

    path = f"/api/v1/alerts/{alert['alertId']}/status"
    changed = client.patch(path, json={"status": "CLOSED"}, headers=token_for("analyst"))
    assert changed.json()["status"] == "CLOSED"


@pytest.mark.parametrize("token", ["", "wrong", "té"])
def test_events_are_taken_only_from_known_senders(client, make_event, token):
    """Anybody else could hide an attack in invented events."""
    response = client.post(
        "/api/v1/events", json=[make_event(0).to_json_dict()],
        headers=[("X-Ingest-Token", token.encode("utf-8"))],
    )
    assert response.status_code == 401


def test_a_login_token_does_not_open_the_ingest_route(client, make_event, token_for):
    """Not even an administrator's."""
    response = client.post(
        "/api/v1/events", json=make_event(0).to_json_dict(), headers=token_for("admin"))
    assert response.status_code == 401


def test_one_event_may_come_without_a_list(ingest, make_event):
    """Kong sends a single entry that way."""
    assert ingest(make_event(0, user_id="single").to_json_dict()).json()["stored"] == 1


def test_a_batch_has_a_limit(ingest):
    """Memory is finite."""
    assert ingest([{}] * 1001).status_code == 422


@pytest.mark.parametrize("role, allowed", [
    ("guest", False), ("service", False), ("analyst", True), ("admin", True)])
def test_who_may_read_and_change(client, token_for, role, allowed):
    """Events hold usernames and addresses, so a guest may not read them."""
    headers = token_for(role)
    expected = 200 if allowed else 403
    assert client.get("/api/v1/events", headers=headers).status_code == expected
    assert client.get("/api/v1/alerts", headers=headers).status_code == expected
    change = client.patch(
        "/api/v1/alerts/alt-000000000000/status", json={"status": "CLOSED"}, headers=headers)
    assert change.status_code == (404 if allowed else 403)


@pytest.mark.parametrize("path", ["/api/v1/events", "/api/v1/alerts"])
def test_reading_needs_a_token(client, path):
    """The service checks for itself; Kong is not in front of it."""
    assert client.get(path).status_code == 401


def test_events_can_be_filtered(client, ingest, token_for, make_event):
    """By each of the four fields, and by number."""
    mine = [make_event(n, user_id="filter-me", correlation_id=f"corr-f{n}") for n in range(3)]
    ingest([event.to_json_dict() for event in mine])

    def _ids(**query) -> list[str]:
        """Purpose: matching ids. Inputs: query. Output: ids."""
        found = client.get("/api/v1/events", params=query, headers=token_for("analyst")).json()
        return [event["eventId"] for event in found]

    newest_first = [event.event_id for event in reversed(mine)]
    assert _ids(user="filter-me") == newest_first
    assert _ids(user="filter-me", limit=1) == newest_first[:1]
    assert _ids(correlationId="corr-f1") == [mine[1].event_id]
    assert _ids(user="filter-me", service="incident-service") == []
    assert _ids(user="filter-me", eventType="AUTH_SUCCESS") == []


def test_receiving_events_creates_none(client, ingest, token_for):
    """Otherwise every delivery would cause another."""
    ingest([{}])
    found = client.get("/api/v1/events", headers=token_for("analyst")).json()
    assert not [event for event in found if event["endpoint"].startswith("/api/v1/events")]
