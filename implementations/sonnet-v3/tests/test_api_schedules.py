import copy

import pytest
from fastapi.testclient import TestClient

from tests.conftest import booking

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
DEFAULT_DAY = [{"start": "08:00", "end": "20:00"}]


def week(**overrides: list[dict[str, str]]) -> dict[str, list[dict[str, str]]]:
    return {day: overrides.get(day, copy.deepcopy(DEFAULT_DAY)) for day in DAYS}


def error(response) -> dict:
    return response.json()["error"]


def put_schedule(client: TestClient, room_id: str, body: object):
    return client.put(f"/api/rooms/{room_id}/schedule", json=body)


def put_exception(client: TestClient, date: str, intervals: object, room_id: str = "andes"):
    return client.put(f"/api/rooms/{room_id}/exceptions/{date}", json={"intervals": intervals})


def test_room_without_configured_schedule_has_the_default_schedule(client: TestClient):
    response = client.get("/api/rooms/andes/schedule")

    assert response.status_code == 200
    assert response.json() == {"room_id": "andes", "weekly": week()}


def test_seeded_schedule_is_returned_with_all_seven_weekdays(client: TestClient):
    weekly = client.get("/api/rooms/atacama/schedule").json()["weekly"]

    assert list(weekly) == DAYS
    assert weekly["friday"] == [{"start": "08:00", "end": "18:00"}]
    assert weekly["saturday"] == []
    assert client.get("/api/rooms/titicaca/schedule").json()["weekly"]["monday"] == [
        {"start": "07:00", "end": "12:00"},
        {"start": "13:00", "end": "19:00"},
    ]


def test_newly_registered_room_has_the_default_schedule(client: TestClient):
    client.post("/api/rooms", json={"id": "fresh", "name": "Fresh", "capacity": 3})

    assert client.get("/api/rooms/fresh/schedule").json()["weekly"] == week()


def test_put_schedule_stores_and_returns_the_schedule_and_survives_reads(client: TestClient):
    body = {
        "weekly": week(
            monday=[{"start": "09:00", "end": "12:00"}, {"start": "12:00", "end": "14:00"}],
            sunday=[],
        )
    }

    response = put_schedule(client, "andes", body)

    assert response.status_code == 200
    assert response.json() == {"room_id": "andes", **body}
    assert client.get("/api/rooms/andes/schedule").json() == response.json()


def test_put_schedule_replaces_the_whole_previous_schedule(client: TestClient):
    put_schedule(client, "andes", {"weekly": week(monday=[])})
    put_schedule(client, "andes", {"weekly": week(tuesday=[])})

    weekly = client.get("/api/rooms/andes/schedule").json()["weekly"]

    assert weekly["monday"] == DEFAULT_DAY
    assert weekly["tuesday"] == []


def test_schedule_of_an_unknown_room_is_404_with_null_field(client: TestClient):
    get = client.get("/api/rooms/ghost/schedule")
    put = put_schedule(client, "ghost", {"weekly": week()})

    assert [(r.status_code, error(r)["code"], error(r)["field"]) for r in (get, put)] == [
        (404, "room_not_found", None)
    ] * 2


def interval(start: str, end: str) -> dict[str, str]:
    return {"start": start, "end": end}


INVALID_DAYS = {
    "overlapping": [interval("08:00", "12:00"), interval("11:45", "14:00")],
    "unordered": [interval("13:00", "14:00"), interval("08:00", "09:00")],
    "start_not_before_end": [interval("10:00", "10:00")],
    "reversed": [interval("12:00", "10:00")],
    "before_window": [interval("05:45", "09:00")],
    "after_window": [interval("20:00", "22:15")],
    "bad_granularity": [interval("08:10", "09:00")],
    "bad_time_format": [interval("8:00", "09:00")],
    "extra_key": [{"start": "08:00", "end": "09:00", "note": "x"}],
    "missing_end": [{"start": "08:00"}],
    "not_an_object": ["08:00-09:00"],
    "not_a_list": {"start": "08:00", "end": "09:00"},
    "non_string_time": [{"start": 800, "end": 900}],
}


