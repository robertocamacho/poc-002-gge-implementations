"""Booking and rescheduling must agree with half-open availability boundaries."""

import pytest
from starlette.testclient import TestClient

from tests.test_api import DATE, error


@pytest.mark.parametrize("operation", ["book", "reschedule"])
@pytest.mark.parametrize("start,end", [("08:30", "09:00"), ("10:00", "10:30"), ("11:30", "12:00")])
def test_adjacent_reservations_succeed(
    client: TestClient, operation: str, start: str, end: str
) -> None:
    interval: dict[str, str | int] = {"date": DATE, "start": start, "end": end, "attendees": 4}
    available = client.get("/api/availability", params=interval)
    assert available.status_code == 200
    assert "andes" in [room["id"] for room in available.json()["rooms"]]
    free = client.get("/api/rooms/andes/free-intervals", params={"date": DATE})
    assert free.status_code == 200
    assert any(
        opening["start"] <= start and end <= opening["end"] for opening in free.json()["intervals"]
    )

    changes = {**interval, "room_id": "andes"}
    if operation == "book":
        expected = {**changes, "title": "Client call", "status": "active"}
        response = client.post("/api/reservations", json={**changes, "title": "Client call"})
        assert response.status_code == 201, response.text
        expected["id"] = response.json()["id"]
    else:
        original = client.get("/api/reservations/r-004").json()
        expected = {**original, **changes}
        response = client.patch("/api/reservations/r-004", json=changes)
        assert response.status_code == 200, response.text

    assert response.json() == expected
    assert client.get(f"/api/reservations/{expected['id']}").json() == expected
    assert "andes" not in [
        room["id"] for room in client.get("/api/availability", params=interval).json()["rooms"]
    ]


@pytest.mark.parametrize("operation", ["book", "reschedule"])
@pytest.mark.parametrize("start,end", [("09:45", "10:30"), ("10:00", "10:45")])
def test_crossing_adjacent_boundaries_still_conflicts(
    client: TestClient, operation: str, start: str, end: str
) -> None:
    before = client.get("/api/reservations", params={"date": DATE}).json()
    changes = {"room_id": "andes", "date": DATE, "start": start, "end": end, "attendees": 4}
    if operation == "book":
        response = client.post("/api/reservations", json={**changes, "title": "Client call"})
    else:
        response = client.patch("/api/reservations/r-004", json=changes)
    error(response, 409, "reservation_conflict", None)
    assert client.get("/api/reservations", params={"date": DATE}).json() == before
