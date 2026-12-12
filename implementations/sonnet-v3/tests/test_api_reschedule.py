import pytest
from fastapi.testclient import TestClient

from tests.conftest import booking


def error(response) -> dict:
    return response.json()["error"]


def patch(client: TestClient, reservation_id: str, body: object):
    return client.patch(f"/api/reservations/{reservation_id}", json=body)


def book(client: TestClient, **overrides: object) -> str:
    return client.post("/api/reservations", json=booking(**overrides)).json()["id"]


def test_reschedule_changes_only_the_given_fields_and_keeps_identity(client: TestClient):
    response = patch(client, "r-001", {"date": "2027-03-16", "start": "13:00", "end": "14:30"})

    assert response.status_code == 200
    assert response.json() == {
        "id": "r-001",
        "room_id": "andes",
        "date": "2027-03-16",
        "start": "13:00",
        "end": "14:30",
        "title": "Weekly sync",
        "attendees": 6,
        "status": "active",
    }
    assert client.get("/api/reservations/r-001").json() == response.json()


def test_reschedule_can_change_room_and_attendees_together(client: TestClient):
    response = patch(client, "r-001", {"room_id": "titicaca", "attendees": 12})

    assert response.json()["room_id"] == "titicaca"
    assert response.json()["attendees"] == 12
    assert (response.json()["start"], response.json()["end"]) == ("09:00", "10:00")


def test_reschedule_into_its_own_previous_time_does_not_conflict(client: TestClient):
    shrunk = patch(client, "r-001", {"end": "09:30"})
    same = patch(client, "r-001", {"start": "09:00", "end": "09:30"})
    overlapping_itself = patch(client, "r-001", {"start": "09:15", "end": "10:00"})

    assert [r.status_code for r in (shrunk, same, overlapping_itself)] == [200, 200, 200]


def test_reschedule_back_to_back_with_another_reservation_is_allowed(client: TestClient):
    response = patch(client, "r-001", {"start": "09:30", "end": "10:30"})

    assert response.status_code == 200  # r-002 starts at 10:30


def test_reschedule_overlapping_another_active_reservation_is_409_and_changes_nothing(
    client: TestClient,
):
    before = client.get("/api/reservations/r-001").json()

    response = patch(client, "r-001", {"start": "10:00", "end": "11:00"})

    assert (response.status_code, error(response)["code"], error(response)["field"]) == (
        409,
        "reservation_conflict",
        None,
    )
    assert client.get("/api/reservations/r-001").json() == before


def test_reschedule_over_a_cancelled_reservation_is_allowed(client: TestClient):
    response = patch(client, "r-001", {"start": "13:00", "end": "14:00"})  # r-005 cancelled

    assert response.status_code == 200


def test_reschedule_into_another_room_is_checked_against_that_room(client: TestClient):
    response = patch(
        client, "r-001", {"room_id": "atacama", "attendees": 3}
    )  # r-003 atacama 09:00-09:30

    assert (response.status_code, error(response)["code"]) == (409, "reservation_conflict")


@pytest.mark.parametrize(
    ("body", "code", "field", "status"),
    [
        ({"start": "07:45", "end": "09:00"}, "outside_opening_hours", "start", 422),
        ({"start": "19:00", "end": "20:15"}, "outside_opening_hours", "end", 422),
        ({"start": "08:00", "end": "12:15"}, "outside_opening_hours", "end", 422),
        ({"attendees": 9}, "capacity_exceeded", "attendees", 422),
        ({"room_id": "ghost"}, "room_not_found", "room_id", 404),
        (
            {"room_id": "atacama", "date": "2027-03-19", "start": "17:00", "end": "18:15"},
            "outside_opening_hours",
            None,
            422,
        ),
    ],
)
def test_reschedule_applies_every_booking_rule(
    client: TestClient, body: dict, code: str, field: str | None, status: int
):
    before = client.get("/api/reservations/r-001").json()

    response = patch(client, "r-001", body)

    assert (response.status_code, error(response)["code"]) == (status, code)
    if field is not None:
        assert error(response)["field"] == field
    assert client.get("/api/reservations/r-001").json() == before


def test_reschedule_respects_the_room_schedule_and_exceptions(client: TestClient):
    saturday_atacama = patch(client, "r-003", {"date": "2027-03-20"})  # Atacama closed Saturdays
    closed_andes_day = patch(client, "r-001", {"date": "2027-03-17"})  # andes exception: closed
    titicaca_exception = patch(
        client, "r-004", {"date": "2027-03-19", "start": "10:00", "end": "13:00"}
    )  # exception 10:00-12:00 + 12:00-15:00 touching

    assert saturday_atacama.status_code == 422
    assert closed_andes_day.status_code == 422
    assert titicaca_exception.status_code == 200


