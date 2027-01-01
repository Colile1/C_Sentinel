"""
test_console.py - the console's HTTP contract, with no containers running.

Everything here runs against the committed attack capture or against a
deliberately closed port, so the suite proves the console's own behaviour -
the routes exist, the SOC workflow round-trips through the shared alert store,
a missing gateway or graph is a plain error rather than a hang, and the
Operations screen can run nothing outside its catalogue.

Author: Colile
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from soc.collector.soc_service import SocServiceClient

from console import gateway_proxy, graph_api, settings
from console.actions import ACTIONS
from console.main import create_app
from console.platform_api import CONTROLLABLE

#: A port nothing listens on, so a call to it fails fast.
_CLOSED = "http://127.0.0.1:9"


@pytest.fixture()
def client() -> TestClient:
    """Purpose: a client over the real ASGI app. Output: a `TestClient`."""
    return TestClient(create_app(public_mode=False))


def test_ui_is_served(client: TestClient) -> None:
    """The single-page shell and its assets are served from /."""
    page = client.get("/")
    assert page.status_code == 200
    assert "Sentinel-IR" in page.text
    assert client.get("/app.js").status_code == 200
    assert client.get("/app.css").status_code == 200


def test_rule_catalogue_lists_every_rule(client: TestClient) -> None:
    """The catalogue carries each rule's documented properties."""
    rules = client.get("/console/api/soc/rules").json()
    assert {rule["name"] for rule in rules} >= {"Multiple Failed Logins", "Service Failure"}
    assert all(rule["inputEvents"] and rule["recommendedAction"] for rule in rules)


def test_events_from_capture_with_filter(client: TestClient) -> None:
    """The capture loads, facets count it, and a type filter narrows it."""
    everything = client.get("/console/api/soc/events").json()
    assert everything["total"] == sum(everything["facets"]["eventType"].values())
    failed = client.get("/console/api/soc/events", params={"eventType": "AUTH_FAILED"}).json()
    assert failed["shown"] == everything["facets"]["eventType"]["AUTH_FAILED"]
    assert {event["eventType"] for event in failed["events"]} == {"AUTH_FAILED"}


def test_detection_round_trips_through_the_alert_api(client: TestClient) -> None:
    """A detection run stores alerts the alert service's own routes serve and
    update, and a re-run replaces rather than duplicates them."""
    first = client.post("/console/api/soc/detect", json={"source": "capture"}).json()
    assert first["alertsRaised"] > 0
    listed = client.get("/api/v1/alerts").json()
    assert len(listed) == first["alertsRaised"]

    alert_id = listed[0]["alertId"]
    changed = client.patch(f"/api/v1/alerts/{alert_id}/status", json={"status": "ACKNOWLEDGED"})
    assert changed.json()["status"] == "ACKNOWLEDGED"
    cited = client.get(f"/console/api/soc/alerts/{alert_id}/events").json()
    assert {event["eventId"] for event in cited} == set(listed[0]["relatedEvents"])

    client.post("/console/api/soc/detect", json={"source": "capture"})
    assert len(client.get("/api/v1/alerts").json()) == first["alertsRaised"]


def test_rules_stay_quiet_on_the_normal_workflow(client: TestClient) -> None:
    """Phase 2 demo section 2: the ordinary-workflow capture raises nothing."""
    result = client.post("/console/api/soc/detect", json={"source": "normal"}).json()
    assert result["eventsEvaluated"] > 0
    assert result["alertsRaised"] == 0
    assert client.get("/api/v1/alerts").json() == []


