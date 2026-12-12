import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from backend.main import create_app
from backend.opening import default_weekly
from backend.store import ROOT
from backend.validation import WEEKDAYS
from tests.test_api import BOOKING, DATE, QUERY, error

SCHEDULE = "/api/rooms/andes/schedule"
EXCEPTIONS = "/api/rooms/andes/exceptions"
PATCH = "/api/reservations/r-001"


def test_seed_schedules_exceptions_and_new_room_defaults(client: TestClient) -> None:
    seed = json.loads((ROOT / "fixtures/seed.json").read_text())
    for room in seed["rooms"]:
        room_id = room["id"]
        assert client.get(f"/api/rooms/{room_id}/schedule").json() == {
            "room_id": room_id,
            "weekly": seed["schedules"].get(room_id, default_weekly()),
        }
        assert client.get(f"/api/rooms/{room_id}/exceptions").json() == {
            "room_id": room_id,
            "exceptions": seed["exceptions"].get(room_id, []),
        }
    client.post("/api/rooms", json={"id": "new-room", "name": "New room", "capacity": 8})
    assert client.get("/api/rooms/new-room/schedule").json()["weekly"] == default_weekly()


@pytest.mark.parametrize(
    "weekly",
    [
        None,
        [],
        {},
        {**default_weekly(), "holiday": []},
        {day: [] for day in WEEKDAYS if day != "sunday"},
    ],
)
def test_invalid_weekday_sets(client: TestClient, weekly: Any) -> None:
    error(client.put(SCHEDULE, json={"weekly": weekly}), 422, "invalid_request", "weekly")


BAD_INTERVALS: list[Any] = [
    None,
    {},
    "08:00-09:00",
    [None],
    [{"start": "08:00"}],
    [{"start": "08:00", "end": "09:00", "extra": 1}],
    [{"start": 8, "end": "09:00"}],
    [{"start": "08:01", "end": "09:00"}],
    [{"start": "8:00", "end": "09:00"}],
    [{"start": "09:00", "end": "08:00"}],
    [{"start": "09:00", "end": "09:00"}],
    [{"start": "05:45", "end": "08:00"}],
    [{"start": "21:00", "end": "22:15"}],
    [{"start": "10:00", "end": "11:00"}, {"start": "08:00", "end": "09:00"}],
    [{"start": "08:00", "end": "10:00"}, {"start": "09:45", "end": "11:00"}],
]


@pytest.mark.parametrize("intervals", BAD_INTERVALS)
@pytest.mark.parametrize("target", ["weekly", "intervals"])
def test_invalid_openings(client: TestClient, intervals: Any, target: str) -> None:
    before = client.get(SCHEDULE).json()
    if target == "weekly":
        response = client.put(SCHEDULE, json={"weekly": {**default_weekly(), "monday": intervals}})
    else:
        response = client.put(f"{EXCEPTIONS}/2027-03-20", json={"intervals": intervals})
    error(response, 422, "invalid_request", target)
    assert client.get(SCHEDULE).json() == before


def test_nested_duplicate_fields(client: TestClient) -> None:
    for path, body, field in [
        (SCHEDULE, '{"weekly":{"monday":[],"monday":[]}}', "weekly"),
        (
            f"{EXCEPTIONS}/{DATE}",
            '{"intervals":[{"start":"08:00","start":"09:00","end":"10:00"}]}',
            "intervals",
        ),
    ]:
        error(
            client.put(path, content=body, headers={"content-type": "application/json"}),
            422,
            "invalid_request",
            field,
        )


def test_touching_openings_and_full_window(client: TestClient) -> None:
    weekly = {
        day: [{"start": "06:00", "end": "10:00"}, {"start": "10:00", "end": "22:00"}]
        for day in WEEKDAYS
    }
    assert client.put(SCHEDULE, json={"weekly": weekly}).json() == {
        "room_id": "andes",
        "weekly": weekly,
    }
    assert (
        client.get(SCHEDULE).json()["weekly"] == weekly
    )  # Preserve touching intervals on the wire.
    assert client.get("/api/rooms/andes/free-intervals?date=2027-03-20").json()["intervals"] == [
        {"start": "06:00", "end": "22:00"}
    ]
    for start, end in [("06:00", "06:15"), ("09:00", "11:00"), ("21:45", "22:00")]:
        response = client.post(
            "/api/reservations", json={**BOOKING, "date": "2027-03-20", "start": start, "end": end}
        )
        assert response.status_code == 201


