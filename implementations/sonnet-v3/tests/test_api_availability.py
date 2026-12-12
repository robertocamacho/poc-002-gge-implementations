import pytest
from fastapi.testclient import TestClient

from tests.conftest import booking

URL = "/api/availability"


def search(client: TestClient, date="2027-03-15", start="09:00", end="10:00", attendees="3"):
    return client.get(
        URL, params={"date": date, "start": start, "end": end, "attendees": attendees}
    )


def room_ids(response) -> list[str]:
    return [room["id"] for room in response.json()["rooms"]]


def test_availability_excludes_booked_rooms_and_echoes_the_query(client: TestClient):
    response = search(client)

    assert response.status_code == 200
    assert response.json()["date"] == "2027-03-15"
    assert (response.json()["start"], response.json()["end"]) == ("09:00", "10:00")
    assert response.json()["attendees"] == 3
    assert room_ids(response) == ["titicaca"]


def test_availability_filters_by_capacity_inclusive(client: TestClient):
    assert room_ids(search(client, date="2027-03-20", attendees="8")) == [
        "andes",
        "huascaran",
        "titicaca",
    ]
    assert room_ids(search(client, date="2027-03-20", attendees="9")) == ["huascaran", "titicaca"]
    assert room_ids(search(client, date="2027-03-20", attendees="21")) == []


def test_touching_reservation_does_not_block_room(client: TestClient):
    response = search(client, start="10:00", end="10:30", attendees="2")

    assert "andes" in room_ids(response)


def test_one_minute_slot_overlap_cannot_exist_so_quarter_hour_overlap_blocks(client: TestClient):
    response = search(client, start="09:45", end="10:15", attendees="2")

    assert "andes" not in room_ids(response)


def test_cancelled_reservation_does_not_block_availability(client: TestClient):
    response = search(client, start="13:00", end="14:00", attendees="2")

    assert "andes" in room_ids(response)


def test_booking_removes_room_from_availability_and_cancelling_restores_it(client: TestClient):
    created = client.post("/api/reservations", json=booking()).json()
    day = {"date": "2027-04-01", "start": "09:00", "end": "10:00", "attendees": "2"}
    assert "andes" not in room_ids(client.get(URL, params=day))

    client.post(f"/api/reservations/{created['id']}/cancel")

    assert "andes" in room_ids(client.get(URL, params=day))


def test_availability_without_matching_room_is_empty_list(client: TestClient):
    response = search(client, start="08:00", end="12:00", attendees="19")

    assert response.status_code == 200
    assert response.json()["rooms"] == []


def test_interval_outside_opening_hours_is_rejected(client: TestClient):
    early = search(client, start="05:45", end="07:00")
    late = search(client, start="21:00", end="22:15")

    assert (early.status_code, early.json()["error"]["code"]) == (422, "outside_opening_hours")
    assert late.json()["error"]["code"] == "outside_opening_hours"
    assert late.json()["error"]["field"] in ("start", "end")


def test_duration_over_four_hours_is_rejected_and_exactly_four_hours_accepted(client: TestClient):
    assert (
        search(client, start="08:00", end="12:15").json()["error"]["code"]
        == "outside_opening_hours"
    )
    assert search(client, start="08:00", end="12:00").status_code == 200


def test_start_not_before_end_is_invalid_request_on_end(client: TestClient):
    response = search(client, start="10:00", end="10:00")

    assert response.status_code == 422
    assert response.json()["error"] == {
        "code": "invalid_request",
        "message": response.json()["error"]["message"],
        "field": "end",
    }


@pytest.mark.parametrize(
    ("query", "field"),
    [
        ("start=09:00&end=10:00&attendees=2", "date"),
        ("date=2027-03-15&start=9:00&end=10:00&attendees=2", "start"),
        ("date=2027-03-15&start=09:00&end=10:00&attendees=0", "attendees"),
        ("date=2027-03-15&start=09:00&end=&attendees=2", "end"),
        ("date=2027-03-15&start=09:00&end=10:00&attendees=2&extra=1", "extra"),
        ("date=2027-03-15&date=2027-03-16&start=09:00&end=10:00&attendees=2", "date"),
        ("date=2027-03-15&start=09:00&end=10:00", "attendees"),
    ],
)
def test_missing_malformed_empty_unknown_or_repeated_parameter_is_invalid(
    client: TestClient, query: str, field: str
):
    response = client.get(f"{URL}?{query}")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert response.json()["error"]["field"] == field
