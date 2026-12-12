"""Same-origin enforcement, safe hosting and finite HTTP error envelopes."""

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize(
    "headers",
    [
        {"origin": "https://foreign.example"},
        {"origin": "null"},
        {"sec-fetch-site": "cross-site"},
        {"origin": "http://testserver", "sec-fetch-site": "cross-site"},
    ],
)
def test_foreign_origin_changes_are_rejected_without_side_effects(
    client: TestClient, headers: dict[str, str]
) -> None:
    response = client.post("/api/reservations/r-001/cancel", headers=headers)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "foreign_origin"
    assert client.get("/api/reservations/r-001").json()["status"] == "active"
    assert "access-control-allow-origin" not in response.headers


def test_same_origin_changes_and_originless_clients_are_allowed(client: TestClient) -> None:
    assert (
        client.post(
            "/api/reservations/r-001/cancel", headers={"origin": "http://testserver"}
        ).status_code
        == 200
    )
    assert client.post("/api/reservations/r-002/cancel").status_code == 200


@pytest.mark.parametrize(
    "path", ["/fixtures/seed.json", "/app/api.py", "/.git/config", "/openapi.json", "/api/missing"]
)
def test_hosting_exposes_only_frontend_assets_and_api(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_unsupported_method_uses_common_envelope(client: TestClient) -> None:
    response = client.delete("/api/rooms/andes")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"


def test_built_page_and_security_headers(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert '<html lang="en">' in response.text
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]


def test_evolution_writes_reject_foreign_origin(client: TestClient) -> None:
    headers = {"origin": "https://foreign.example"}
    before = client.get("/api/reservations/r-001").json()
    assert (
        client.patch("/api/reservations/r-001", json={"attendees": 1}, headers=headers).status_code
        == 403
    )
    assert (
        client.put(
            "/api/rooms/andes/exceptions/2027-03-17", json={"intervals": []}, headers=headers
        ).status_code
        == 403
    )
    assert (
        client.delete("/api/rooms/andes/exceptions/2027-03-17", headers=headers).status_code == 403
    )
    assert client.put("/api/rooms/andes/schedule", json={}, headers=headers).status_code == 403
    assert client.get("/api/reservations/r-001").json() == before
    assert client.get("/api/rooms/andes/exceptions").json()["exceptions"] == [
        {"date": "2027-03-17", "intervals": []}
    ]
