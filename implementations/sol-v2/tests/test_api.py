import json
import shutil
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from backend.main import create_app
from backend.store import ROOT

DATE = "2027-03-15"
ROOM = {"id": "pacifico", "name": "  Pacífico  ", "capacity": 7}
BOOKING = {
    "room_id": "andes",
    "date": DATE,
    "start": "12:00",
    "end": "13:00",
    "title": "  Team meeting  ",
    "attendees": 4,
}
QUERY = {"date": DATE, "start": "09:00", "end": "10:00", "attendees": "4"}


def error(response: Any, status: int, code: str, field: str | None) -> None:
    assert response.status_code == status, response.text
    assert response.headers["content-type"] == "application/json"
    value = response.json()
    assert set(value) == {"error"}
    assert set(value["error"]) == {"code", "message", "field"}
    assert value["error"]["code"] == code
    assert value["error"]["field"] == field
    assert isinstance(value["error"]["message"], str) and value["error"]["message"]


def test_seed_and_exact_resources(client: TestClient) -> None:
    seed = json.loads((ROOT / "fixtures/seed.json").read_text())
    assert client.get("/api/rooms").json() == {
        "rooms": sorted(seed["rooms"], key=lambda r: r["id"])
    }
    for room in seed["rooms"]:
        assert client.get(f"/api/rooms/{room['id']}").json() == room
    for reservation in seed["reservations"]:
        assert client.get(f"/api/reservations/{reservation['id']}").json() == reservation
    expected = sorted(
        (r for r in seed["reservations"] if r["date"] == DATE),
        key=lambda r: (r["room_id"], r["start"], r["id"]),
    )
    assert client.get("/api/reservations", params={"date": DATE}).json() == {
        "reservations": expected
    }
    filtered = client.get("/api/reservations", params={"date": DATE, "room_id": "andes"}).json()[
        "reservations"
    ]
    assert len(filtered) == 3 and any(r["status"] == "cancelled" for r in filtered)


def test_register_trim_duplicate_and_immutability(client: TestClient) -> None:
    response = client.post("/api/rooms", json=ROOM)
    assert response.status_code == 201
    assert response.json() == {**ROOM, "name": "Pacífico"}
    error(client.post("/api/rooms", json=ROOM), 409, "room_exists", "id")
    assert client.delete("/api/rooms/pacifico").status_code == 405
    assert client.put("/api/rooms/pacifico", json=ROOM).status_code == 405
    assert client.get("/api/rooms").json()["rooms"][-2]["id"] == "pacifico"


def test_availability_half_open_capacity_and_cancelled(client: TestClient) -> None:
    response = client.get("/api/availability", params=QUERY)
    assert response.status_code == 200
    assert response.json() == {
        **QUERY,
        "attendees": 4,
        "rooms": [{"id": "titicaca", "name": "Titicaca", "capacity": 12}],
    }
    response = client.get("/api/availability", params={**QUERY, "start": "10:00", "end": "10:30"})
    assert [r["id"] for r in response.json()["rooms"]] == ["andes", "atacama", "titicaca"]
    response = client.get(
        "/api/availability", params={**QUERY, "start": "13:00", "end": "14:00", "attendees": 8}
    )
    assert [r["id"] for r in response.json()["rooms"]] == ["andes", "titicaca"]
    assert client.get("/api/availability", params={**QUERY, "attendees": 201}).json()["rooms"] == []


def test_free_maximal_intervals(client: TestClient) -> None:
    assert client.get("/api/rooms/andes/free-intervals", params={"date": DATE}).json() == {
        "room_id": "andes",
        "date": DATE,
        "intervals": [
            {"start": "08:00", "end": "09:00"},
            {"start": "10:00", "end": "10:30"},
            {"start": "11:30", "end": "20:00"},
        ],
    }
    assert (
        client.get("/api/rooms/huascaran/free-intervals", params={"date": DATE}).json()["intervals"]
        == []
    )
    assert client.get("/api/rooms/andes/free-intervals", params={"date": "2000-01-01"}).json()[
        "intervals"
    ] == [{"start": "08:00", "end": "20:00"}]
    client.post("/api/reservations/r-002/cancel")
    assert client.get("/api/rooms/andes/free-intervals", params={"date": DATE}).json()["intervals"][
        -1
    ] == {"start": "10:00", "end": "20:00"}


def test_booking_conflict_cancel_and_reuse(client: TestClient) -> None:
    response = client.post("/api/reservations", json=BOOKING)
    assert response.status_code == 201
    booked = response.json()
    assert booked == {**BOOKING, "id": booked["id"], "status": "active", "title": "Team meeting"}
    assert client.get(f"/api/reservations/{booked['id']}").json() == booked
    error(client.post("/api/reservations", json=BOOKING), 409, "reservation_conflict", None)
    adjacent = client.post("/api/reservations", json={**BOOKING, "start": "13:00", "end": "13:15"})
    assert adjacent.status_code == 201
    cancelled = client.post(f"/api/reservations/{booked['id']}/cancel", json={})
    assert cancelled.json() == {**booked, "status": "cancelled"}
    assert client.post(f"/api/reservations/{booked['id']}/cancel").json() == cancelled.json()
    replacement = client.post("/api/reservations", json=BOOKING)
    assert replacement.status_code == 201
    assert replacement.json()["id"] not in {booked["id"], adjacent.json()["id"]}