@pytest.mark.parametrize("day", list(INVALID_DAYS.values()), ids=list(INVALID_DAYS))
def test_invalid_weekday_intervals_are_rejected_on_weekly_and_store_nothing(
    client: TestClient, day: object
):
    response = put_schedule(client, "andes", {"weekly": {**week(), "wednesday": day}})

    assert (response.status_code, error(response)["code"], error(response)["field"]) == (
        422,
        "invalid_request",
        "weekly",
    )
    assert client.get("/api/rooms/andes/schedule").json()["weekly"] == week()


def test_window_edges_06_00_and_22_00_are_accepted(client: TestClient):
    response = put_schedule(client, "andes", {"weekly": week(monday=[interval("06:00", "22:00")])})

    assert response.status_code == 200


def test_missing_or_unknown_weekday_is_rejected(client: TestClient):
    missing = week()
    del missing["sunday"]
    unknown = {**week(), "funday": []}

    responses = [put_schedule(client, "andes", {"weekly": b}) for b in (missing, unknown, {})]

    assert [(r.status_code, error(r)["field"]) for r in responses] == [(422, "weekly")] * 3


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({}, "weekly"),
        ({"weekly": []}, "weekly"),
        ({"weekly": None}, "weekly"),
        ({"weekly": week(), "extra": 1}, "extra"),
    ],
)
def test_schedule_body_shape_is_validated(client: TestClient, body: object, field: str):
    response = put_schedule(client, "andes", body)

    assert (response.status_code, error(response)["code"], error(response)["field"]) == (
        422,
        "invalid_request",
        field,
    )


def test_malformed_schedule_json_is_invalid_request_with_null_field(client: TestClient):
    response = client.put("/api/rooms/andes/schedule", content=b"{nope")

    assert (response.status_code, error(response)["code"], error(response)["field"]) == (
        422,
        "invalid_request",
        None,
    )


def test_invalid_schedule_for_an_unknown_room_reports_invalid_request_first(client: TestClient):
    response = put_schedule(client, "ghost", {"weekly": {}})

    assert error(response)["code"] == "invalid_request"


def test_schedule_change_that_leaves_an_active_reservation_outside_is_rejected(client: TestClient):
    # r-001: andes, Monday 2027-03-15, 09:00-10:00 active.
    response = put_schedule(client, "andes", {"weekly": week(monday=[interval("10:00", "20:00")])})

    assert (response.status_code, error(response)["code"], error(response)["field"]) == (
        409,
        "opening_conflict",
        None,
    )
    assert client.get("/api/rooms/andes/schedule").json()["weekly"] == week()


def test_schedule_change_leaving_reservation_exactly_inside_is_accepted(client: TestClient):
    response = put_schedule(client, "andes", {"weekly": week(monday=[interval("09:00", "13:00")])})

    assert response.status_code == 200


def test_cancelled_reservations_do_not_block_a_schedule_change(client: TestClient):
    # r-005: andes, Monday 2027-03-15, 13:00-14:00 cancelled; active ones end by 11:30.
    body = {"weekly": week(monday=[interval("08:00", "12:00")])}

    assert put_schedule(client, "andes", body).status_code == 200


def test_closing_a_weekday_with_an_active_reservation_is_rejected(client: TestClient):
    response = put_schedule(client, "andes", {"weekly": week(monday=[])})

    assert error(response)["code"] == "opening_conflict"


def test_touching_intervals_keep_a_spanning_reservation_valid(client: TestClient):
    body = {"weekly": week(monday=[interval("08:00", "10:00"), interval("10:00", "12:00")])}

    assert put_schedule(client, "andes", body).status_code == 200


def test_gap_between_intervals_splitting_a_reservation_is_rejected(client: TestClient):
    body = {"weekly": week(monday=[interval("08:00", "09:30"), interval("09:30", "09:45")])}
    gap = {"weekly": week(monday=[interval("08:00", "09:30"), interval("10:00", "20:00")])}

    assert put_schedule(client, "andes", body).status_code == 409
    assert put_schedule(client, "andes", gap).status_code == 409


