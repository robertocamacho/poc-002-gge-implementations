"""T1: observable HTTP contracts against real persistence."""

from fastapi.testclient import TestClient


def test_seed_rooms_are_exact_sorted_contracts(client: TestClient) -> None:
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
    assert client.get("/api/rooms/andes").json() == {"id": "andes", "name": "Andes", "capacity": 8}


def test_register_trimmed_room_and_reject_duplicate(client: TestClient) -> None:
    response = client.post(
        "/api/rooms", json={"id": "new-room", "name": "  Room 'A'  ", "capacity": 200}
    )
    assert response.status_code == 201
    assert response.json() == {"id": "new-room", "name": "Room 'A'", "capacity": 200}
    duplicate = client.post("/api/rooms", json={"id": "new-room", "name": "Changed", "capacity": 1})
    assert duplicate.status_code == 409
    assert duplicate.json()["error"] == {
        "code": "room_exists",
        "message": "Room ID is already registered.",
        "field": "id",
    }
    assert client.get("/api/rooms/new-room").json() == response.json()


def test_availability_capacity_overlap_and_sorting(client: TestClient) -> None:
    response = client.get("/api/availability?date=2027-03-15&start=09:00&end=10:00&attendees=4")
    assert response.json() == {
        "date": "2027-03-15",
        "start": "09:00",
        "end": "10:00",
        "attendees": 4,
        "rooms": [{"id": "titicaca", "name": "Titicaca", "capacity": 12}],
    }
    assert client.get("/api/availability?date=2027-03-15&start=12:00&end=13:00&attendees=8").json()[
        "rooms"
    ] == [
        {"id": "andes", "name": "Andes", "capacity": 8},
    ]


def test_free_intervals_ignore_cancelled_and_merge_adjacent_time(client: TestClient) -> None:
    assert client.get("/api/rooms/andes/free-intervals?date=2027-03-15").json() == {
        "room_id": "andes",
        "date": "2027-03-15",
        "intervals": [
            {"start": "08:00", "end": "09:00"},
            {"start": "10:00", "end": "10:30"},
            {"start": "11:30", "end": "20:00"},
        ],
    }
    assert (
        client.get("/api/rooms/huascaran/free-intervals?date=2027-03-15").json()["intervals"] == []
    )
    assert client.get("/api/rooms/andes/free-intervals?date=2000-01-01").json()["intervals"] == [
        {"start": "08:00", "end": "20:00"}
    ]


def test_booking_exact_response_lookup_and_cancellation(client: TestClient) -> None:
    response = client.post(
        "/api/reservations",
        json={
            "room_id": "andes",
            "date": "2000-02-29",
            "start": "08:00",
            "end": "12:00",
            "title": "  <script>'Planning'</script>  ",
            "attendees": 8,
        },
    )
    assert response.status_code == 201
    booking = response.json()
    assert booking == {
        "id": booking["id"],
        "room_id": "andes",
        "date": "2000-02-29",
        "start": "08:00",
        "end": "12:00",
        "title": "<script>'Planning'</script>",
        "attendees": 8,
        "status": "active",
    }
    assert isinstance(booking["id"], str)
    assert client.get(f"/api/reservations/{booking['id']}").json() == booking
    cancellation = client.post(f"/api/reservations/{booking['id']}/cancel")
    assert cancellation.status_code == 200
    assert cancellation.json() == {**booking, "status": "cancelled"}
    assert (
        client.post(f"/api/reservations/{booking['id']}/cancel", json={}).json()
        == cancellation.json()
    )
    assert client.get("/api/reservations?date=2000-02-29&room_id=andes").json() == {
        "reservations": [cancellation.json()]
    }


def test_half_open_endpoints_and_cancelled_time_can_be_booked(client: TestClient) -> None:
    assert (
        client.post(
            "/api/reservations",
            json={
                "room_id": "andes",
                "date": "2027-03-15",
                "start": "10:00",
                "end": "10:30",
                "title": "Between meetings",
                "attendees": 1,
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/reservations",
            json={
                "room_id": "andes",
                "date": "2027-03-15",
                "start": "13:00",
                "end": "14:00",
                "title": "Cancelled time",
                "attendees": 1,
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/reservations",
            json={
                "room_id": "atacama",
                "date": "2027-03-15",
                "start": "10:00",
                "end": "10:30",
                "title": "Other room",
                "attendees": 1,
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/reservations",
            json={
                "room_id": "andes",
                "date": "2027-03-16",
                "start": "10:00",
                "end": "10:30",
                "title": "Other date",
                "attendees": 1,
            },
        ).status_code
        == 201
    )


def test_lists_both_statuses_in_room_time_id_order(client: TestClient) -> None:
    response = client.get("/api/reservations?date=2027-03-15")
    assert [item["id"] for item in response.json()["reservations"]] == [
        "r-001",
        "r-002",
        "r-005",
        "r-003",
        "r-006",
        "r-007",
        "r-008",
        "r-004",
    ]
    assert (
        client.get("/api/reservations?date=2027-03-16").json()["reservations"][0]["id"] == "r-009"
    )
    assert client.get("/api/reservations?date=2099-12-31").json() == {"reservations": []}


def test_capacity_and_conflict_leave_database_unchanged(client: TestClient) -> None:
    before = client.get("/api/reservations?date=2027-03-15").json()
    capacity = client.post(
        "/api/reservations",
        json={
            "room_id": "andes",
            "date": "2027-03-15",
            "start": "08:00",
            "end": "08:15",
            "title": "Too many",
            "attendees": 9,
        },
    )
    assert capacity.status_code == 422
    assert capacity.json()["error"]["code"] == "capacity_exceeded"
    assert capacity.json()["error"]["field"] == "attendees"
    conflict = client.post(
        "/api/reservations",
        json={
            "room_id": "andes",
            "date": "2027-03-15",
            "start": "09:45",
            "end": "10:15",
            "title": "Overlap",
            "attendees": 2,
        },
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "reservation_conflict"
    assert conflict.json()["error"]["field"] is None
    assert client.get("/api/reservations?date=2027-03-15").json() == before
