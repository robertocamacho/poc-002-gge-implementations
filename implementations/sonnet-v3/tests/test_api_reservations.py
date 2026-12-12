import pytest
from fastapi.testclient import TestClient

from tests.conftest import booking


def error(response) -> dict:
    return response.json()["error"]


def test_booking_creates_an_active_trimmed_reservation_with_new_id(client: TestClient):
    response = client.post("/api/reservations", json=booking(title="  Kickoff  "))

    assert response.status_code == 201
    assert response.json() == {
        "id": "r-010",
        "room_id": "andes",
        "date": "2027-04-01",
        "start": "09:00",
        "end": "10:00",
        "title": "Kickoff",
        "attendees": 4,
        "status": "active",
    }
    assert client.get("/api/reservations/r-010").json() == response.json()


def test_reservation_ids_are_unique_and_never_reused_after_cancellation(client: TestClient):
    first = client.post("/api/reservations", json=booking()).json()["id"]
    client.post(f"/api/reservations/{first}/cancel")

    second = client.post("/api/reservations", json=booking()).json()["id"]

    assert (first, second) == ("r-010", "r-011")


def test_back_to_back_bookings_in_one_room_are_allowed(client: TestClient):
    first = client.post("/api/reservations", json=booking(start="09:00", end="10:00"))
    second = client.post("/api/reservations", json=booking(start="10:00", end="11:00"))

    assert (first.status_code, second.status_code) == (201, 201)


def test_overlapping_booking_is_409_and_creates_nothing(client: TestClient):
    response = client.post(
        "/api/reservations", json=booking(date="2027-03-15", start="09:30", end="10:30")
    )

    assert response.status_code == 409
    assert error(response)["code"] == "reservation_conflict"
    assert error(response)["field"] is None
    assert (
        len(client.get("/api/reservations", params={"date": "2027-03-15"}).json()["reservations"])
        == 8
    )


def test_same_slot_in_another_room_or_on_another_date_is_allowed(client: TestClient):
    other_room = client.post(
        "/api/reservations",
        json=booking(room_id="titicaca", date="2027-03-15", start="09:00", end="10:00"),
    )
    other_day = client.post(
        "/api/reservations", json=booking(date="2027-03-16", start="09:00", end="10:00")
    )

    assert (other_room.status_code, other_day.status_code) == (201, 201)


def test_slot_of_cancelled_reservation_can_be_booked_again(client: TestClient):
    response = client.post(
        "/api/reservations", json=booking(date="2027-03-15", start="13:00", end="14:00")
    )

    assert response.status_code == 201


def test_capacity_boundary_is_inclusive(client: TestClient):
    at_capacity = client.post("/api/reservations", json=booking(attendees=8))
    above = client.post("/api/reservations", json=booking(start="11:00", end="12:00", attendees=9))

    assert at_capacity.status_code == 201
    assert (above.status_code, error(above)["code"], error(above)["field"]) == (
        422,
        "capacity_exceeded",
        "attendees",
    )


def test_opening_hours_and_duration_boundaries(client: TestClient):
    open_to_close = client.post(
        "/api/reservations", json=booking(room_id="andes", start="08:00", end="12:00")
    )
    last_slot = client.post(
        "/api/reservations", json=booking(room_id="andes", start="19:45", end="20:00")
    )
    too_early = client.post("/api/reservations", json=booking(start="07:45", end="08:15"))
    too_late = client.post("/api/reservations", json=booking(start="19:45", end="20:15"))
    too_long = client.post("/api/reservations", json=booking(start="12:00", end="16:15"))
    before_window = client.post("/api/reservations", json=booking(start="05:45", end="06:15"))
    after_window = client.post("/api/reservations", json=booking(start="21:45", end="22:15"))

    assert (open_to_close.status_code, last_slot.status_code) == (201, 201)
    rejected = (too_early, too_late, too_long, before_window, after_window)
    assert [r.status_code for r in rejected] == [422, 422, 422, 422, 422]
    assert {error(r)["code"] for r in rejected} == {"outside_opening_hours"}
    assert error(too_early)["field"] in ("start", "end")


