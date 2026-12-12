"""T1: exact evolution contracts, effective opening rules and atomic rejection."""

from fastapi.testclient import TestClient

from app.opening import default_weekly


def test_defaults_seed_schedules_and_new_room(client: TestClient) -> None:
    assert client.get("/api/rooms/andes/schedule").json() == {
        "room_id": "andes",
        "weekly": default_weekly().model_dump(),
    }
    schedule = client.get("/api/rooms/atacama/schedule").json()
    assert schedule["weekly"]["monday"] == [{"start": "08:00", "end": "18:00"}]
    assert schedule["weekly"]["sunday"] == []
    client.post("/api/rooms", json={"id": "new-room", "name": "New", "capacity": 1})
    assert client.get("/api/rooms/new-room/schedule").json() == {
        "room_id": "new-room",
        "weekly": default_weekly().model_dump(),
    }


def test_weekly_update_roundtrips_and_closed_day_has_no_availability(client: TestClient) -> None:
    weekly = default_weekly().model_dump()
    weekly["sunday"] = []
    response = client.put("/api/rooms/andes/schedule", json={"weekly": weekly})
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {"room_id": "andes", "weekly": weekly}
    assert client.get("/api/rooms/andes/schedule").json() == response.json()
    assert client.get("/api/rooms/andes/free-intervals?date=2027-03-21").json() == {
        "room_id": "andes",
        "date": "2027-03-21",
        "intervals": [],
    }
    assert client.get("/api/availability?date=2027-03-21&start=09:00&end=10:00&attendees=8").json()[
        "rooms"
    ] == [{"id": "huascaran", "name": "Huascarán", "capacity": 20}]


def test_exceptions_create_replace_sort_delete_and_restore_weekly(client: TestClient) -> None:
    assert client.get("/api/rooms/andes/exceptions").json() == {
        "room_id": "andes",
        "exceptions": [{"date": "2027-03-17", "intervals": []}],
    }
    intervals = [{"start": "06:00", "end": "22:00"}]
    response = client.put("/api/rooms/andes/exceptions/2027-03-16", json={"intervals": intervals})
    assert response.status_code == 200
    assert response.json() == {"date": "2027-03-16", "intervals": intervals}
    assert client.get("/api/rooms/andes/exceptions").json() == {
        "room_id": "andes",
        "exceptions": [
            {"date": "2027-03-16", "intervals": intervals},
            {"date": "2027-03-17", "intervals": []},
        ],
    }
    assert client.put("/api/rooms/andes/exceptions/2027-03-16", json={"intervals": []}).json() == {
        "date": "2027-03-16",
        "intervals": [],
    }
    assert client.get("/api/rooms/andes/free-intervals?date=2027-03-16").json()["intervals"] == []
    deletion = client.delete("/api/rooms/andes/exceptions/2027-03-16")
    assert deletion.status_code == 204
    assert deletion.content == b""
    assert client.get("/api/rooms/andes/free-intervals?date=2027-03-16").json()["intervals"] == [
        {"start": "08:00", "end": "20:00"}
    ]
    missing = client.delete("/api/rooms/andes/exceptions/2027-03-16")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "exception_not_found"
    assert missing.json()["error"]["field"] is None


