"""
test_asset_permissions.py - who may do what to an asset.

One case per role and action, over the real ASGI stack, plus the hole this
closed: a call straight to the service port, with no token, could create and
delete assets.

Author: Colile
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

URL = "/api/v1/assets"
BODY = {
    "name": "web-01",
    "asset_type": "server",
    "criticality": "LOW",
    "owner": "platform-team",
    "location": "eu-west-1",
}

#: (role, view, create, edit, delete)
TABLE = [
    ("guest", 200, 403, 403, 403),
    ("analyst", 200, 201, 200, 403),
    ("admin", 200, 201, 200, 204),
    ("service", 200, 403, 403, 403),
    ("made-up", 403, 403, 403, 403),
]


@pytest.mark.parametrize("role,view,create,edit,delete", TABLE)
def test_every_cell_of_the_permission_table(
    anon_client: TestClient, token_for, role, view, create, edit, delete
) -> None:
    """Each role gets exactly the actions the table grants it."""
    me = token_for(role)
    existing = anon_client.post(URL, json=BODY, headers=token_for("admin")).json()
    one = f"{URL}/{existing['id']}"

    assert anon_client.get(URL, headers=me).status_code == view
    assert anon_client.get(one, headers=me).status_code == view
    new = {**BODY, "name": "web-02"}
    assert anon_client.post(URL, json=new, headers=me).status_code == create
    assert anon_client.put(one, json={"owner": "sre"}, headers=me).status_code == edit
    assert anon_client.delete(one, headers=me).status_code == delete


@pytest.mark.parametrize(
    "method,path", [("GET", ""), ("GET", "/1"), ("POST", ""), ("PUT", "/1"), ("DELETE", "/1")]
)
def test_a_direct_call_without_a_token_is_401(
    anon_client: TestClient, method: str, path: str
) -> None:
    """Going around the gateway no longer goes around the token check."""
    response = anon_client.request(method, URL + path, json=BODY)
    assert response.status_code == 401
    assert response.json()["error"] == "AUTHENTICATION_ERROR"