def test_reschedule_may_span_touching_intervals_but_not_a_gap(client: TestClient):
    gap = patch(client, "r-004", {"date": "2027-03-16", "start": "11:00", "end": "14:00"})
    touching = patch(client, "r-004", {"date": "2027-03-19", "start": "11:00", "end": "14:00"})

    assert error(gap)["code"] == "outside_opening_hours"  # Tuesday: 07-12, 13-19
    assert touching.status_code == 200


def test_cancelled_reservation_cannot_be_rescheduled(client: TestClient):
    before = client.get("/api/reservations/r-005").json()

    response = patch(client, "r-005", {"start": "15:00", "end": "16:00"})

    assert (response.status_code, error(response)["code"], error(response)["field"]) == (
        409,
        "reservation_cancelled",
        None,
    )
    assert client.get("/api/reservations/r-005").json() == before


def test_unknown_reservation_is_404(client: TestClient):
    response = patch(client, "r-999", {"attendees": 2})

    assert (response.status_code, error(response)["code"]) == (404, "reservation_not_found")


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({}, None),
        ({"title": "New"}, "title"),
        ({"status": "cancelled"}, "status"),
        ({"id": "r-009"}, "id"),
        ({"date": "2027-02-30"}, "date"),
        ({"date": 5}, "date"),
        ({"start": "9:00"}, "start"),
        ({"start": "09:10"}, "start"),
        ({"end": "10:07"}, "end"),
        ({"start": "10:00", "end": "10:00"}, "end"),
        ({"start": "11:00", "end": "10:00"}, "end"),
        ({"attendees": 0}, "attendees"),
        ({"attendees": "3"}, "attendees"),
        ({"attendees": True}, "attendees"),
        ({"room_id": ""}, "room_id"),
        ({"room_id": 4}, "room_id"),
    ],
)
def test_invalid_reschedule_body_is_422_and_changes_nothing(
    client: TestClient, body: dict, field: str | None
):
    before = client.get("/api/reservations/r-001").json()

    response = patch(client, "r-001", body)

    assert (response.status_code, error(response)["code"], error(response)["field"]) == (
        422,
        "invalid_request",
        field,
    )
    assert client.get("/api/reservations/r-001").json() == before


def test_start_moved_to_or_past_the_existing_end_is_invalid_request_on_end(client: TestClient):
    at_end = patch(client, "r-001", {"start": "10:00"})
    past_end = patch(client, "r-001", {"start": "10:15"})
    end_before_start = patch(client, "r-001", {"end": "09:00"})

    assert [
        (r.status_code, error(r)["code"], error(r)["field"])
        for r in (at_end, past_end, end_before_start)
    ] == [(422, "invalid_request", "end")] * 3


def test_malformed_and_empty_json_bodies_are_invalid_request_with_null_field(client: TestClient):
    malformed = client.patch("/api/reservations/r-001", content=b"{")
    empty = client.patch("/api/reservations/r-001")
    array = client.patch("/api/reservations/r-001", content=b"[]")

    assert [
        (r.status_code, error(r)["code"], error(r)["field"]) for r in (malformed, empty, array)
    ] == [(422, "invalid_request", None)] * 3


def test_invalid_body_takes_precedence_over_cancelled_and_unknown_reservation(client: TestClient):
    cancelled = patch(client, "r-005", {"title": "x"})
    unknown = patch(client, "r-999", {})

    assert (error(cancelled)["code"], error(unknown)["code"]) == ("invalid_request",) * 2


def test_repeated_identical_reschedule_is_idempotent(client: TestClient):
    first = patch(client, "r-001", {"start": "11:30", "end": "12:30"})
    second = patch(client, "r-001", {"start": "11:30", "end": "12:30"})

    assert (first.status_code, second.status_code) == (200, 200)
    assert first.json() == second.json()


def test_reschedule_rejects_foreign_origin_and_unknown_query_parameters(client: TestClient):
    foreign = client.patch(
        "/api/reservations/r-001", json={"attendees": 2}, headers={"Origin": "http://evil.test"}
    )
    unknown = client.patch("/api/reservations/r-001?x=1", json={"attendees": 2})

    assert foreign.status_code == 403
    assert (unknown.status_code, error(unknown)["field"]) == (422, "x")
    assert client.get("/api/reservations/r-001").json()["attendees"] == 6


def test_a_rescheduled_reservation_blocks_its_new_slot_and_frees_the_old_one(client: TestClient):
    patch(client, "r-001", {"start": "14:00", "end": "15:00"})

    old_slot = client.post(
        "/api/reservations", json=booking(date="2027-03-15", start="09:00", end="10:00")
    )
    new_slot = client.post(
        "/api/reservations", json=booking(date="2027-03-15", start="14:00", end="15:00")
    )

    assert (old_slot.status_code, new_slot.status_code) == (201, 409)
    listed = client.get("/api/reservations", params={"date": "2027-03-15"}).json()["reservations"]
    assert [r["id"] for r in listed if r["id"] == "r-001"] == ["r-001"]
