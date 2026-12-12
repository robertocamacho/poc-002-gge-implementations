from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from tests.conftest import booking


def test_simultaneous_identical_bookings_create_exactly_one_reservation(client: TestClient):
    def attempt(_: int) -> int:
        return client.post("/api/reservations", json=booking()).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = sorted(pool.map(attempt, range(8)))

    assert statuses == [201] + [409] * 7
    listed = client.get("/api/reservations", params={"date": "2027-04-01"}).json()["reservations"]
    assert len(listed) == 1


def test_simultaneous_mutually_overlapping_bookings_create_exactly_one_reservation(
    client: TestClient,
):
    slots = [("09:00", "10:00"), ("09:30", "10:30"), ("09:45", "10:15"), ("09:15", "10:00")]

    def attempt(slot: tuple[str, str]) -> int:
        return client.post(
            "/api/reservations", json=booking(start=slot[0], end=slot[1])
        ).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = sorted(pool.map(attempt, slots))

    booked = client.get("/api/reservations", params={"date": "2027-04-01"}).json()["reservations"]
    assert statuses == [201, 409, 409, 409]
    assert len(booked) == 1


def test_simultaneous_cancellations_are_all_successful_and_identical(client: TestClient):
    def cancel(_: int) -> tuple[int, str]:
        response = client.post("/api/reservations/r-001/cancel")
        return response.status_code, response.json()["status"]

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = set(pool.map(cancel, range(6)))

    assert results == {(200, "cancelled")}


def test_simultaneous_room_registrations_with_same_id_create_one_room(client: TestClient):
    def register(_: int) -> int:
        return client.post(
            "/api/rooms", json={"id": "race", "name": "Race", "capacity": 4}
        ).status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        statuses = sorted(pool.map(register, range(6)))

    assert statuses == [201] + [409] * 5


def test_simultaneous_reschedules_into_one_slot_move_exactly_one_reservation(client: TestClient):
    ids = [
        client.post("/api/reservations", json=booking(start=f"1{n}:00", end=f"1{n}:30")).json()[
            "id"
        ]
        for n in range(4)
    ]

    def move(reservation_id: str) -> int:
        body = {"start": "15:00", "end": "16:00"}
        return client.patch(f"/api/reservations/{reservation_id}", json=body).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = sorted(pool.map(move, ids))

    moved = [
        r
        for r in client.get("/api/reservations", params={"date": "2027-04-01"}).json()[
            "reservations"
        ]
        if r["start"] == "15:00"
    ]
    assert statuses == [200, 409, 409, 409]
    assert len(moved) == 1


def test_simultaneous_booking_and_schedule_change_never_leave_a_booking_outside_opening(
    client: TestClient,
):
    days = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
    morning_only = {day: [{"start": "08:00", "end": "09:00"}] for day in days}
    morning_only["monday"] = [{"start": "08:00", "end": "20:00"}]  # seed bookings stay valid

    def book() -> int:
        body = booking(date="2027-04-06", start="09:00", end="10:00")
        return client.post("/api/reservations", json=body).status_code

    def shrink() -> int:
        return client.put("/api/rooms/andes/schedule", json={"weekly": morning_only}).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        booked, shrunk = pool.submit(book), pool.submit(shrink)
        outcome = (booked.result(), shrunk.result())

    assert outcome in {(201, 409), (422, 200)}
