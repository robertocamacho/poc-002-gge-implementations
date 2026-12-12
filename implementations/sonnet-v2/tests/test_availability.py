from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from .test_rooms import error


def avail(client: TestClient, **params):
    query = {"date": "2027-03-15", "start": "09:00", "end": "10:00", "attendees": "1", **params}
    query = {k: v for k, v in query.items() if v is not None}
    return client.get("/api/availability", params=query)


def ids(response) -> list[str]:
    assert response.status_code == 200, response.text
    return [r["id"] for r in response.json()["rooms"]]


def test_availability_basic(client: TestClient) -> None:
    response = avail(client)
    assert ids(response) == ["titicaca"]
    body = response.json()
    assert {k: body[k] for k in ("date", "start", "end", "attendees")} == {
        "date": "2027-03-15",
        "start": "09:00",
        "end": "10:00",
        "attendees": 1,
    }


def test_availability_half_open(client: TestClient) -> None:
    assert "andes" in ids(avail(client, start="10:00", end="10:30"))
    assert "andes" not in ids(avail(client, start="10:00", end="10:45"))
    assert "andes" in ids(avail(client, start="11:30", end="12:00"))


def test_availability_ignores_cancelled(client: TestClient) -> None:
    assert "andes" in ids(avail(client, start="13:00", end="14:00"))


def test_availability_capacity(client: TestClient) -> None:
    assert ids(avail(client, start="08:00", end="09:00", attendees="9")) == ["titicaca"]
    assert ids(avail(client, start="17:00", end="18:00", attendees="13")) == []
    assert ids(avail(client, start="17:00", end="18:00", attendees="12")) == [
        "titicaca",
    ]
    assert ids(avail(client, start="17:00", end="18:00", attendees="4")) == [
        "andes",
        "atacama",
        "titicaca",
    ]
    assert ids(avail(client, start="17:00", end="18:00", attendees="99999999999999999999")) == []


@pytest.mark.parametrize(
    "overrides",
    [
        {"date": None},
        {"start": None},
        {"end": None},
        {"attendees": None},
        {"attendees": "0"},
        {"attendees": "-1"},
        {"attendees": "x"},
        {"attendees": "1.5"},
        {"date": "2027-13-01"},
        {"start": "10:00", "end": "09:00"},
        {"start": "10:00", "end": "10:00"},
        {"start": "09:07"},
        {"end": ""},
    ],
)
def test_availability_invalid(client: TestClient, overrides: dict) -> None:
    response = avail(client, **overrides)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"


def test_availability_fields(client: TestClient) -> None:
    error(avail(client, date=None), 422, "invalid_request", "date")
    error(avail(client, start="10:00", end="09:00"), 422, "invalid_request", "end")
    error(avail(client, attendees="x"), 422, "invalid_request", "attendees")
    error(
        client.get(
            "/api/availability?date=2027-03-15&date=2027-03-15&start=09:00&end=10:00&attendees=1"
        ),
        422,
        "invalid_request",
        "date",
    )
    error(avail(client, extra="1"), 422, "invalid_request", "extra")


@pytest.mark.parametrize(
    ("start", "end"), [("05:45", "07:00"), ("21:00", "22:15"), ("08:00", "12:15")]
)
def test_availability_outside_hours(client: TestClient, start: str, end: str) -> None:
    response = avail(client, start=start, end=end)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "outside_opening_hours"


def free(client: TestClient, room: str, date: str = "2027-03-15"):
    return client.get(f"/api/rooms/{room}/free-intervals", params={"date": date})


def test_free_intervals(client: TestClient) -> None:
    body = free(client, "andes").json()
    assert body == {
        "room_id": "andes",
        "date": "2027-03-15",
        "intervals": [
            {"start": "08:00", "end": "09:00"},
            {"start": "10:00", "end": "10:30"},
            {"start": "11:30", "end": "20:00"},
        ],
    }


def test_free_intervals_empty_and_full(client: TestClient) -> None:
    assert free(client, "huascaran").json()["intervals"] == []
    assert free(client, "andes", "2027-04-01").json()["intervals"] == [
        {"start": "08:00", "end": "20:00"}
    ]


def test_free_intervals_merge_adjacent(client: TestClient) -> None:
    for start, end in [("08:00", "09:00"), ("09:00", "10:00"), ("10:00", "11:00")]:
        body = {
            "room_id": "atacama",
            "date": "2027-05-05",
            "start": start,
            "end": end,
            "title": "t",
            "attendees": 1,
        }
        assert client.post("/api/reservations", json=body).status_code == 201
    assert free(client, "atacama", "2027-05-05").json()["intervals"] == [
        {"start": "11:00", "end": "18:00"}
    ]


def test_free_intervals_errors(client: TestClient) -> None:
    error(free(client, "nope"), 404, "room_not_found", None)
    error(client.get("/api/rooms/andes/free-intervals"), 422, "invalid_request", "date")
    error(free(client, "andes", "bad"), 422, "invalid_request", "date")
