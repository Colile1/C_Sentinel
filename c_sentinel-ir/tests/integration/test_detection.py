"""
test_detection.py - the stack notices an attack by itself, and does not need
its watcher to work.

Author: Colile
"""

from __future__ import annotations

import sys
import time
import uuid
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from kg.loader.connection import run_query  # noqa: E402
from soc.collector.soc_service import SocServiceClient  # noqa: E402

pytestmark = pytest.mark.integration

_WITHIN_SECONDS = 45
#: Creating an incident takes well under a second; waiting for soc-service
#: would take at least its sender's three-second timeout.
_UNDELAYED_SECONDS = 2.5


def _eventually(look, what: str):
    """Purpose: wait for the background jobs. Inputs: look - returns something
    once it is there; what - for the failure message. Output: what it found."""
    deadline = time.monotonic() + _WITHIN_SECONDS
    while time.monotonic() < deadline:
        try:
            if found := look():
                return found
        except Exception as exc:  # noqa: BLE001 - soc-service may still be starting
            what = f"{what} (last error: {exc})"
        time.sleep(1)
    pytest.fail(f"Not within {_WITHIN_SECONDS}s: {what}"[:500])


def _fail_to_sign_in(client: httpx.Client, user: str, times: int = 5) -> None:
    """Purpose: the attack. Inputs: client, user, times. Output: None."""
    for _ in range(times):
        response = client.post("/auth/login", json={"username": user, "password": "wrong-one"})
        assert response.status_code == 401, response.text


def _alerts_for(user: str) -> list:
    """Purpose: the findings about one account. The same attack is also reported
    under its source address, in an alert an earlier test may have opened.
    Inputs: user. Output: the alerts."""
    return [
        alert for alert in SocServiceClient().list()
        if alert.affected_user == user and " failed logins from " not in alert.description
    ]


def _graph_entry(alert_id: str) -> dict | None:
    """Purpose: what the graph knows of an alert. Inputs: alert_id. Output:
    its evidence count and technique, or None."""
    rows = run_query(
        "MATCH (e:Event)-[:CREATED_ALERT]->(a:Alert {alertId: $alertId})-[:INDICATES]->(t:Threat) "
        "RETURN count(DISTINCT e) AS events, collect(DISTINCT t.techniqueId) AS techniques",
        alertId=alert_id,
    )
    return rows[0] if rows and rows[0]["events"] else None


def test_five_failed_logins_reach_the_graph_with_nobody_asking(anon_client):
    """
    Purpose: the whole path - service, queue, soc-service, rules, database and
             graph - with one alert at the end of it, under one id.
    Inputs:  a client without a token.
    Output:  assertions; no return.
    """
    user = f"itest-{uuid.uuid4().hex[:8]}"
    _fail_to_sign_in(anon_client, user)
    alerts = _eventually(lambda: _alerts_for(user), "an alert for the account")
    # One attack, one finding about the account: not "unauthorised access" too.
    assert [alert.rule_name for alert in alerts] == ["Multiple Failed Logins"]
    entry = _eventually(lambda: _graph_entry(alerts[0].alert_id), "the alert in the graph")
    assert entry == {"events": 5, "techniques": ["T1110"]}


def test_a_refusal_at_the_gateway_has_one_event_under_one_id(anon_client, correlation_id, compose):
    """
    Purpose: Kong writes its event to the log and sends it. Both copies must be
             the same event, and a service's refusal must not be repeated.
    Inputs:  a client without a token, its correlation id, the compose runner.
    Output:  assertions; no return.
    """
    assert anon_client.get("/assets").status_code == 401

    def _stored() -> list:
        """Purpose: this request's events. Inputs: none. Output: them."""
        return [e for e in SocServiceClient().events() if e.correlation_id == correlation_id]

    (event,) = _eventually(_stored, "Kong's event in soc-service")
    assert (event.service_name, event.user_id) == ("api-gateway", None)
    log = compose("logs", "--no-log-prefix", "--tail", "500", "kong").stdout
    assert event.event_id in log


@pytest.mark.stack_mutating
def test_the_business_goes_on_while_soc_service_is_stopped(
    auth_client, anon_client, seeded_asset_id, compose
):
    """
    Purpose: a broken watcher must not slow or break anything, and what happened
             meanwhile must still be noticed once it is back.
    Inputs:  the clients, an asset id, the compose runner.
    Output:  assertions; no return.
    """
    user = f"itest-{uuid.uuid4().hex[:8]}"
    incident = {"title": "Made while soc-service is stopped", "description": "Integration test.",
                "severity": "LOW", "asset_id": seeded_asset_id}
    assert auth_client.post("/incidents", json=incident).status_code == 201
    assert compose("stop", "soc-service").returncode == 0, "could not stop soc-service"
    try:
        for _ in range(3):
            started = time.monotonic()
            assert auth_client.post("/incidents", json=incident).status_code == 201
            assert time.monotonic() - started < _UNDELAYED_SECONDS
        _fail_to_sign_in(anon_client, user)
    finally:
        compose("start", "soc-service")
    (alert,) = _eventually(lambda: _alerts_for(user), "the attack made during the outage")
    assert len(alert.related_events) == 5
