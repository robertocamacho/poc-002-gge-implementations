from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from .test_rooms import error


def patch(client: TestClient, rid: str, **body: Any):
    return client.patch(f"/api/reservations/{rid}", json=body)


def test_reschedule_all_fields(client: TestClient) -> None:
    response = patch(
        client,
        "r-001",
        room_id="huascaran",
        date="2027-03-16",
        start="10:00",
        end="11:00",
        attendees=9,
    )
    assert response.status_code == 200
    assert response.json() == {
        "id": "r-001",
        "room_id": "huascaran",
        "date": "2027-03-16",
        "start": "10:00",
        "end": "11:00",
        "title": "Weekly sync",
        "attendees": 9,
        "status": "active",
    }
    assert client.get("/api/reservations/r-001").json() == response.json()


def test_reschedule_partial_and_own_time(client: TestClient) -> None:
    assert patch(client, "r-001", start="09:30").json()["start"] == "09:30"
    # overlaps only its own previous time
    assert patch(client, "r-001", start="09:15", end="10:15").status_code == 200
    assert patch(client, "r-001", attendees=6).status_code == 200


def test_reschedule_conflicts_and_rules(client: TestClient) -> None:
    error(patch(client, "r-001", start="10:00", end="11:00"), 409, "reservation_conflict", None)
    error(
        patch(client, "r-001", room_id="atacama", attendees=6),
        422,
        "capacity_exceeded",
        "attendees",
    )
    error(patch(client, "r-001", room_id="nope"), 404, "room_not_found", "room_id")
    error(
        patch(client, "r-001", date="2027-03-16", start="17:00", end="20:30"),
        422,
        "outside_opening_hours",
        "end",
    )
    error(patch(client, "r-001", start="07:00"), 422, "outside_opening_hours", "start")
    error(patch(client, "r-004", date="2027-03-20"), 422, "outside_opening_hours", "start")
    error(patch(client, "r-001", date="2027-03-17"), 422, "outside_opening_hours", "start")
    error(
        patch(client, "r-003", room_id="titicaca", start="12:00", end="12:30"),
        422,
        "outside_opening_hours",
        "start",
    )
    unchanged = client.get("/api/reservations/r-001").json()
    assert unchanged["start"] == "09:00" and unchanged["room_id"] == "andes"
    assert unchanged["date"] == "2027-03-15"


def test_reschedule_to_other_room_conflict(client: TestClient) -> None:
    error(patch(client, "r-003", room_id="andes"), 409, "reservation_conflict", None)
    assert patch(client, "r-003", room_id="andes", start="12:00", end="12:30").status_code == 200


def test_reschedule_cancelled(client: TestClient) -> None:
    error(patch(client, "r-005", start="14:00", end="15:00"), 409, "reservation_cancelled", None)
    assert client.get("/api/reservations/r-005").json()["status"] == "cancelled"
    error(patch(client, "nope", start="14:00"), 404, "reservation_not_found", None)


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({}, None),
        ({"title": "x"}, "title"),
        ({"status": "cancelled"}, "status"),
        ({"id": "r-009"}, "id"),
        ({"date": "2027-02-30"}, "date"),
        ({"start": "9:00"}, "start"),
        ({"end": "10:07"}, "end"),
        ({"start": "10:00", "end": "09:00"}, "end"),
        ({"start": "11:00"}, "end"),  # not before the existing end 10:00
        ({"attendees": 0}, "attendees"),
        ({"attendees": "3"}, "attendees"),
        ({"room_id": 3}, "room_id"),
    ],
)
def test_reschedule_invalid(client: TestClient, body: dict[str, Any], field: str | None) -> None:
    error(client.patch("/api/reservations/r-001", json=body), 422, "invalid_request", field)
    assert client.get("/api/reservations/r-001").json()["start"] == "09:00"


def test_reschedule_malformed_body(client: TestClient) -> None:
    error(client.patch("/api/reservations/r-001", content=b"["), 422, "invalid_request", None)
    error(client.patch("/api/reservations/r-001", json=[1]), 422, "invalid_request", None)
