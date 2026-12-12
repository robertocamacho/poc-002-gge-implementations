"""Regression: creation and rescheduling use half-open reservation intervals."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import create_app


def test_reported_client_call_fills_seed_gap_and_survives_restart(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path)) as client:
        availability = client.get(
            "/api/availability?date=2027-03-15&start=10:00&end=10:30&attendees=4"
        )
        assert {"id": "andes", "name": "Andes", "capacity": 8} in availability.json()["rooms"]
        response = client.post(
            "/api/reservations",
            json={
                "room_id": "andes",
                "date": "2027-03-15",
                "start": "10:00",
                "end": "10:30",
                "title": "Client call",
                "attendees": 4,
            },
        )
        assert response.status_code == 201, response.json()
        created = response.json()
        assert created == {
            "id": created["id"],
            "room_id": "andes",
            "date": "2027-03-15",
            "start": "10:00",
            "end": "10:30",
            "title": "Client call",
            "attendees": 4,
            "status": "active",
        }
        assert client.get("/api/rooms/andes/free-intervals?date=2027-03-15").json() == {
            "room_id": "andes",
            "date": "2027-03-15",
            "intervals": [
                {"start": "08:00", "end": "09:00"},
                {"start": "11:30", "end": "20:00"},
            ],
        }
    with TestClient(create_app(tmp_path)) as restarted:
        assert restarted.get(f"/api/reservations/{created['id']}").json() == created


@pytest.mark.parametrize(
    ("start", "end"),
    [("08:45", "09:00"), ("10:00", "10:15"), ("10:15", "10:30"), ("11:30", "11:45")],
)
def test_touching_either_endpoint_is_bookable(client: TestClient, start: str, end: str) -> None:
    response = client.post(
        "/api/reservations",
        json={
            "room_id": "andes",
            "date": "2027-03-15",
            "start": start,
            "end": end,
            "title": "Adjacent",
            "attendees": 4,
        },
    )
    assert response.status_code == 201
    assert client.get(f"/api/reservations/{response.json()['id']}").json() == response.json()


@pytest.mark.parametrize(
    ("start", "end"),
    [
        ("09:45", "10:15"),
        ("10:15", "10:45"),
        ("09:00", "10:00"),
        ("08:45", "11:45"),
        ("09:15", "09:30"),
    ],
)
def test_true_overlap_remains_rejected_without_writes(
    client: TestClient, tmp_path: Path, start: str, end: str
) -> None:
    database = tmp_path / "reservations.sqlite3"
    before = database.read_bytes()
    response = client.post(
        "/api/reservations",
        json={
            "room_id": "andes",
            "date": "2027-03-15",
            "start": start,
            "end": end,
            "title": "Overlapping",
            "attendees": 4,
        },
    )
    assert response.status_code == 409
    assert response.json() == {
        "error": {
            "code": "reservation_conflict",
            "message": "This room is already booked for that time.",
            "field": None,
        }
    }
    assert database.read_bytes() == before


def test_reschedule_into_seed_gap_preserves_identity_and_rejects_overlap(
    client: TestClient, tmp_path: Path
) -> None:
    previous = client.get("/api/reservations/r-009").json()
    changes = {"room_id": "andes", "date": "2027-03-15", "start": "10:00", "end": "10:30"}
    moved = client.patch("/api/reservations/r-009", json=changes)
    assert moved.status_code == 200
    assert moved.json() == {**previous, **changes}
    assert client.patch("/api/reservations/r-009", json=changes).json() == moved.json()
    assert client.get("/api/reservations?date=2027-03-16&room_id=atacama").json() == {
        "reservations": []
    }
    database = tmp_path / "reservations.sqlite3"
    before = database.read_bytes()
    rejected = client.patch("/api/reservations/r-009", json={"start": "09:45"})
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "reservation_conflict"
    assert database.read_bytes() == before
    assert client.get("/api/reservations/r-009").json() == moved.json()
