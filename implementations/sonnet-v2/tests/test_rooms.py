from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


def error(response, status, code, field):
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "field"}
    assert body["error"]["code"] == code
    assert body["error"]["field"] == field
    assert body["error"]["message"]


def test_list_rooms_sorted(client: TestClient) -> None:
    response = client.get("/api/rooms")
    assert response.status_code == 200
    ids = [r["id"] for r in response.json()["rooms"]]
    assert ids == ["andes", "atacama", "huascaran", "titicaca"]
    assert response.json()["rooms"][2] == {"id": "huascaran", "name": "Huascarán", "capacity": 20}


def test_get_room(client: TestClient) -> None:
    assert client.get("/api/rooms/andes").json() == {"id": "andes", "name": "Andes", "capacity": 8}
    error(client.get("/api/rooms/nope"), 404, "room_not_found", None)


def test_create_room_trims_name(client: TestClient) -> None:
    response = client.post(
        "/api/rooms", json={"id": "andes-2", "name": "  Andes 2 ", "capacity": 6}
    )
    assert response.status_code == 201
    assert response.json() == {"id": "andes-2", "name": "Andes 2", "capacity": 6}
    assert client.get("/api/rooms/andes-2").json()["name"] == "Andes 2"


def test_duplicate_room(client: TestClient) -> None:
    error(
        client.post("/api/rooms", json={"id": "andes", "name": "X", "capacity": 1}),
        409,
        "room_exists",
        "id",
    )


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"id": "a", "name": "X", "capacity": 4}, "id"),
        ({"id": "A1", "name": "X", "capacity": 4}, "id"),
        ({"id": "-ab", "name": "X", "capacity": 4}, "id"),
        ({"id": "ab-", "name": "X", "capacity": 4}, "id"),
        ({"id": "a--b", "name": "X", "capacity": 4}, "id"),
        ({"id": "a" * 33, "name": "X", "capacity": 4}, "id"),
        ({"id": "a_b", "name": "X", "capacity": 4}, "id"),
        ({"id": 5, "name": "X", "capacity": 4}, "id"),
        ({"id": "ok", "name": "   ", "capacity": 4}, "name"),
        ({"id": "ok", "name": "x" * 81, "capacity": 4}, "name"),
        ({"id": "ok", "name": 3, "capacity": 4}, "name"),
        ({"id": "ok", "name": "X", "capacity": 0}, "capacity"),
        ({"id": "ok", "name": "X", "capacity": 201}, "capacity"),
        ({"id": "ok", "name": "X", "capacity": 4.5}, "capacity"),
        ({"id": "ok", "name": "X", "capacity": "4"}, "capacity"),
        ({"id": "ok", "name": "X", "capacity": True}, "capacity"),
        ({"id": "ok", "name": "X"}, "capacity"),
        ({"id": "ok", "name": "X", "capacity": 4, "extra": 1}, "extra"),
    ],
)
def test_create_room_invalid(client: TestClient, body: dict, field: str) -> None:
    error(client.post("/api/rooms", json=body), 422, "invalid_request", field)
    assert len(client.get("/api/rooms").json()["rooms"]) == 4


@pytest.mark.parametrize("raw", [b"", b"{", b"[]", b"null", b"NaN", b'"x"', b"\xff"])
def test_create_room_malformed_body(client: TestClient, raw: bytes) -> None:
    error(client.post("/api/rooms", content=raw), 422, "invalid_request", None)


def test_boundary_room_values(client: TestClient) -> None:
    ok = client.post("/api/rooms", json={"id": "a" * 32, "name": "n" * 80, "capacity": 200})
    assert ok.status_code == 201
    assert (
        client.post("/api/rooms", json={"id": "a1", "name": "n", "capacity": 1}).status_code == 201
    )


def test_unknown_query_parameter(client: TestClient) -> None:
    error(client.get("/api/rooms?x=1"), 422, "invalid_request", "x")


def test_unknown_api_path(client: TestClient) -> None:
    assert client.get("/api/nothing").status_code == 404
