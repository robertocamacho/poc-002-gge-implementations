from fastapi.testclient import TestClient

from tests.conftest import booking


def search(client: TestClient, date: str, start: str, end: str, attendees: str = "1"):
    return client.get(
        "/api/availability",
        params={"date": date, "start": start, "end": end, "attendees": attendees},
    )


def room_ids(response) -> list[str]:
    return [room["id"] for room in response.json()["rooms"]]


def free(client: TestClient, room_id: str, date: str):
    response = client.get(f"/api/rooms/{room_id}/free-intervals", params={"date": date})
    return [(i["start"], i["end"]) for i in response.json()["intervals"]]


def test_availability_excludes_rooms_not_open_for_the_whole_interval(client: TestClient):
    # 2027-04-02 is a Friday: atacama 08-18, titicaca 07-12 + 13-19, andes/huascaran 08-20.
    assert room_ids(search(client, "2027-04-02", "17:30", "18:30")) == [
        "andes",
        "huascaran",
        "titicaca",
    ]
    assert room_ids(search(client, "2027-04-02", "17:00", "18:00")) == [
        "andes",
        "atacama",
        "huascaran",
        "titicaca",
    ]


def test_availability_interval_inside_the_lunch_gap_or_across_it_excludes_titicaca(
    client: TestClient,
):
    assert "titicaca" not in room_ids(search(client, "2027-04-02", "12:00", "13:00"))
    assert "titicaca" not in room_ids(search(client, "2027-04-02", "11:30", "12:30"))
    assert "titicaca" in room_ids(search(client, "2027-04-02", "11:00", "12:00"))
    assert "titicaca" in room_ids(search(client, "2027-04-02", "13:00", "14:00"))


def test_availability_before_default_opening_lists_only_rooms_open_then(client: TestClient):
    response = search(client, "2027-04-02", "06:30", "07:30")

    assert response.status_code == 200
    assert room_ids(response) == []
    assert room_ids(search(client, "2027-04-02", "07:00", "08:00")) == ["titicaca"]


def test_availability_on_a_closed_weekday_and_a_closed_exception_date(client: TestClient):
    assert room_ids(search(client, "2027-04-03", "09:00", "10:00")) == [
        "andes",
        "huascaran",
        "titicaca",
    ]
    assert "andes" not in room_ids(search(client, "2027-03-17", "09:00", "10:00"))


def test_availability_follows_an_exception_with_touching_intervals(client: TestClient):
    # titicaca exception on 2027-03-19: 10:00-12:00 and 12:00-15:00 behave as 10:00-15:00.
    assert "titicaca" in room_ids(search(client, "2027-03-19", "11:00", "13:00"))
    assert "titicaca" not in room_ids(search(client, "2027-03-19", "09:00", "11:00"))
    assert "titicaca" not in room_ids(search(client, "2027-03-19", "14:00", "15:15"))


def test_availability_accepts_the_06_00_to_22_00_window_and_rejects_beyond(client: TestClient):
    inside = search(client, "2027-04-02", "06:00", "06:15")
    after = search(client, "2027-04-02", "21:45", "22:15")
    before = search(client, "2027-04-02", "05:45", "06:15")
    long_ = search(client, "2027-04-02", "06:00", "10:15")

    assert inside.status_code == 200
    assert [(r.status_code, r.json()["error"]["code"]) for r in (after, before, long_)] == [
        (422, "outside_opening_hours")
    ] * 3


def test_free_intervals_follow_the_weekly_schedule_gap_and_bookings(client: TestClient):
    client.post("/api/reservations", json=booking(room_id="titicaca", start="10:00", end="11:00"))

    assert free(client, "titicaca", "2027-04-01") == [
        ("07:00", "10:00"),
        ("11:00", "12:00"),
        ("13:00", "19:00"),
    ]


def test_free_intervals_of_closed_dates_are_empty(client: TestClient):
    assert free(client, "atacama", "2027-04-03") == []
    assert free(client, "andes", "2027-03-17") == []


def test_free_intervals_merge_touching_exception_intervals(client: TestClient):
    assert free(client, "titicaca", "2027-03-19") == [("10:00", "15:00")]


def test_free_intervals_never_extend_beyond_opening_intervals(client: TestClient):
    # r-004 titicaca Monday 14:00-16:00 inside 13:00-19:00.
    assert free(client, "titicaca", "2027-03-15") == [
        ("07:00", "12:00"),
        ("13:00", "14:00"),
        ("16:00", "19:00"),
    ]


def test_booking_outside_the_room_schedule_is_rejected_and_inside_is_accepted(client: TestClient):
    before_opening = client.post(
        "/api/reservations", json=booking(room_id="titicaca", start="06:45", end="07:15")
    )
    over_gap = client.post(
        "/api/reservations", json=booking(room_id="titicaca", start="11:30", end="13:30")
    )
    saturday_closed = client.post(
        "/api/reservations", json=booking(room_id="atacama", date="2027-04-03")
    )
    early_titicaca = client.post(
        "/api/reservations", json=booking(room_id="titicaca", start="07:00", end="08:00")
    )

    assert [r.status_code for r in (before_opening, over_gap, saturday_closed)] == [422] * 3
    assert {r.json()["error"]["code"] for r in (before_opening, over_gap, saturday_closed)} == {
        "outside_opening_hours"
    }
    assert early_titicaca.status_code == 201


def test_new_schedule_and_exception_immediately_change_availability(client: TestClient):
    client.put(
        "/api/rooms/atacama/exceptions/2027-04-03",
        json={"intervals": [{"start": "09:00", "end": "11:00"}]},
    )

    assert "atacama" in room_ids(search(client, "2027-04-03", "09:00", "11:00"))
    assert free(client, "atacama", "2027-04-03") == [("09:00", "11:00")]