@pytest.mark.parametrize(
    "start,end", [("11:45", "12:15"), ("12:45", "13:15"), ("11:45", "13:15"), ("12:15", "12:45")]
)
def test_all_overlap_shapes(client: TestClient, start: str, end: str) -> None:
    client.post("/api/reservations", json=BOOKING)
    error(
        client.post("/api/reservations", json={**BOOKING, "start": start, "end": end}),
        409,
        "reservation_conflict",
        None,
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", "a"),
        ("id", "a--b"),
        ("id", "-ab"),
        ("id", "ab-"),
        ("id", "AB"),
        ("id", "a" * 33),
        ("id", 12),
        ("id", "a_b"),
        ("name", " "),
        ("name", "x" * 81),
        ("name", None),
        ("capacity", True),
        ("capacity", "4"),
        ("capacity", 2.5),
        ("capacity", 0),
        ("capacity", 201),
        ("surprise", 1),
    ],
)
def test_invalid_rooms(client: TestClient, field: str, value: Any) -> None:
    error(client.post("/api/rooms", json={**ROOM, field: value}), 422, "invalid_request", field)
    assert len(client.get("/api/rooms").json()["rooms"]) == 4


@pytest.mark.parametrize(
    "field,value",
    [
        ("date", "2100-01-01"),
        ("date", "1999-12-31"),
        ("date", "2027-02-29"),
        ("date", "2027-3-15"),
        ("date", "2027-03-15T00:00"),
        ("date", None),
        ("start", "8:00"),
        ("start", "09:01"),
        ("end", "24:00"),
        ("start", "09:00:00"),
        ("end", "12:00"),
        ("end", "11:00"),
        ("title", "  "),
        ("title", "x" * 121),
        ("attendees", True),
        ("attendees", "4"),
        ("attendees", 0),
        ("attendees", 1.5),
        ("room_id", "a--b"),
        ("unknown", "value"),
    ],
)
def test_invalid_bookings(client: TestClient, field: str, value: Any) -> None:
    error(
        client.post("/api/reservations", json={**BOOKING, field: value}),
        422,
        "invalid_request",
        field,
    )


@pytest.mark.parametrize("field", list(BOOKING))
def test_missing_booking_fields(client: TestClient, field: str) -> None:
    error(
        client.post("/api/reservations", json={k: v for k, v in BOOKING.items() if k != field}),
        422,
        "invalid_request",
        field,
    )


@pytest.mark.parametrize("start,end", [("05:45", "06:15"), ("21:45", "22:15"), ("08:00", "12:15")])
def test_opening_hours(client: TestClient, start: str, end: str) -> None:
    for response in [
        client.post("/api/reservations", json={**BOOKING, "start": start, "end": end}),
        client.get("/api/availability", params={**QUERY, "start": start, "end": end}),
    ]:
        error(response, 422, "outside_opening_hours", "end")


def test_validation_precedes_business_rules(client: TestClient) -> None:
    error(
        client.post("/api/reservations", json={**BOOKING, "room_id": "unknown", "title": ""}),
        422,
        "invalid_request",
        "title",
    )
    error(
        client.post("/api/reservations", json={**BOOKING, "start": "07:00", "attendees": "4"}),
        422,
        "invalid_request",
        "attendees",
    )
    error(
        client.post("/api/rooms", json={**ROOM, "id": "andes", "capacity": 0}),
        422,
        "invalid_request",
        "capacity",
    )
    error(client.get("/api/rooms/unknown/free-intervals?date=no"), 422, "invalid_request", "date")
    error(
        client.post("/api/reservations/unknown/cancel", json={"x": 1}), 422, "invalid_request", "x"
    )


def test_capacity_and_unknowns(client: TestClient) -> None:
    error(
        client.post("/api/reservations", json={**BOOKING, "attendees": 9}),
        422,
        "capacity_exceeded",
        "attendees",
    )
    error(
        client.post("/api/reservations", json={**BOOKING, "room_id": "unknown"}),
        404,
        "room_not_found",
        "room_id",
    )
    error(client.get("/api/rooms/unknown"), 404, "room_not_found", None)
    error(client.get(f"/api/rooms/unknown/free-intervals?date={DATE}"), 404, "room_not_found", None)
    error(
        client.get(f"/api/reservations?date={DATE}&room_id=unknown"),
        404,
        "room_not_found",
        "room_id",
    )
    error(client.get("/api/reservations/unknown"), 404, "reservation_not_found", None)
    error(client.post("/api/reservations/unknown/cancel"), 404, "reservation_not_found", None)


