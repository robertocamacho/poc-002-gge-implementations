from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from tests.conftest import booking

CANCEL_URL = "/api/reservations/r-001/cancel"


@pytest.mark.parametrize("origin", ["http://evil.example", "null", "http://testserver:9999"])
def test_state_changing_request_with_foreign_origin_is_rejected_and_changes_nothing(
    client: TestClient, origin: str
):
    response = client.post(CANCEL_URL, headers={"Origin": origin})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden_origin"
    assert client.get("/api/reservations/r-001").json()["status"] == "active"


def test_cross_site_fetch_metadata_is_rejected(client: TestClient):
    response = client.post(
        "/api/reservations", json=booking(), headers={"Sec-Fetch-Site": "cross-site"}
    )

    assert response.status_code == 403
    assert client.get("/api/reservations", params={"date": "2027-04-01"}).json() == {
        "reservations": []
    }


def test_same_origin_and_headerless_requests_are_accepted(client: TestClient):
    same_origin = client.post(
        CANCEL_URL, headers={"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"}
    )
    headerless = client.post("/api/reservations", json=booking())

    assert (same_origin.status_code, headerless.status_code) == (200, 201)


def test_reads_with_foreign_origin_are_served_without_cors_headers(client: TestClient):
    response = client.get("/api/rooms", headers={"Origin": "http://evil.example"})

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_preflight_requests_are_not_granted(client: TestClient):
    response = client.options(
        "/api/reservations",
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"},
    )

    assert "access-control-allow-origin" not in response.headers


def test_every_error_has_json_content_type_and_the_common_shape(client: TestClient):
    responses = [
        client.get("/api/rooms/ghost"),
        client.get("/api/unknown"),
        client.delete("/api/rooms"),
        client.post("/api/rooms", content=b"nope"),
        client.get("/api/rooms?x=1"),
    ]

    assert [r.status_code for r in responses] == [404, 404, 405, 422, 422]
    for response in responses:
        assert response.headers["content-type"] == "application/json"
        assert set(response.json()) == {"error"}
        assert set(response.json()["error"]) == {"code", "message", "field"}
        assert response.json()["error"]["message"]


def test_unexpected_failure_is_a_generic_500_without_internal_details(data_dir: Path):
    app = create_app(data_dir, static_dir=data_dir / "no-ui")

    @app.get("/api/boom")
    def boom() -> None:
        raise RuntimeError("secret internals")

    response = TestClient(app, raise_server_exceptions=False).get("/api/boom")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "secret" not in response.text


def test_api_docs_and_project_files_are_not_served(client: TestClient):
    paths = ["/docs", "/openapi.json", "/pyproject.toml", "/backend/app.py", "/../pyproject.toml"]

    assert [client.get(path).status_code for path in paths] == [404] * 5


def test_unicode_titles_round_trip_as_json(client: TestClient):
    response = client.post("/api/reservations", json=booking(title="Reunión ñandú 会議"))

    assert (
        client.get(f"/api/reservations/{response.json()['id']}").json()["title"]
        == "Reunión ñandú 会議"
    )