def test_effective_availability_and_free_intervals(client: TestClient) -> None:
    def available(date: str, start: str, end: str) -> list[str]:
        response = client.get(
            "/api/availability", params={**QUERY, "date": date, "start": start, "end": end}
        )
        assert response.status_code == 200
        return [room["id"] for room in response.json()["rooms"]]

    assert available(DATE, "07:00", "08:00") == ["titicaca"]
    assert available(DATE, "12:00", "13:00") == ["andes", "atacama"]
    assert available("2027-03-20", "09:00", "10:00") == ["andes", "huascaran", "titicaca"]
    assert "andes" not in available("2027-03-17", "09:00", "10:00")
    assert "titicaca" in available("2027-03-19", "11:00", "14:00")
    assert client.get("/api/rooms/andes/free-intervals?date=2027-03-17").json()["intervals"] == []
    assert client.get("/api/rooms/atacama/free-intervals?date=2027-03-20").json()["intervals"] == []
    assert client.get("/api/rooms/titicaca/free-intervals?date=2027-03-19").json()["intervals"] == [
        {"start": "10:00", "end": "15:00"}
    ]
    assert client.get(f"/api/rooms/titicaca/free-intervals?date={DATE}").json()["intervals"] == [
        {"start": "07:00", "end": "12:00"},
        {"start": "13:00", "end": "14:00"},
        {"start": "16:00", "end": "19:00"},
    ]


@pytest.mark.parametrize(
    "room_id,date,start,end",
    [
        ("andes", DATE, "07:45", "08:15"),
        ("andes", DATE, "19:45", "20:15"),
        ("atacama", "2027-03-20", "09:00", "10:00"),
        ("titicaca", DATE, "11:45", "13:15"),
        ("andes", "2027-03-17", "09:00", "10:00"),
    ],
)
def test_booking_requires_continuous_effective_opening(
    client: TestClient, room_id: str, date: str, start: str, end: str
) -> None:
    error(
        client.post(
            "/api/reservations",
            json={**BOOKING, "room_id": room_id, "date": date, "start": start, "end": end},
        ),
        422,
        "outside_opening_hours",
        "end",
    )


def test_exception_crud_sorted_and_restore_weekly(client: TestClient) -> None:
    for date, intervals in [
        ("2027-03-21", []),
        ("2027-03-16", [{"start": "06:00", "end": "22:00"}]),
    ]:
        assert client.put(f"{EXCEPTIONS}/{date}", json={"intervals": intervals}).json() == {
            "date": date,
            "intervals": intervals,
        }
    items = client.get(EXCEPTIONS).json()["exceptions"]
    assert [item["date"] for item in items] == ["2027-03-16", "2027-03-17", "2027-03-21"]
    assert (
        client.put(
            f"{EXCEPTIONS}/2027-03-21", json={"intervals": [{"start": "09:00", "end": "10:00"}]}
        ).status_code
        == 200
    )
    response = client.delete(f"{EXCEPTIONS}/2027-03-17")
    assert response.status_code == 204 and response.content == b""
    assert client.get("/api/rooms/andes/free-intervals?date=2027-03-17").json()["intervals"] == [
        {"start": "08:00", "end": "20:00"}
    ]
    error(client.delete(f"{EXCEPTIONS}/2027-03-17"), 404, "exception_not_found", None)


def test_opening_conflicts_rollback_and_ignore_cancelled(client: TestClient) -> None:
    weekly = {**default_weekly(), "monday": []}
    before = client.get(SCHEDULE).json()
    error(client.put(SCHEDULE, json={"weekly": weekly}), 409, "opening_conflict", None)
    assert client.get(SCHEDULE).json() == before
    before_exceptions = client.get(EXCEPTIONS).json()
    error(client.put(f"{EXCEPTIONS}/{DATE}", json={"intervals": []}), 409, "opening_conflict", None)
    assert client.get(EXCEPTIONS).json() == before_exceptions
    client.post("/api/reservations/r-001/cancel")
    client.post("/api/reservations/r-002/cancel")
    assert client.put(SCHEDULE, json={"weekly": weekly}).status_code == 200
    assert client.put(f"{EXCEPTIONS}/{DATE}", json={"intervals": []}).status_code == 200


def test_weekly_changes_use_exceptions_and_delete_is_guarded(client: TestClient) -> None:
    assert (
        client.put(
            f"{EXCEPTIONS}/{DATE}", json={"intervals": [{"start": "08:00", "end": "12:00"}]}
        ).status_code
        == 200
    )
    assert client.put(SCHEDULE, json={"weekly": {day: [] for day in WEEKDAYS}}).status_code == 200
    before = client.get(EXCEPTIONS).json()
    error(client.delete(f"{EXCEPTIONS}/{DATE}"), 409, "opening_conflict", None)
    assert client.get(EXCEPTIONS).json() == before
    error(client.put(f"{EXCEPTIONS}/{DATE}", json={"intervals": []}), 409, "opening_conflict", None)
    assert client.get(EXCEPTIONS).json() == before