@pytest.mark.parametrize(
    "suffix,field",
    [
        ("&x=1", "x"),
        ("&date=2027-03-16", "date"),
        ("&attendees=4", "attendees"),
    ],
)
def test_bad_query_fields(client: TestClient, suffix: str, field: str) -> None:
    error(
        client.get(f"/api/availability?date={DATE}&start=09:00&end=10:00&attendees=4{suffix}"),
        422,
        "invalid_request",
        field,
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("date", ""),
        ("attendees", "1.5"),
        ("attendees", "true"),
        ("attendees", "0"),
        ("attendees", "9" * 5000),
        ("end", "09:00"),
        ("start", "no"),
    ],
)
def test_invalid_query_values(client: TestClient, field: str, value: str) -> None:
    error(
        client.get("/api/availability", params={**QUERY, field: value}),
        422,
        "invalid_request",
        field,
    )


@pytest.mark.parametrize(
    "path,field", [("/api/reservations", "date"), ("/api/rooms/andes/free-intervals", "date")]
)
def test_required_dates(client: TestClient, path: str, field: str) -> None:
    error(client.get(path), 422, "invalid_request", field)


@pytest.mark.parametrize(
    "raw,field",
    [
        ("{", None),
        ("[]", None),
        ("null", None),
        ('{"id":"ab","id":"cd","name":"Test","capacity":2}', "id"),
        ("", None),
        ('{"id": NaN}', "name"),
    ],
)
def test_malformed_bodies(client: TestClient, raw: str, field: str | None) -> None:
    # Missing fields may be reported in any order for the final case.
    response = client.post("/api/rooms", content=raw, headers={"content-type": "application/json"})
    if "NaN" in raw:
        assert response.status_code == 422
    else:
        error(response, 422, "invalid_request", field)


def test_boundaries_and_dates(client: TestClient) -> None:
    for room_id in ["ab", "a-b", "1" * 32]:
        assert client.post("/api/rooms", json={**ROOM, "id": room_id}).status_code == 201
    for date in ["2000-02-29", "2099-12-31"]:
        for start, end in [("08:00", "08:15"), ("16:00", "20:00")]:
            assert (
                client.post(
                    "/api/reservations", json={**BOOKING, "date": date, "start": start, "end": end}
                ).status_code
                == 201
            )


def test_parallel_booking_is_atomic(client: TestClient) -> None:
    with ThreadPoolExecutor(max_workers=6) as pool:
        responses = list(
            pool.map(lambda _: client.post("/api/reservations", json=BOOKING), range(6))
        )
    assert sorted(r.status_code for r in responses) == [201, 409, 409, 409, 409, 409]


def test_persistence_reset_and_read_purity(tmp_path: Path) -> None:
    directory = tmp_path / "data"
    with TestClient(create_app(directory)) as first:
        first.post("/api/rooms", json=ROOM)
        booked = first.post("/api/reservations", json=BOOKING).json()
        first.post("/api/reservations/r-001/cancel")
    db_path = directory / "reservations.sqlite3"
    before = db_path.read_bytes()
    with TestClient(create_app(directory)) as second:
        assert second.get("/api/rooms/pacifico").json()["name"] == "Pacífico"
        assert second.get(f"/api/reservations/{booked['id']}").json() == booked
        assert second.get("/api/reservations/r-001").json()["status"] == "cancelled"
        second.get("/api/availability", params=QUERY)
        second.get(f"/api/rooms/andes/free-intervals?date={DATE}")
        second.get(f"/api/reservations?date={DATE}")
        error(second.post("/api/rooms", json=ROOM), 409, "room_exists", "id")
    assert db_path.read_bytes() == before
    with sqlite3.connect(db_path) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    shutil.rmtree(directory)
    with TestClient(create_app(directory)) as reset:
        assert len(reset.get("/api/rooms").json()["rooms"]) == 4
        assert reset.get("/api/reservations/r-001").json()["status"] == "active"


def test_serves_built_ui_and_json_unknown_endpoint(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert 'id="root"' in response.text
    assert response.headers["content-type"].startswith("text/html")
    error(client.get("/api/unknown"), 404, "not_found", None)


def test_large_attendee_numbers_are_capacity_rules_not_overflow(client: TestClient) -> None:
    huge = 10**100
    assert (
        client.get("/api/availability", params={**QUERY, "attendees": huge}).json()["rooms"] == []
    )
    error(
        client.post("/api/reservations", json={**BOOKING, "attendees": huge}),
        422,
        "capacity_exceeded",
        "attendees",
    )


def test_json_content_type(client: TestClient) -> None:
    error(
        client.post("/api/rooms", content=json.dumps(ROOM), headers={"content-type": "text/plain"}),
        422,
        "invalid_request",
        None,
    )
    assert (
        client.post(
            "/api/rooms",
            content=json.dumps(ROOM),
            headers={"content-type": "application/json; charset=utf-8"},
        ).status_code
        == 201
    )
