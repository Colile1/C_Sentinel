"""
test_incident_permissions.py - who may do what to an incident.

One case per role and action, over the real ASGI stack, plus the two holes this
closed: a call straight to the service port with no token, and an incident
filed under somebody else's name.

Author: Colile
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

URL = "/api/v1/incidents"
BODY = {"title": "Suspicious login", "description": "Many failures.", "asset_id": 1}

#: (role, view, create, change own, change another's, delete)
TABLE = [
    ("guest", 200, 201, 200, 403, 403),
    ("analyst", 200, 201, 200, 200, 403),
    ("admin", 200, 201, 200, 200, 204),
    ("service", 200, 403, 403, 403, 403),
    ("made-up", 403, 403, 403, 403, 403),
]


def _reported_by(client: TestClient, token_for, username: str) -> str:
    """Purpose: file one incident as an analyst called `username`.
    Inputs: the client, the header builder, the name. Output: its URL."""
    response = client.post(URL, json=BODY, headers=token_for("analyst", username))
    return f"{URL}/{response.json()['id']}"


@pytest.mark.parametrize("role,view,create,own,other,delete", TABLE)
def test_every_cell_of_the_permission_table(
    anon_client: TestClient, token_for, role, view, create, own, other, delete
) -> None:
    """Each role gets exactly the actions the table grants it."""
    me = token_for(role, "me")
    mine = _reported_by(anon_client, token_for, "me")
    theirs = _reported_by(anon_client, token_for, "someone-else")

    assert anon_client.get(URL, headers=me).status_code == view
    assert anon_client.get(mine, headers=me).status_code == view
    assert anon_client.post(URL, json=BODY, headers=me).status_code == create
    for url, expected in ((mine, own), (theirs, other)):
        status = anon_client.put(url, json={"status": "TRIAGED"}, headers=me)
        severity = anon_client.patch(
            f"{url}/severity", json={"severity": "HIGH"}, headers=me
        )
        assert (status.status_code, severity.status_code) == (expected, expected)
    assert anon_client.delete(theirs, headers=me).status_code == delete


@pytest.mark.parametrize(
    "method,path",
    [("GET", ""), ("GET", "/1"), ("POST", ""), ("PUT", "/1"),
     ("PATCH", "/1/severity"), ("DELETE", "/1")],
)
def test_a_direct_call_without_a_token_is_401(
    anon_client: TestClient, method: str, path: str
) -> None:
    """Going around the gateway no longer goes around the token check."""
    response = anon_client.request(method, URL + path, json=BODY)
    assert response.status_code == 401
    assert response.json()["error"] == "AUTHENTICATION_ERROR"


def test_the_reporter_comes_from_the_token(anon_client: TestClient, token_for) -> None:
    """A name in the body is ignored, so nobody can report as someone else."""
    response = anon_client.post(
        URL, json={**BODY, "reported_by": "victim"}, headers=token_for("guest", "me")
    )
    assert response.json()["reported_by"] == "me"
