from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from .test_rooms import error

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def weekly(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {day: [{"start": "08:00", "end": "20:00"}] for day in DAYS}
    base.update(overrides)
    return base


def iv(start: str, end: str) -> dict[str, Any]:
    return {"start": start, "end": end}


def book(client: TestClient, room: str, date: str, start: str, end: str):
    return client.post(
        "/api/reservations",
        json={
            "room_id": room,
            "date": date,
            "start": start,
            "end": end,
            "title": "T",
            "attendees": 1,
        },
    )


def test_default_schedule_for_unconfigured_room(client: TestClient) -> None:
    body = client.get("/api/rooms/andes/schedule").json()
    assert body == {"room_id": "andes", "weekly": weekly()}
    client.post("/api/rooms", json={"id": "nuevo", "name": "Nuevo", "capacity": 3})
    assert client.get("/api/rooms/nuevo/schedule").json()["weekly"] == weekly()


def test_seeded_schedule(client: TestClient) -> None:
    body = client.get("/api/rooms/titicaca/schedule").json()
    assert body["weekly"]["monday"] == [iv("07:00", "12:00"), iv("13:00", "19:00")]
    assert body["weekly"]["saturday"] == [iv("09:00", "13:00")]
    assert body["weekly"]["sunday"] == []
    assert set(body["weekly"]) == set(DAYS)


def test_schedule_unknown_room(client: TestClient) -> None:
    error(client.get("/api/rooms/nope/schedule"), 404, "room_not_found", None)
    error(
        client.put("/api/rooms/nope/schedule", json={"weekly": weekly()}),
        404,
        "room_not_found",
        None,
    )


def test_put_schedule_roundtrip(client: TestClient) -> None:
    new = weekly(monday=[iv("08:00", "12:00"), iv("12:00", "20:00")], sunday=[])
    response = client.put("/api/rooms/huascaran/schedule", json={"weekly": new})
    assert response.status_code == 200
    assert response.json() == {"room_id": "huascaran", "weekly": new}
    assert client.get("/api/rooms/huascaran/schedule").json()["weekly"] == new


def bad_weekly() -> list[Any]:
    missing = weekly()
    del missing["friday"]
    return [
        missing,
        {**weekly(), "funday": []},
        "x",
        None,
        weekly(monday=[iv("08:00", "08:00")]),
        weekly(monday=[iv("09:00", "08:00")]),
        weekly(monday=[iv("10:00", "11:00"), iv("08:00", "09:00")]),
        weekly(monday=[iv("08:00", "10:00"), iv("09:00", "11:00")]),
        weekly(monday=[iv("05:45", "10:00")]),
        weekly(monday=[iv("10:00", "22:15")]),
        weekly(monday=[iv("08:10", "10:00")]),
        weekly(monday=[{"start": "08:00"}]),
        weekly(monday=[{"start": "08:00", "end": "09:00", "x": "1"}]),
        weekly(monday="08:00-09:00"),
    ]


@pytest.mark.parametrize("index", range(14))
def test_put_schedule_invalid(client: TestClient, index: int) -> None:
    before = client.get("/api/rooms/andes/schedule").json()
    error(
        client.put("/api/rooms/andes/schedule", json={"weekly": bad_weekly()[index]}),
        422,
        "invalid_request",
        "weekly",
    )
    assert client.get("/api/rooms/andes/schedule").json() == before


def test_put_schedule_body_errors(client: TestClient) -> None:
    error(client.put("/api/rooms/andes/schedule", json={}), 422, "invalid_request", "weekly")
    error(
        client.put("/api/rooms/andes/schedule", json={"weekly": weekly(), "x": 1}),
        422,
        "invalid_request",
        "x",
    )
    error(client.put("/api/rooms/andes/schedule", content=b"{"), 422, "invalid_request", None)


def test_schedule_conflict_with_active_reservation(client: TestClient) -> None:
    # andes has r-001 09:00-10:00 and r-002 10:30-11:30 on Monday 2027-03-15
    shrunk = weekly(monday=[iv("10:00", "12:00")])
    error(
        client.put("/api/rooms/andes/schedule", json={"weekly": shrunk}),
        409,
        "opening_conflict",
        None,
    )
    assert client.get("/api/rooms/andes/schedule").json()["weekly"] == weekly()
    # a gap that splits r-002 is also a conflict; touching intervals are fine
    split = weekly(monday=[iv("08:00", "11:00"), iv("11:00", "14:00")])
    assert client.put("/api/rooms/andes/schedule", json={"weekly": split}).status_code == 200
    gap = weekly(monday=[iv("08:00", "11:00"), iv("12:00", "14:00")])
    error(
        client.put("/api/rooms/andes/schedule", json={"weekly": gap}), 409, "opening_conflict", None
    )


def test_schedule_change_ignores_cancelled(client: TestClient) -> None:
    # r-005 (andes 13:00-14:00 on 2027-03-15) is cancelled
    new = weekly(monday=[iv("08:00", "12:00")])
    assert client.put("/api/rooms/andes/schedule", json={"weekly": new}).status_code == 200


def test_opening_hours_follow_schedule(client: TestClient) -> None:
    # atacama is open Mon-Fri 08:00-18:00, closed on weekends
    error(
        book(client, "atacama", "2027-03-16", "17:00", "18:30"), 422, "outside_opening_hours", "end"
    )
    assert book(client, "atacama", "2027-03-16", "17:00", "18:00").status_code == 201
    error(
        book(client, "atacama", "2027-03-20", "10:00", "11:00"),
        422,
        "outside_opening_hours",
        "start",
    )
    # titicaca lunch break; touching intervals may be spanned
    error(
        book(client, "titicaca", "2027-03-16", "11:00", "13:30"),
        422,
        "outside_opening_hours",
        "end",
    )
    assert book(client, "titicaca", "2027-03-16", "11:00", "12:00").status_code == 201
    error(
        book(client, "titicaca", "2027-03-16", "11:30", "13:30"),
        422,
        "outside_opening_hours",
        "end",
    )
    assert book(client, "titicaca", "2027-03-16", "07:00", "07:30").status_code == 201


def test_spanning_touching_intervals(client: TestClient) -> None:
    new = weekly(tuesday=[iv("08:00", "12:00"), iv("12:00", "14:00")])
    client.put("/api/rooms/andes/schedule", json={"weekly": new})
    assert book(client, "andes", "2027-03-16", "11:00", "13:00").status_code == 201


def test_exceptions_listing_and_crud(client: TestClient) -> None:
    assert client.get("/api/rooms/andes/exceptions").json() == {
        "room_id": "andes",
        "exceptions": [{"date": "2027-03-17", "intervals": []}],
    }
    assert client.get("/api/rooms/huascaran/exceptions").json()["exceptions"] == []
    put = client.put(
        "/api/rooms/andes/exceptions/2027-03-10", json={"intervals": [iv("09:00", "12:00")]}
    )
    assert put.status_code == 200
    assert put.json() == {"date": "2027-03-10", "intervals": [iv("09:00", "12:00")]}
    listed = client.get("/api/rooms/andes/exceptions").json()["exceptions"]
    assert [e["date"] for e in listed] == ["2027-03-10", "2027-03-17"]
    replaced = client.put("/api/rooms/andes/exceptions/2027-03-10", json={"intervals": []})
    assert replaced.json() == {"date": "2027-03-10", "intervals": []}
    deleted = client.delete("/api/rooms/andes/exceptions/2027-03-10")
    assert deleted.status_code == 204
    assert deleted.content == b""
    error(client.delete("/api/rooms/andes/exceptions/2027-03-10"), 404, "exception_not_found", None)
    error(client.delete("/api/rooms/nope/exceptions/2027-03-10"), 404, "room_not_found", None)
    error(client.get("/api/rooms/nope/exceptions"), 404, "room_not_found", None)
    error(
        client.put("/api/rooms/nope/exceptions/2027-03-10", json={"intervals": []}),
        404,
        "room_not_found",
        None,
    )


@pytest.mark.parametrize(
    "intervals",
    [
        "x",
        [iv("09:00", "08:00")],
        [iv("11:00", "12:00"), iv("09:00", "10:00")],
        [iv("09:00", "11:00"), iv("10:00", "12:00")],
        [iv("05:00", "08:00")],
        [iv("20:00", "22:15")],
        [iv("09:05", "10:00")],
    ],
)
def test_exception_invalid_intervals(client: TestClient, intervals: Any) -> None:
    error(
        client.put("/api/rooms/andes/exceptions/2027-03-10", json={"intervals": intervals}),
        422,
        "invalid_request",
        "intervals",
    )
    assert client.get("/api/rooms/andes/exceptions").json()["exceptions"] == [
        {"date": "2027-03-17", "intervals": []}
    ]


@pytest.mark.parametrize("date", ["2027-13-01", "2027-3-1", "1999-01-01", "abc"])
def test_exception_invalid_date(client: TestClient, date: str) -> None:
    error(
        client.put(f"/api/rooms/andes/exceptions/{date}", json={"intervals": []}),
        422,
        "invalid_request",
        "date",
    )
    error(client.delete(f"/api/rooms/andes/exceptions/{date}"), 422, "invalid_request", "date")


def test_exception_body_errors(client: TestClient) -> None:
    error(
        client.put("/api/rooms/andes/exceptions/2027-03-10", json={}),
        422,
        "invalid_request",
        "intervals",
    )
    error(
        client.put("/api/rooms/andes/exceptions/2027-03-10", json={"intervals": [], "x": 1}),
        422,
        "invalid_request",
        "x",
    )


def test_exception_conflicts(client: TestClient) -> None:
    # closing 2027-03-15 for andes would strand r-001 / r-002
    error(
        client.put("/api/rooms/andes/exceptions/2027-03-15", json={"intervals": []}),
        409,
        "opening_conflict",
        None,
    )
    error(
        client.put(
            "/api/rooms/andes/exceptions/2027-03-15", json={"intervals": [iv("08:00", "10:30")]}
        ),
        409,
        "opening_conflict",
        None,
    )
    assert client.get("/api/rooms/andes/exceptions").json()["exceptions"] == [
        {"date": "2027-03-17", "intervals": []}
    ]
    # deleting an exception that supports a reservation is a conflict, too
    client.put("/api/rooms/andes/exceptions/2027-03-12", json={"intervals": [iv("06:00", "22:00")]})
    assert book(client, "andes", "2027-03-12", "21:00", "22:00").status_code == 201
    error(client.delete("/api/rooms/andes/exceptions/2027-03-12"), 409, "opening_conflict", None)
    assert len(client.get("/api/rooms/andes/exceptions").json()["exceptions"]) == 2


def test_exception_overrides_weekly(client: TestClient) -> None:
    error(
        book(client, "andes", "2027-03-17", "10:00", "11:00"), 422, "outside_opening_hours", "start"
    )
    client.put("/api/rooms/andes/exceptions/2027-03-17", json={"intervals": [iv("10:00", "12:00")]})
    assert book(client, "andes", "2027-03-17", "10:00", "11:00").status_code == 201
    # touching exception intervals from the seed (titicaca 2027-03-19: 10-12, 12-15)
    assert book(client, "titicaca", "2027-03-19", "11:00", "14:00").status_code == 201
    error(
        book(client, "titicaca", "2027-03-19", "09:00", "10:30"),
        422,
        "outside_opening_hours",
        "start",
    )


def avail(client: TestClient, date: str, start: str, end: str, attendees: int = 1):
    return client.get(
        "/api/availability",
        params={"date": date, "start": start, "end": end, "attendees": attendees},
    )


def test_availability_uses_effective_opening(client: TestClient) -> None:
    ids = lambda r: [x["id"] for x in r.json()["rooms"]]  # noqa: E731
    # Saturday 2027-03-20: atacama closed, titicaca 09-13 only, others default
    assert ids(avail(client, "2027-03-20", "10:00", "11:00")) == [
        "andes",
        "huascaran",
        "titicaca",
    ]
    assert ids(avail(client, "2027-03-20", "12:00", "14:00")) == ["andes", "huascaran"]
    # closed by exception
    assert "andes" not in ids(avail(client, "2027-03-17", "10:00", "11:00"))
    # query window 06:00-22:00
    assert ids(avail(client, "2027-03-16", "06:00", "07:00")) == []
    assert ids(avail(client, "2027-03-16", "07:00", "08:00")) == ["titicaca"]
    assert avail(client, "2027-03-16", "21:00", "22:00").status_code == 200
    for start, end in [("05:45", "06:30"), ("21:30", "22:15")]:
        assert (
            avail(client, "2027-03-16", start, end).json()["error"]["code"]
            == "outside_opening_hours"
        )


def test_availability_spans_touching_intervals(client: TestClient) -> None:
    response = avail(client, "2027-03-19", "11:00", "14:00")
    assert "titicaca" in [r["id"] for r in response.json()["rooms"]]


def free(client: TestClient, room: str, date: str):
    return client.get(f"/api/rooms/{room}/free-intervals", params={"date": date}).json()[
        "intervals"
    ]


def test_free_intervals_use_effective_opening(client: TestClient) -> None:
    assert free(client, "andes", "2027-03-17") == []
    assert free(client, "atacama", "2027-03-20") == []
    # titicaca Monday 2027-03-15: 07-12 and 13-19 with r-004 14:00-16:00
    assert free(client, "titicaca", "2027-03-15") == [
        iv("07:00", "12:00"),
        iv("13:00", "14:00"),
        iv("16:00", "19:00"),
    ]
    # touching exception intervals merge
    assert free(client, "titicaca", "2027-03-19") == [iv("10:00", "15:00")]
    # booking inside a merged opening splits it
    book(client, "titicaca", "2027-03-19", "11:00", "12:00")
    assert free(client, "titicaca", "2027-03-19") == [iv("10:00", "11:00"), iv("12:00", "15:00")]