def test_gateway_down_is_a_502(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """An unreachable gateway answers in the services' error shape."""
    monkeypatch.setattr(gateway_proxy, "GATEWAY_URL", _CLOSED)
    response = client.get("/gateway/api/v1/incidents")
    assert response.status_code == 502
    assert response.json()["error"] == "GATEWAY_UNREACHABLE"


def test_graph_down_is_a_503(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """With no Neo4j, every graph call is an immediate 503, not a hang."""
    monkeypatch.setattr(graph_api, "bolt_reachable", lambda: False)
    for response in (
        client.get("/console/api/graph/summary"),
        client.get("/console/api/graph/queries/users_high_severity"),
        client.get("/console/api/graph/neighbourhood", params={"alertId": "alt-000000000001"}),
        client.post("/console/api/graph/rag/ask", json={"question": "Which users?"}),
    ):
        assert response.status_code == 503
        assert response.json()["error"] == "NEO4J_UNREACHABLE"


def test_query_parameters_are_validated(client: TestClient) -> None:
    """A query or neighbourhood missing its parameter is a 422 before Neo4j
    is touched."""
    assert client.get("/console/api/graph/queries/alerts_for_service").status_code == 422
    assert client.get("/console/api/graph/neighbourhood").status_code == 422


def test_platform_only_controls_the_services_and_their_databases(client: TestClient) -> None:
    """Stop and start are refused for anything outside the services and their
    databases - the gateway, registry and graph stay up - and for any verb
    other than stop and start."""
    assert set(CONTROLLABLE) == {
        "auth-service", "incident-service", "asset-service", "soc-service",
        "auth-db", "incident-db", "asset-db", "soc-db",
    }
    for service, verb in (("kong", "stop"), ("consul", "stop"), ("neo4j", "start"),
                          ("asset-service", "restart"), ("asset-service", "rm")):
        assert client.post(f"/console/api/platform/containers/{service}/{verb}").status_code == 404


def test_platform_dependencies_down_are_503s(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unreachable Consul or gateway is a plain 503, and an unknown probe
    is a 404 before anything is sent."""
    monkeypatch.setattr(settings, "CONSUL_URL", _CLOSED)
    monkeypatch.setattr(settings, "GATEWAY_URL", _CLOSED)
    registry = client.get("/console/api/platform/registry")
    assert registry.status_code == 503
    assert registry.json()["error"] == "DEPENDENCY_UNAVAILABLE"
    assert client.post("/console/api/platform/gateway-probe/no-token").status_code == 503
    assert client.post("/console/api/platform/gateway-probe/flood").status_code == 404


def test_dry_run_load_needs_no_graph(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """A dry-run load counts writes from the capture without Neo4j."""
    monkeypatch.setattr(graph_api, "bolt_reachable", lambda: False)
    result = client.post("/console/api/graph/load", json={"dry_run": True}).json()
    assert result["exitCode"] == 0
    assert "Dry run: Neo4j not contacted." in result["output"]


def test_only_catalogued_actions_run(client: TestClient) -> None:
    """The Operations screen lists the catalogue and refuses anything else."""
    listed = client.get("/console/api/actions").json()
    assert [item["id"] for item in listed] == [action.id for action in ACTIONS]
    assert client.post("/console/api/actions/rm-rf").status_code == 404


def test_every_action_runs_a_script_that_exists() -> None:
    """A renamed script must not leave a dead button on the Operations screen."""
    for action in ACTIONS:
        assert (settings.PROJECT_ROOT / action.command()[1]).is_file(), action.id


def test_captured_alerts_have_the_ids_the_graph_gives_them(client: TestClient) -> None:
    """One alert must have one name on every screen, run after run."""
    runs = [client.post("/console/api/soc/detect", json={"source": "capture"}).json() for _ in range(2)]
    first, second = ([alert["alertId"] for alert in run["alerts"]] for run in runs)
    assert first == second
    assert len(set(first)) == 5


def test_live_alerts_are_soc_services_own(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """The same routes, and only when asked for."""
    monkeypatch.setattr(SocServiceClient, "list", lambda self, **_: [])
    client.post("/console/api/soc/detect", json={"source": "capture"})
    assert client.get("/api/v1/alerts?source=live").json() == []
    assert len(client.get("/api/v1/alerts").json()) == 5


def test_a_stopped_stack_is_a_plain_error(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Not an empty table, which would read as "no attacks"."""
    monkeypatch.setenv("SOC_SERVICE_URL", _CLOSED)
    monkeypatch.setenv("JWT_SECRET", "test-secret-that-is-at-least-32-bytes")
    assert client.get("/api/v1/alerts?source=live").status_code == 503
    assert client.get("/console/api/soc/events?source=live").status_code == 422
    assert client.post("/console/api/soc/detect", json={"source": "live"}).status_code == 422