@pytest.mark.parametrize("date", ["2027-02-29", "1999-12-31", "2100-01-01", "no", "2027-3-01"])
def test_exception_date_validation(client: TestClient, date: str) -> None:
    for response in [
        client.put(f"{EXCEPTIONS}/{date}", json={"intervals": []}),
        client.delete(f"{EXCEPTIONS}/{date}"),
    ]:
        error(response, 422, "invalid_request", "date")


def test_new_endpoint_unknowns_and_exact_fields(client: TestClient) -> None:
    for response in [
        client.get("/api/rooms/unknown/schedule"),
        client.put("/api/rooms/unknown/schedule", json={"weekly": default_weekly()}),
        client.get("/api/rooms/unknown/exceptions"),
        client.put(f"/api/rooms/unknown/exceptions/{DATE}", json={"intervals": []}),
        client.delete(f"/api/rooms/unknown/exceptions/{DATE}"),
    ]:
        error(response, 404, "room_not_found", None)
    error(
        client.patch("/api/reservations/unknown", json={"attendees": 2}),
        404,
        "reservation_not_found",
        None,
    )
    error(client.put(SCHEDULE, json={}), 422, "invalid_request", "weekly")
    error(
        client.put(SCHEDULE, json={"weekly": default_weekly(), "extra": 1}),
        422,
        "invalid_request",
        "extra",
    )
    error(client.put(f"{EXCEPTIONS}/{DATE}", json={}), 422, "invalid_request", "intervals")
    error(
        client.put(f"{EXCEPTIONS}/{DATE}", json={"intervals": [], "extra": 1}),
        422,
        "invalid_request",
        "extra",
    )
    error(
        client.request("DELETE", f"{EXCEPTIONS}/2027-03-17", json={"extra": 1}),
        422,
        "invalid_request",
        "extra",
    )
    assert client.get(EXCEPTIONS).json()["exceptions"] == [{"date": "2027-03-17", "intervals": []}]
    for path in [SCHEDULE, EXCEPTIONS]:
        error(client.get(f"{path}?x=1"), 422, "invalid_request", "x")


def test_reschedule_partial_self_overlap_and_move(client: TestClient) -> None:
    original = client.get(PATCH).json()
    assert client.patch(PATCH, json={"start": "09:15", "end": "10:15"}).json() == {
        **original,
        "start": "09:15",
        "end": "10:15",
    }
    changes = {
        "room_id": "titicaca",
        "date": "2027-03-19",
        "start": "11:00",
        "end": "14:00",
        "attendees": 12,
    }
    response = client.patch(PATCH, json=changes)
    assert response.status_code == 200
    assert response.json() == {**original, **changes}
    assert client.get(PATCH).json() == response.json()
    # The previous slot is released and the new slot blocks availability.
    assert (
        client.post(
            "/api/reservations", json={**BOOKING, "start": "09:00", "end": "10:00"}
        ).status_code
        == 201
    )
    assert "titicaca" not in [
        r["id"]
        for r in client.get(
            "/api/availability",
            params={**QUERY, "date": "2027-03-19", "start": "11:00", "end": "14:00"},
        ).json()["rooms"]
    ]


@pytest.mark.parametrize(
    "changes,status,code,field",
    [
        ({}, 422, "invalid_request", None),
        ({"title": "Change"}, 422, "invalid_request", "title"),
        ({"status": "cancelled"}, 422, "invalid_request", "status"),
        ({"id": "other"}, 422, "invalid_request", "id"),
        ({"date": "2027-02-30"}, 422, "invalid_request", "date"),
        ({"start": "09:01"}, 422, "invalid_request", "start"),
        ({"end": "09:00"}, 422, "invalid_request", "end"),
        ({"attendees": True}, 422, "invalid_request", "attendees"),
        ({"attendees": 9}, 422, "capacity_exceeded", "attendees"),
        ({"room_id": "unknown"}, 404, "room_not_found", "room_id"),
        ({"start": "10:30", "end": "11:30"}, 409, "reservation_conflict", None),
        ({"date": "2027-03-17"}, 422, "outside_opening_hours", "end"),
        ({"start": "06:00", "end": "06:30"}, 422, "outside_opening_hours", "end"),
        ({"start": "08:00", "end": "12:15"}, 422, "outside_opening_hours", "end"),
    ],
)
def test_reschedule_rejections_are_atomic(
    client: TestClient, changes: dict[str, Any], status: int, code: str, field: str | None
) -> None:
    original = client.get(PATCH).json()
    error(client.patch(PATCH, json=changes), status, code, field)
    assert client.get(PATCH).json() == original