def test_unknown_room_in_body_is_404_on_room_id(client: TestClient):
    response = client.post("/api/reservations", json=booking(room_id="ghost"))

    assert (response.status_code, error(response)["code"], error(response)["field"]) == (
        404,
        "room_not_found",
        "room_id",
    )


def test_invalid_bodies_are_422_and_create_nothing(client: TestClient):
    bad = [
        booking(date="2027-02-30"),
        booking(start="9:00"),
        booking(start="10:00", end="09:00"),
        booking(title="   "),
        booking(attendees=0),
        booking(attendees="3"),
        booking(extra=1),
        booking(date="2100-01-01"),
        booking(start="09:10"),
    ]
    codes = [client.post("/api/reservations", json=body).json()["error"]["code"] for body in bad]

    assert codes == ["invalid_request"] * 9
    assert (
        len(client.get("/api/reservations", params={"date": "2027-04-01"}).json()["reservations"])
        == 0
    )


@pytest.mark.parametrize("field", ["date", "start", "end"])
def test_non_string_date_or_time_is_invalid_request_on_that_field(client: TestClient, field: str):
    response = client.post("/api/reservations", json=booking(**{field: 900}))

    assert (response.status_code, error(response)["code"], error(response)["field"]) == (
        422,
        "invalid_request",
        field,
    )


def test_start_after_end_names_end_field(client: TestClient):
    response = client.post("/api/reservations", json=booking(start="11:00", end="10:00"))

    assert error(response)["field"] == "end"


def test_missing_field_is_named(client: TestClient):
    body = booking()
    del body["title"]

    assert error(client.post("/api/reservations", json=body))["field"] == "title"


def test_invalid_input_takes_precedence_over_unknown_room(client: TestClient):
    response = client.post("/api/reservations", json=booking(room_id="ghost", attendees=0))

    assert error(response)["code"] == "invalid_request"


def test_title_with_markup_is_stored_verbatim(client: TestClient):
    title = "<img src=x onerror=alert(1)> ' OR 1=1"

    created = client.post("/api/reservations", json=booking(title=title)).json()

    assert client.get(f"/api/reservations/{created['id']}").json()["title"] == title


def test_list_is_sorted_by_room_start_id_and_includes_both_statuses(client: TestClient):
    reservations = client.get("/api/reservations", params={"date": "2027-03-15"}).json()[
        "reservations"
    ]

    assert [(r["room_id"], r["start"], r["id"]) for r in reservations] == [
        ("andes", "09:00", "r-001"),
        ("andes", "10:30", "r-002"),
        ("andes", "13:00", "r-005"),
        ("atacama", "09:00", "r-003"),
        ("huascaran", "08:00", "r-006"),
        ("huascaran", "12:00", "r-007"),
        ("huascaran", "16:00", "r-008"),
        ("titicaca", "14:00", "r-004"),
    ]
    assert reservations[2]["status"] == "cancelled"


def test_list_can_be_limited_to_one_room_and_empty_day_is_empty_list(client: TestClient):
    only_atacama = client.get(
        "/api/reservations", params={"date": "2027-03-15", "room_id": "atacama"}
    )
    empty = client.get("/api/reservations", params={"date": "2030-01-01"})

    assert [r["id"] for r in only_atacama.json()["reservations"]] == ["r-003"]
    assert empty.json() == {"reservations": []}


