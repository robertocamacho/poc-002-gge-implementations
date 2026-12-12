from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from .test_rooms import error

BASE = {
    "room_id": "andes",
    "date": "2027-03-16",
    "start": "09:00",
    "end": "10:00",
    "title": "  Planning ",
    "attendees": 4,
}


def book(client: TestClient, **changes):
    return client.post("/api/reservations", json={**BASE, **changes})


def test_create_and_get(client: TestClient) -> None:
    response = book(client)
    assert response.status_code == 201
    created = response.json()
    assert created["id"] == "r-010"
    assert created["title"] == "Planning"
    assert created["status"] == "active"
    assert set(created) == {"id", "room_id", "date", "start", "end", "title", "attendees", "status"}
    assert client.get(f"/api/reservations/{created['id']}").json() == created


def test_ids_never_reused(client: TestClient) -> None:
    first = book(client).json()["id"]
    client.post(f"/api/reservations/{first}/cancel")
    second = book(client).json()["id"]
    assert first != second


def test_adjacent_is_not_overlap(client: TestClient) -> None:
    assert book(client, start="08:00", end="09:00").status_code == 201
    assert book(client, start="10:00", end="11:00").status_code == 201
    assert book(client).status_code == 201


@pytest.mark.parametrize(
    ("start", "end"),
    [("09:00", "10:00"), ("08:00", "09:15"), ("09:45", "10:15"), ("08:00", "12:00")],
)
def test_overlap_conflicts(client: TestClient, start: str, end: str) -> None:
    assert book(client).status_code == 201
    error(book(client, start=start, end=end), 409, "reservation_conflict", None)


def test_cancelled_does_not_block(client: TestClient) -> None:
    rid = book(client).json()["id"]
    client.post(f"/api/reservations/{rid}/cancel")
    assert book(client).status_code == 201
    # seeded cancelled reservation r-005 (andes 13:00-14:00) blocks nothing
    assert book(client, date="2027-03-15", start="13:00", end="14:00").status_code == 201


def test_other_room_and_date_do_not_conflict(client: TestClient) -> None:
    assert book(client).status_code == 201
    assert book(client, room_id="titicaca").status_code == 201
    assert book(client, date="2027-03-18").status_code == 201


@pytest.mark.parametrize(
    ("start", "end"),
    [("07:45", "08:30"), ("19:30", "20:15"), ("09:00", "13:15"), ("08:00", "20:00")],
)
def test_outside_opening_hours(client: TestClient, start: str, end: str) -> None:
    response = book(client, start=start, end=end)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "outside_opening_hours"
    assert response.json()["error"]["field"] in {"start", "end"}


def test_duration_limits_ok(client: TestClient) -> None:
    assert book(client, start="08:00", end="08:15", attendees=1).status_code == 201
    assert book(client, start="16:00", end="20:00").status_code == 201


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"start": "10:00", "end": "10:00"}, "end"),
        ({"start": "11:00", "end": "10:00"}, "end"),
        ({"start": "9:00"}, "start"),
        ({"start": "09:10"}, "start"),
        ({"end": "24:00"}, "end"),
        ({"date": "2027-02-29"}, "date"),
        ({"date": "1999-12-31"}, "date"),
        ({"date": "2100-01-01"}, "date"),
        ({"date": "2027-3-1"}, "date"),
        ({"title": " "}, "title"),
        ({"title": "x" * 121}, "title"),
        ({"title": None}, "title"),
        ({"attendees": 0}, "attendees"),
        ({"attendees": "3"}, "attendees"),
        ({"attendees": 2.5}, "attendees"),
        ({"room_id": 4}, "room_id"),
        ({"room_id": ""}, "room_id"),
        ({"bogus": 1}, "bogus"),
    ],
)
def test_invalid_reservation(client: TestClient, overrides: dict, field: str) -> None:
    error(book(client, **overrides), 422, "invalid_request", field)


def test_missing_field(client: TestClient) -> None:
    body = {k: v for k, v in BASE.items() if k != "title"}
    error(client.post("/api/reservations", json=body), 422, "invalid_request", "title")


def test_validation_precedes_other_errors(client: TestClient) -> None:
    error(book(client, room_id="nope", title=""), 422, "invalid_request", "title")