def test_cancelled_and_request_validation_priority(client: TestClient) -> None:
    client.post(f"{PATCH}/cancel")
    error(client.patch(PATCH, json={"attendees": 2}), 409, "reservation_cancelled", None)
    error(client.patch(PATCH, json={"attendees": 0}), 422, "invalid_request", "attendees")
    error(client.patch(PATCH, json={"end": "08:00"}), 422, "invalid_request", "end")
    error(
        client.put("/api/rooms/unknown/schedule", json={"weekly": {}}),
        422,
        "invalid_request",
        "weekly",
    )
    error(
        client.patch("/api/reservations/unknown", json={"date": "bad"}),
        422,
        "invalid_request",
        "date",
    )


def test_schedule_exception_reschedule_persistence_and_read_purity(tmp_path: Path) -> None:
    weekly = {**default_weekly(), "sunday": []}
    with TestClient(create_app(tmp_path)) as client:
        client.put(SCHEDULE, json={"weekly": weekly})
        client.put(f"{EXCEPTIONS}/2027-03-18", json={"intervals": []})
        moved = client.patch(PATCH, json={"date": "2027-03-16"}).json()
    database = tmp_path / "reservations.sqlite3"
    before = database.read_bytes()
    with TestClient(create_app(tmp_path)) as client:
        assert client.get(SCHEDULE).json()["weekly"] == weekly
        assert client.get(EXCEPTIONS).json()["exceptions"][-1] == {
            "date": "2027-03-18",
            "intervals": [],
        }
        assert client.get(PATCH).json() == moved
        client.get("/api/availability", params=QUERY)
        client.get(f"/api/rooms/andes/free-intervals?date={DATE}")
        error(
            client.put(f"{EXCEPTIONS}/2027-03-16", json={"intervals": []}),
            409,
            "opening_conflict",
            None,
        )
    assert database.read_bytes() == before


def test_concurrent_opening_change_and_booking_are_serialized(client: TestClient) -> None:
    date = "2027-03-22"
    with ThreadPoolExecutor(max_workers=2) as pool:
        booking = pool.submit(client.post, "/api/reservations", json={**BOOKING, "date": date})
        closing = pool.submit(client.put, f"{EXCEPTIONS}/{date}", json={"intervals": []})
        booked, closed = booking.result(), closing.result()
    assert (booked.status_code, closed.status_code) in [(201, 409), (422, 200)]


def test_concurrent_reschedules_cannot_double_book(client: TestClient) -> None:
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(
            pool.map(
                lambda identifier: client.patch(
                    f"/api/reservations/{identifier}", json={"start": "12:00", "end": "13:00"}
                ),
                ["r-001", "r-002"],
            )
        )
    assert sorted(response.status_code for response in responses) == [200, 409]


def test_free_intervals_subtract_bookings_across_split_opening(client: TestClient) -> None:
    response = client.post(
        "/api/reservations",
        json={**BOOKING, "room_id": "titicaca", "start": "10:00", "end": "11:00"},
    )
    assert response.status_code == 201
    assert client.get(f"/api/rooms/titicaca/free-intervals?date={DATE}").json()["intervals"] == [
        {"start": "07:00", "end": "10:00"},
        {"start": "11:00", "end": "12:00"},
        {"start": "13:00", "end": "14:00"},
        {"start": "16:00", "end": "19:00"},
    ]
    client.post(f"/api/reservations/{response.json()['id']}/cancel")
    assert client.get(f"/api/rooms/titicaca/free-intervals?date={DATE}").json()["intervals"][0] == {
        "start": "07:00",
        "end": "12:00",
    }


@pytest.mark.parametrize(
    "raw,field",
    [
        ('{"weekly":{},"extra":1,"extra":2}', "extra"),
        ('{"weekly":{"monday":[],"monday":[]}', None),
        ('{"weekly":NaN}', None),
    ],
)
def test_schedule_body_errors_keep_correct_field(
    client: TestClient, raw: str, field: str | None
) -> None:
    error(
        client.put(SCHEDULE, content=raw, headers={"content-type": "application/json"}),
        422,
        "invalid_request",
        field,
    )