def test_list_validation_and_unknown_room_filter(client: TestClient):
    missing = client.get("/api/reservations")
    ghost = client.get("/api/reservations", params={"date": "2027-03-15", "room_id": "ghost"})
    empty_room = client.get("/api/reservations?date=2027-03-15&room_id=")
    repeated = client.get("/api/reservations?date=2027-03-15&date=2027-03-16")

    assert (missing.status_code, error(missing)["field"]) == (422, "date")
    assert (ghost.status_code, error(ghost)["code"], error(ghost)["field"]) == (
        404,
        "room_not_found",
        "room_id",
    )
    assert (error(empty_room)["code"], error(empty_room)["field"]) == ("invalid_request", "room_id")
    assert error(repeated)["field"] == "date"


def test_unknown_reservation_is_404_for_get_and_cancel(client: TestClient):
    got = client.get("/api/reservations/r-999")
    cancelled = client.post("/api/reservations/r-999/cancel")

    for response in (got, cancelled):
        assert response.status_code == 404
        assert error(response)["code"] == "reservation_not_found"
        assert error(response)["field"] is None


def test_cancel_sets_status_and_repeated_cancel_is_a_no_op(client: TestClient):
    first = client.post("/api/reservations/r-001/cancel")
    second = client.post("/api/reservations/r-001/cancel", json={})

    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert first.json()["status"] == "cancelled"
    assert client.get("/api/reservations/r-001").json() == first.json()


def test_cancel_with_unknown_body_field_is_rejected_and_changes_nothing(client: TestClient):
    response = client.post("/api/reservations/r-001/cancel", json={"status": "active"})

    assert (response.status_code, error(response)["field"]) == (422, "status")
    assert client.get("/api/reservations/r-001").json()["status"] == "active"


def test_free_intervals_of_seed_day(client: TestClient):
    response = client.get("/api/rooms/andes/free-intervals", params={"date": "2027-03-15"})

    assert response.json() == {
        "room_id": "andes",
        "date": "2027-03-15",
        "intervals": [
            {"start": "08:00", "end": "09:00"},
            {"start": "10:00", "end": "10:30"},
            {"start": "11:30", "end": "20:00"},
        ],
    }


def test_free_intervals_fully_booked_day_and_empty_day(client: TestClient):
    full = client.get("/api/rooms/huascaran/free-intervals", params={"date": "2027-03-15"})
    empty = client.get("/api/rooms/andes/free-intervals", params={"date": "2027-05-01"})

    assert full.json()["intervals"] == []
    assert empty.json()["intervals"] == [{"start": "08:00", "end": "20:00"}]


def test_free_intervals_follow_bookings_and_cancellations(client: TestClient):
    created = client.post(
        "/api/reservations", json=booking(room_id="andes", start="09:00", end="10:00")
    )
    day = {"date": "2027-04-01"}
    assert client.get("/api/rooms/andes/free-intervals", params=day).json()["intervals"] == [
        {"start": "08:00", "end": "09:00"},
        {"start": "10:00", "end": "20:00"},
    ]

    client.post(f"/api/reservations/{created.json()['id']}/cancel")

    assert client.get("/api/rooms/andes/free-intervals", params=day).json()["intervals"] == [
        {"start": "08:00", "end": "20:00"},
    ]


def test_free_intervals_errors(client: TestClient):
    ghost = client.get("/api/rooms/ghost/free-intervals", params={"date": "2027-03-15"})
    no_date = client.get("/api/rooms/andes/free-intervals")

    assert (ghost.status_code, error(ghost)["code"], error(ghost)["field"]) == (
        404,
        "room_not_found",
        None,
    )
    assert (no_date.status_code, error(no_date)["field"]) == (422, "date")


def test_booking_between_two_seeded_reservations_touching_both_is_created(client: TestClient):
    # Seed: andes has "Weekly sync" 09:00-10:00 and "Design review" 10:30-11:30 on 2027-03-15.
    response = client.post(
        "/api/reservations",
        json=booking(date="2027-03-15", start="10:00", end="10:30", title="Client call"),
    )

    assert response.status_code == 201
    assert (response.json()["start"], response.json()["end"]) == ("10:00", "10:30")