def test_schedule_change_checks_only_the_rooms_own_reservations(client: TestClient):
    response = put_schedule(
        client, "atacama", {"weekly": week(monday=[interval("08:00", "09:30")])}
    )
    other = put_schedule(client, "titicaca", {"weekly": week(tuesday=[interval("06:00", "07:00")])})

    assert response.status_code == 200
    assert other.status_code == 200


def test_schedule_change_respects_existing_exceptions(client: TestClient):
    put_exception(client, "2027-03-22", [interval("08:00", "20:00")], room_id="andes")
    client.post("/api/reservations", json=booking(date="2027-03-22", start="09:00", end="10:00"))

    closed_mondays = put_schedule(
        client, "andes", {"weekly": week(monday=[interval("15:00", "16:00")])}
    )

    assert error(closed_mondays)["code"] == "opening_conflict"  # r-001 on 2027-03-15
    ok = put_schedule(client, "andes", {"weekly": week(monday=[interval("08:00", "12:00")])})
    assert ok.status_code == 200  # 2027-03-22 is a Monday covered by its exception


def test_exceptions_are_listed_sorted_by_date_with_seed_data(client: TestClient):
    put_exception(client, "2027-03-10", [interval("09:00", "10:00")])

    andes = client.get("/api/rooms/andes/exceptions")
    titicaca = client.get("/api/rooms/titicaca/exceptions")
    atacama = client.get("/api/rooms/atacama/exceptions")

    assert andes.json() == {
        "room_id": "andes",
        "exceptions": [
            {"date": "2027-03-10", "intervals": [interval("09:00", "10:00")]},
            {"date": "2027-03-17", "intervals": []},
        ],
    }
    assert titicaca.json()["exceptions"] == [
        {
            "date": "2027-03-19",
            "intervals": [interval("10:00", "12:00"), interval("12:00", "15:00")],
        }
    ]
    assert atacama.json() == {"room_id": "atacama", "exceptions": []}


def test_put_exception_creates_then_replaces(client: TestClient):
    created = put_exception(client, "2027-05-04", [interval("09:00", "12:00")])
    replaced = put_exception(client, "2027-05-04", [])

    assert created.status_code == 200
    assert created.json() == {"date": "2027-05-04", "intervals": [interval("09:00", "12:00")]}
    assert replaced.json() == {"date": "2027-05-04", "intervals": []}
    listed = client.get("/api/rooms/andes/exceptions").json()["exceptions"]
    assert [e for e in listed if e["date"] == "2027-05-04"] == [replaced.json()]


@pytest.mark.parametrize(
    "date", ["2027-02-30", "2027-3-1", "20270301", "1999-12-31", "2100-01-01", "x"]
)
def test_malformed_exception_date_is_422_on_date(client: TestClient, date: str):
    put = put_exception(client, date, [])
    delete = client.delete(f"/api/rooms/andes/exceptions/{date}")

    assert [(r.status_code, error(r)["code"], error(r)["field"]) for r in (put, delete)] == [
        (422, "invalid_request", "date")
    ] * 2


@pytest.mark.parametrize("day", list(INVALID_DAYS.values()), ids=list(INVALID_DAYS))
def test_invalid_exception_intervals_are_rejected_on_intervals(client: TestClient, day: object):
    response = put_exception(client, "2027-05-04", day)

    assert (response.status_code, error(response)["code"], error(response)["field"]) == (
        422,
        "invalid_request",
        "intervals",
    )
    assert client.delete("/api/rooms/andes/exceptions/2027-05-04").status_code == 404


@pytest.mark.parametrize(
    ("body", "field"),
    [({}, "intervals"), ({"intervals": [], "x": 1}, "x"), ({"intervals": None}, "intervals")],
)
def test_exception_body_shape_is_validated(client: TestClient, body: object, field: str):
    response = client.put("/api/rooms/andes/exceptions/2027-05-04", json=body)

    assert (response.status_code, error(response)["field"]) == (422, field)


