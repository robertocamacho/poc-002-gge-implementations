"""T2: strict boundary validation, exact errors and rejection side effects."""

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize(
    ("query", "field"),
    [
        ("", "start"),
        ("date=2027-02-29&start=09:00&end=10:00&attendees=1", "date"),
        ("date=2027-03-15&start=9:00&end=10:00&attendees=1", "start"),
        ("date=2027-03-15&start=09:01&end=10:00&attendees=1", "start"),
        ("date=2027-03-15&start=09:00&end=24:00&attendees=1", "end"),
        ("date=2027-03-15&start=09:00&end=09:00&attendees=1", "end"),
        ("date=2027-03-15&start=10:00&end=09:00&attendees=1", "end"),
        ("date=2027-03-15&start=09:00&end=10:00&attendees=0", "attendees"),
        ("date=2027-03-15&start=09:00&end=10:00&attendees=1.0", "attendees"),
        ("date=2027-03-15&start=09:00&end=10:00&attendees=true", "attendees"),
        ("date=2027-03-15&start=09:00&end=10:00&attendees=", "attendees"),
        ("date=2027-03-15&start=09:00&end=10:00&attendees=1&attendees=2", "attendees"),
        ("date=2027-03-15&start=09:00&end=10:00&attendees=1&extra=x", "extra"),
    ],
)
def test_availability_invalid_request(client: TestClient, query: str, field: str) -> None:
    response = client.get(f"/api/availability?{query}")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert response.json()["error"]["field"] == field
    assert set(response.json()) == {"error"}
    assert set(response.json()["error"]) == {"code", "message", "field"}
    assert response.json()["error"]["message"]


@pytest.mark.parametrize(
    "changes",
    [
        {"id": "x"},
        {"id": "a--b"},
        {"id": "UPPER"},
        {"id": "a" * 33},
        {"name": " "},
        {"name": "n" * 81},
        {"name": None},
        {"capacity": 0},
        {"capacity": 201},
        {"capacity": True},
        {"capacity": 2.0},
        {"capacity": "2"},
        {"unexpected": 1},
    ],
)
def test_invalid_room_bodies_change_nothing(client: TestClient, changes: dict[str, object]) -> None:
    before = client.get("/api/rooms").json()
    response = client.post(
        "/api/rooms", json={"id": "new-room", "name": "New", "capacity": 2, **changes}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert client.get("/api/rooms").json() == before


@pytest.mark.parametrize(
    "changes",
    [
        {"date": "1999-12-31"},
        {"date": "2100-01-01"},
        {"date": "2027-02-29"},
        {"start": "08:01"},
        {"start": "8:00"},
        {"end": "24:00"},
        {"end": "08:00"},
        {"title": " "},
        {"title": "t" * 121},
        {"title": 2},
        {"attendees": 0},
        {"attendees": -1},
        {"attendees": True},
        {"attendees": "1"},
        {"room_id": ""},
        {"room_id": None},
        {"status": "cancelled"},
        {"id": "custom"},
    ],
)
def test_invalid_booking_precedes_domain_errors(
    client: TestClient, changes: dict[str, object]
) -> None:
    response = client.post(
        "/api/reservations",
        json={
            "room_id": "missing",
            "date": "2027-03-15",
            "start": "08:00",
            "end": "08:15",
            "title": "Valid",
            "attendees": 1,
            **changes,
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert len(client.get("/api/reservations?date=2027-03-15").json()["reservations"]) == 8


@pytest.mark.parametrize(
    "body",
    [
        "{",
        "null",
        "[]",
        "true",
        "{}",
        '{"id":"ab","id":"cd","name":"X","capacity":1}',
        '{"id":"ab","name":"X","capacity":NaN}',
    ],
)
def test_malformed_or_incomplete_json(client: TestClient, body: str) -> None:
    response = client.post("/api/rooms", content=body, headers={"content-type": "application/json"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"


def test_non_json_content_type_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/rooms",
        content='{"id":"ab","name":"X","capacity":1}',
        headers={"content-type": "text/plain"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["field"] is None


@pytest.mark.parametrize(
    ("start", "end"), [("05:45", "06:00"), ("22:00", "22:15"), ("08:00", "12:15")]
)
def test_opening_hours_errors(client: TestClient, start: str, end: str) -> None:
    response = client.get(
        "/api/availability",
        params={"date": "2027-03-15", "start": start, "end": end, "attendees": 1},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "outside_opening_hours"
    assert response.json()["error"]["field"] in {"start", "end"}


@pytest.mark.parametrize(
    ("path", "code", "field"),
    [
        ("/api/rooms/missing", "room_not_found", None),
        ("/api/rooms/missing/free-intervals?date=2027-03-15", "room_not_found", None),
        ("/api/reservations?date=2027-03-15&room_id=missing", "room_not_found", "room_id"),
        ("/api/reservations/missing", "reservation_not_found", None),
    ],
)
def test_unknown_records(client: TestClient, path: str, code: str, field: str | None) -> None:
    response = client.get(path)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == code
    assert response.json()["error"]["field"] == field


def test_unknown_room_booking_and_reservation_cancel(client: TestClient) -> None:
    response = client.post(
        "/api/reservations",
        json={
            "room_id": "missing",
            "date": "2027-03-15",
            "start": "08:00",
            "end": "08:15",
            "title": "Valid",
            "attendees": 1,
        },
    )
    assert response.status_code == 404
    assert response.json()["error"]["field"] == "room_id"
    assert client.post("/api/reservations/missing/cancel").status_code == 404


@pytest.mark.parametrize("body", [{"status": "cancelled"}, None, [], {"unknown": 1}])
def test_invalid_cancel_does_not_cancel(client: TestClient, body: object) -> None:
    import json

    response = client.post(
        "/api/reservations/r-001/cancel",
        content=json.dumps(body),
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert client.get("/api/reservations/r-001").json()["status"] == "active"


@pytest.mark.parametrize(
    "path",
    [
        "/api/rooms?x=1",
        "/api/rooms/andes?x=1",
        "/api/reservations/r-001?x=1",
        "/api/reservations?date=2027-03-15&date=2027-03-16",
        "/api/reservations?date=2027-03-15&room_id=",
        "/api/rooms/andes/free-intervals?date=",
        "/api/rooms/andes/free-intervals",
    ],
)
def test_all_get_routes_enforce_query_contracts(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 422


@pytest.mark.parametrize("attendees", ["99999999999999999999", "9" * 101])
def test_large_attendees_is_valid_and_returns_no_rooms(client: TestClient, attendees: str) -> None:
    response = client.get(
        f"/api/availability?date=2027-03-15&start=08:00&end=09:00&attendees={attendees}"
    )
    assert response.status_code == 200
    assert response.json() == {
        "date": "2027-03-15",
        "start": "08:00",
        "end": "09:00",
        "attendees": int(attendees),
        "rooms": [],
    }


def test_unrepresentable_query_integer_is_a_controlled_error(client: TestClient) -> None:
    response = client.get(
        "/api/availability",
        params={"date": "2027-03-15", "start": "08:00", "end": "09:00", "attendees": "9" * 4301},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert response.json()["error"]["field"] == "attendees"