def test_unknown_room(client: TestClient) -> None:
    error(book(client, room_id="nope"), 404, "room_not_found", "room_id")


def test_capacity_exceeded(client: TestClient) -> None:
    error(book(client, room_id="atacama", attendees=5), 422, "capacity_exceeded", "attendees")
    assert book(client, room_id="atacama", attendees=4).status_code == 201


def test_rejected_changes_nothing(client: TestClient) -> None:
    book(client, room_id="atacama", attendees=5)
    assert client.get("/api/reservations?date=2027-03-16&room_id=atacama").json()[
        "reservations"
    ] == [
        {
            "id": "r-009",
            "room_id": "atacama",
            "date": "2027-03-16",
            "start": "16:00",
            "end": "17:00",
            "title": "Interview",
            "attendees": 2,
            "status": "active",
        }
    ]


def test_cancel_idempotent(client: TestClient) -> None:
    first = client.post("/api/reservations/r-001/cancel")
    assert first.status_code == 200
    assert first.json()["status"] == "cancelled"
    again = client.post("/api/reservations/r-001/cancel", json={})
    assert again.status_code == 200
    assert again.json() == first.json()
    assert client.post("/api/reservations/r-005/cancel").json()["status"] == "cancelled"


def test_cancel_errors(client: TestClient) -> None:
    error(client.post("/api/reservations/zzz/cancel"), 404, "reservation_not_found", None)
    error(client.get("/api/reservations/zzz"), 404, "reservation_not_found", None)
    error(client.post("/api/reservations/r-001/cancel", json={"a": 1}), 422, "invalid_request", "a")
    error(client.post("/api/reservations/r-001/cancel", content=b"["), 422, "invalid_request", None)
    assert client.get("/api/reservations/r-001").json()["status"] == "active"


def test_list_reservations_sorted(client: TestClient) -> None:
    items = client.get("/api/reservations?date=2027-03-15").json()["reservations"]
    keys = [(i["room_id"], i["start"], i["id"]) for i in items]
    assert keys == sorted(keys)
    assert len(items) == 8
    assert {i["status"] for i in items} == {"active", "cancelled"}


def test_list_reservations_filter_and_errors(client: TestClient) -> None:
    items = client.get("/api/reservations?date=2027-03-15&room_id=andes").json()["reservations"]
    assert [i["id"] for i in items] == ["r-001", "r-002", "r-005"]
    assert client.get("/api/reservations?date=2030-01-01").json() == {"reservations": []}
    error(
        client.get("/api/reservations?date=2027-03-15&room_id=x"), 404, "room_not_found", "room_id"
    )
    error(client.get("/api/reservations"), 422, "invalid_request", "date")
    error(client.get("/api/reservations?date="), 422, "invalid_request", "date")
    error(
        client.get("/api/reservations?date=2027-03-15&date=2027-03-16"),
        422,
        "invalid_request",
        "date",
    )
    error(
        client.get("/api/reservations?date=2027-03-15&room_id="), 422, "invalid_request", "room_id"
    )
    error(client.get("/api/reservations?date=2027-03-15&foo=1"), 422, "invalid_request", "foo")


def test_seed_adjacent_booking_between_existing_reservations(client: TestClient) -> None:
    """Regression: andes has 09:00-10:00 and 10:30-11:30 on 2027-03-15; 10:00-10:30 fits."""
    response = book(client, date="2027-03-15", start="10:00", end="10:30", title="Client call")
    assert response.status_code == 201
    assert (response.json()["start"], response.json()["end"]) == ("10:00", "10:30")


def test_booking_ending_where_another_starts(client: TestClient) -> None:
    assert book(client, start="10:00", end="11:00").status_code == 201
    assert book(client, start="09:00", end="10:00").status_code == 201
    assert book(client, start="11:00", end="12:00").status_code == 201
    error(book(client, start="09:45", end="10:15"), 409, "reservation_conflict", None)


def test_reschedule_adjacent_is_not_overlap(client: TestClient) -> None:
    first = book(client, start="09:00", end="10:00").json()["id"]
    second = book(client, start="11:00", end="12:00").json()["id"]
    moved = client.patch(f"/api/reservations/{second}", json={"start": "10:00", "end": "11:00"})
    assert moved.status_code == 200
    assert client.get(f"/api/reservations/{first}").json()["end"] == "10:00"
