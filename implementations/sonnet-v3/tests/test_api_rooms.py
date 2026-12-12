from fastapi.testclient import TestClient


def error(response) -> dict:
    return response.json()["error"]


def test_rooms_are_listed_sorted_by_id_with_exact_fields(client: TestClient):
    response = client.get("/api/rooms")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {
        "rooms": [
            {"id": "andes", "name": "Andes", "capacity": 8},
            {"id": "atacama", "name": "Atacama", "capacity": 4},
            {"id": "huascaran", "name": "Huascarán", "capacity": 20},
            {"id": "titicaca", "name": "Titicaca", "capacity": 12},
        ]
    }


def test_single_room_is_returned(client: TestClient):
    assert client.get("/api/rooms/atacama").json() == {
        "id": "atacama",
        "name": "Atacama",
        "capacity": 4,
    }


def test_unknown_room_in_path_is_404_without_field(client: TestClient):
    response = client.get("/api/rooms/nowhere")

    assert response.status_code == 404
    assert error(response)["code"] == "room_not_found"
    assert error(response)["field"] is None
    assert error(response)["message"]


def test_registered_room_is_created_trimmed_and_listed_in_order(client: TestClient):
    response = client.post("/api/rooms", json={"id": "aula-2", "name": "  Aula  ", "capacity": 30})

    assert response.status_code == 201
    assert response.json() == {"id": "aula-2", "name": "Aula", "capacity": 30}
    ids = [room["id"] for room in client.get("/api/rooms").json()["rooms"]]
    assert ids == ["andes", "atacama", "aula-2", "huascaran", "titicaca"]


def test_room_with_capacity_limits_is_accepted(client: TestClient):
    assert (
        client.post("/api/rooms", json={"id": "tiny", "name": "T", "capacity": 1}).status_code
        == 201
    )
    assert (
        client.post("/api/rooms", json={"id": "huge", "name": "H", "capacity": 200}).status_code
        == 201
    )


def test_duplicate_room_id_is_409_and_keeps_original(client: TestClient):
    response = client.post("/api/rooms", json={"id": "andes", "name": "Other", "capacity": 2})

    assert response.status_code == 409
    assert error(response) == {
        "code": "room_exists",
        "message": error(response)["message"],
        "field": "id",
    }
    assert client.get("/api/rooms/andes").json()["name"] == "Andes"


def test_room_with_markup_and_quotes_is_stored_and_returned_as_text(client: TestClient):
    name = "<b>R'\"; DROP TABLE rooms;--</b>"

    client.post("/api/rooms", json={"id": "odd", "name": name, "capacity": 2})

    assert client.get("/api/rooms/odd").json()["name"] == name
    assert len(client.get("/api/rooms").json()["rooms"]) == 5


def test_invalid_room_bodies_are_422_and_create_nothing(client: TestClient):
    bodies = [
        {"id": "Bad Id", "name": "N", "capacity": 3},
        {"id": "ok", "name": "N", "capacity": 0},
        {"id": "ok", "name": " ", "capacity": 3},
        {"id": "ok", "name": "N", "capacity": 3, "extra": 1},
        {"id": "ok", "name": "N"},
    ]
    codes = [client.post("/api/rooms", json=body).json()["error"]["code"] for body in bodies]

    assert codes == ["invalid_request"] * 5
    assert len(client.get("/api/rooms").json()["rooms"]) == 4


def test_malformed_json_body_is_invalid_request_with_null_field(client: TestClient):
    response = client.post(
        "/api/rooms", content=b"{oops", headers={"content-type": "application/json"}
    )

    assert response.status_code == 422
    assert error(response)["code"] == "invalid_request"
    assert error(response)["field"] is None


def test_invalid_input_takes_precedence_over_existing_room_id(client: TestClient):
    response = client.post("/api/rooms", json={"id": "andes", "name": "N", "capacity": 999})

    assert error(response)["code"] == "invalid_request"
    assert error(response)["field"] == "capacity"