def test_exception_of_an_unknown_room_is_404(client: TestClient):
    responses = [
        client.get("/api/rooms/ghost/exceptions"),
        put_exception(client, "2027-05-04", [], room_id="ghost"),
        client.delete("/api/rooms/ghost/exceptions/2027-05-04"),
    ]

    assert [(r.status_code, error(r)["code"]) for r in responses] == [(404, "room_not_found")] * 3


def test_delete_exception_returns_204_empty_and_restores_the_weekly_schedule(client: TestClient):
    response = client.delete("/api/rooms/andes/exceptions/2027-03-17")

    assert (response.status_code, response.content) == (204, b"")
    assert client.get("/api/rooms/andes/exceptions").json()["exceptions"] == []
    free = client.get("/api/rooms/andes/free-intervals", params={"date": "2027-03-17"})
    assert free.json()["intervals"] == [interval("08:00", "20:00")]


def test_delete_unknown_exception_is_404_exception_not_found(client: TestClient):
    first = client.delete("/api/rooms/andes/exceptions/2027-03-17")
    again = client.delete("/api/rooms/andes/exceptions/2027-03-17")

    assert first.status_code == 204
    assert (again.status_code, error(again)["code"], error(again)["field"]) == (
        404,
        "exception_not_found",
        None,
    )


def test_exception_closing_a_date_with_an_active_reservation_is_rejected(client: TestClient):
    response = put_exception(client, "2027-03-15", [])

    assert (response.status_code, error(response)["code"], error(response)["field"]) == (
        409,
        "opening_conflict",
        None,
    )
    assert [e["date"] for e in client.get("/api/rooms/andes/exceptions").json()["exceptions"]] == [
        "2027-03-17"
    ]


def test_exception_replacing_an_exception_is_checked_against_the_new_intervals(client: TestClient):
    put_exception(client, "2027-03-15", [interval("08:00", "12:00")])

    shrink = put_exception(client, "2027-03-15", [interval("10:00", "12:00")])

    assert shrink.status_code == 409
    kept = client.get("/api/rooms/andes/exceptions").json()["exceptions"][0]
    assert kept["intervals"] == [interval("08:00", "12:00")]


def test_exception_ignores_cancelled_reservations_and_other_dates(client: TestClient):
    client.post("/api/reservations/r-001/cancel")
    client.post("/api/reservations/r-002/cancel")

    assert put_exception(client, "2027-03-15", []).status_code == 200


def test_deleting_an_exception_that_would_strand_a_reservation_is_rejected(client: TestClient):
    put_exception(client, "2027-04-05", [interval("06:00", "22:00")])
    client.post("/api/reservations", json=booking(date="2027-04-05", start="21:00", end="22:00"))
    # The weekly schedule is 08:00-20:00, so removing the exception would strand the booking.

    response = client.delete("/api/rooms/andes/exceptions/2027-04-05")

    assert (response.status_code, error(response)["code"]) == (409, "opening_conflict")
    assert any(
        e["date"] == "2027-04-05"
        for e in client.get("/api/rooms/andes/exceptions").json()["exceptions"]
    )


def test_reservation_can_be_booked_in_an_exception_extended_opening(client: TestClient):
    put_exception(client, "2027-04-05", [interval("06:00", "22:00")])

    response = client.post(
        "/api/reservations", json=booking(date="2027-04-05", start="06:00", end="07:00")
    )

    assert response.status_code == 201


def test_schedule_endpoints_reject_unknown_query_parameters_and_foreign_origin(client: TestClient):
    unknown = client.get("/api/rooms/andes/schedule", params={"x": "1"})
    foreign = client.put(
        "/api/rooms/andes/schedule", json={"weekly": week()}, headers={"Origin": "http://evil.test"}
    )
    foreign_delete = client.delete(
        "/api/rooms/andes/exceptions/2027-03-17", headers={"Origin": "http://evil.test"}
    )

    assert (unknown.status_code, error(unknown)["field"]) == (422, "x")
    assert (foreign.status_code, foreign_delete.status_code) == (403, 403)
    assert client.get("/api/rooms/andes/exceptions").json()["exceptions"] != []