def test_split_opening_gap_blocks_booking_and_availability(client: TestClient) -> None:
    response = client.post(
        "/api/reservations",
        json={
            "room_id": "titicaca",
            "date": "2027-03-16",
            "start": "11:00",
            "end": "14:00",
            "title": "Spans lunch",
            "attendees": 1,
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "outside_opening_hours"
    assert client.get("/api/rooms/titicaca/free-intervals?date=2027-03-16").json()["intervals"] == [
        {"start": "07:00", "end": "12:00"},
        {"start": "13:00", "end": "19:00"},
    ]
    assert client.get("/api/availability?date=2027-03-16&start=11:00&end=14:00&attendees=8").json()[
        "rooms"
    ] == [
        {"id": "andes", "name": "Andes", "capacity": 8},
        {"id": "huascaran", "name": "Huascarán", "capacity": 20},
    ]


def test_touching_exception_openings_merge_for_booking_and_free_time(client: TestClient) -> None:
    assert client.get("/api/rooms/titicaca/free-intervals?date=2027-03-19").json()["intervals"] == [
        {"start": "10:00", "end": "15:00"}
    ]
    response = client.post(
        "/api/reservations",
        json={
            "room_id": "titicaca",
            "date": "2027-03-19",
            "start": "11:00",
            "end": "13:00",
            "title": "Across noon",
            "attendees": 12,
        },
    )
    assert response.status_code == 201
    assert client.get("/api/rooms/titicaca/free-intervals?date=2027-03-19").json()["intervals"] == [
        {"start": "10:00", "end": "11:00"},
        {"start": "13:00", "end": "15:00"},
    ]


def test_weekly_change_cannot_strand_active_reservations(client: TestClient) -> None:
    before = client.get("/api/rooms/andes/schedule").json()
    weekly = default_weekly().model_dump()
    weekly["monday"] = [{"start": "10:00", "end": "20:00"}]
    response = client.put("/api/rooms/andes/schedule", json={"weekly": weekly})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "opening_conflict"
    assert response.json()["error"]["field"] is None
    assert client.get("/api/rooms/andes/schedule").json() == before


def test_exception_replace_and_delete_are_atomic_on_opening_conflict(client: TestClient) -> None:
    client.put(
        "/api/rooms/andes/exceptions/2027-03-16",
        json={"intervals": [{"start": "06:00", "end": "08:00"}]},
    )
    booking = client.post(
        "/api/reservations",
        json={
            "room_id": "andes",
            "date": "2027-03-16",
            "start": "06:00",
            "end": "08:00",
            "title": "Early meeting",
            "attendees": 1,
        },
    )
    assert booking.status_code == 201
    before = client.get("/api/rooms/andes/exceptions").json()
    replacement = client.put("/api/rooms/andes/exceptions/2027-03-16", json={"intervals": []})
    assert replacement.status_code == 409
    assert replacement.json()["error"]["code"] == "opening_conflict"
    deletion = client.delete("/api/rooms/andes/exceptions/2027-03-16")
    assert deletion.status_code == 409
    assert deletion.json()["error"]["code"] == "opening_conflict"
    assert client.get("/api/rooms/andes/exceptions").json() == before
    client.post(f"/api/reservations/{booking.json()['id']}/cancel")
    assert client.delete("/api/rooms/andes/exceptions/2027-03-16").status_code == 204


def test_reschedule_partial_self_overlap_and_identity_are_preserved(client: TestClient) -> None:
    before = client.get("/api/reservations/r-001").json()
    response = client.patch("/api/reservations/r-001", json={"start": "09:15"})
    assert response.status_code == 200
    assert response.json() == {**before, "start": "09:15"}
    assert (
        client.patch("/api/reservations/r-001", json={"start": "09:15"}).json() == response.json()
    )
    moved = client.patch(
        "/api/reservations/r-001",
        json={
            "room_id": "titicaca",
            "date": "2027-03-16",
            "start": "07:00",
            "end": "08:00",
            "attendees": 12,
        },
    )
    assert moved.status_code == 200
    assert moved.json() == {
        **before,
        "room_id": "titicaca",
        "date": "2027-03-16",
        "start": "07:00",
        "end": "08:00",
        "attendees": 12,
    }


def test_cancelled_reservation_cannot_be_rescheduled(client: TestClient) -> None:
    before = client.get("/api/reservations/r-005").json()
    response = client.patch("/api/reservations/r-005", json={"date": "2027-03-16"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "reservation_cancelled"
    assert response.json()["error"]["field"] is None
    assert client.get("/api/reservations/r-005").json() == before
