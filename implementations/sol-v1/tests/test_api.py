import hashlib
import json
import shutil
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from backend.app import ROOT, create_app

DAY = "2027-03-15"
ROOM_FIELDS = {"id", "name", "capacity"}
RESERVATION_FIELDS = {"id", "room_id", "date", "start", "end", "title", "attendees", "status"}
BOOKING = {"room_id": "andes", "date": DAY, "start": "10:00", "end": "10:30", "title": "  New meeting  ", "attendees": 8}
SEARCH = {"date": DAY, "start": "10:00", "end": "10:30", "attendees": 4}


def error(response, status, code, field):
    assert response.status_code == status, response.text
    assert response.headers["content-type"] == "application/json"
    assert set(response.json()) == {"error"}
    value = response.json()["error"]
    assert set(value) == {"code", "message", "field"}
    assert value["code"] == code and value["field"] == field
    assert isinstance(value["message"], str) and value["message"].strip()


def test_seed_and_exact_responses(client):
    seed = json.loads((ROOT / "fixtures/seed.json").read_text())
    rooms = client.get("/api/rooms")
    assert rooms.status_code == 200
    assert rooms.json() == {"rooms": sorted(seed["rooms"], key=lambda r: r["id"])}
    for room in rooms.json()["rooms"]:
        assert set(room) == ROOM_FIELDS
        assert client.get(f'/api/rooms/{room["id"]}').json() == room
    response = client.get("/api/reservations", params={"date": DAY})
    expected = sorted([r for r in seed["reservations"] if r["date"] == DAY], key=lambda r: (r["room_id"], r["start"], r["id"]))
    assert response.json() == {"reservations": expected}
    for row in expected:
        assert set(row) == RESERVATION_FIELDS
        assert client.get(f'/api/reservations/{row["id"]}').json() == row
    assert len(client.get("/api/reservations", params={"date": DAY, "room_id": "andes"}).json()["reservations"]) == 3
    assert client.get("/api/reservations?date=2099-12-31").json() == {"reservations": []}


def test_rooms_registration_and_trim(client):
    room = {"id": "coast-2", "name": "  Coast room  ", "capacity": 200}
    response = client.post("/api/rooms", json=room)
    assert response.status_code == 201
    assert response.json() == {**room, "name": "Coast room"}
    assert client.get("/api/rooms/coast-2").json() == response.json()
    error(client.post("/api/rooms", json=room), 409, "room_exists", "id")
    ids = [r["id"] for r in client.get("/api/rooms").json()["rooms"]]
    assert ids == sorted(ids)
    for identifier in ("a2", "a-b", "9" * 32):
        assert client.post("/api/rooms", json={"id": identifier, "name": "Valid", "capacity": 1}).status_code == 201


@pytest.mark.parametrize("field,value", [
    ("id", "A1"), ("id", "a"), ("id", "a--b"), ("id", "-ab"), ("id", "ab-"),
    ("id", "a_b"), ("id", "a" * 33), ("id", 42), ("name", "  "),
    ("name", "x" * 81), ("name", None), ("capacity", 0), ("capacity", 201),
    ("capacity", 2.0), ("capacity", True), ("capacity", "8"), ("capacity", None),
])
def test_invalid_room_fields(client, field, value):
    error(client.post("/api/rooms", json={"id": "new-room", "name": "New", "capacity": 8, field: value}), 422, "invalid_request", field)


def test_availability_and_free_intervals(client):
    response = client.get("/api/availability", params=SEARCH)
    assert response.status_code == 200
    value = response.json()
    assert set(value) == {"date", "start", "end", "attendees", "rooms"}
    assert {k: v for k, v in value.items() if k != "rooms"} == SEARCH
    assert [r["id"] for r in value["rooms"]] == ["andes", "atacama", "titicaca"]
    assert client.get("/api/availability", params={**SEARCH, "attendees": 21}).json()["rooms"] == []
    assert client.get("/api/availability", params={**SEARCH, "attendees": 10**50}).json()["rooms"] == []
    free = client.get(f"/api/rooms/andes/free-intervals?date={DAY}").json()
    assert free == {"room_id": "andes", "date": DAY, "intervals": [
        {"start": "08:00", "end": "09:00"}, {"start": "10:00", "end": "10:30"}, {"start": "11:30", "end": "20:00"}]}
    assert client.get(f"/api/rooms/huascaran/free-intervals?date={DAY}").json()["intervals"] == []
    assert client.get("/api/rooms/andes/free-intervals?date=2000-01-01").json()["intervals"] == [{"start": "08:00", "end": "20:00"}]


def test_booking_boundaries_capacity_and_cancel(client):
    created = client.post("/api/reservations", json=BOOKING)
    assert created.status_code == 201
    reservation = created.json()
    assert set(reservation) == RESERVATION_FIELDS
    assert reservation["title"] == "New meeting" and reservation["status"] == "active"
    error(client.post("/api/reservations", json=BOOKING), 409, "reservation_conflict", None)
    error(client.post("/api/reservations", json={**BOOKING, "attendees": 9}), 422, "capacity_exceeded", "attendees")
    for payload in ({"room_id": "atacama", "attendees": 4}, {"date": "2027-03-16"}, {"start": "13:00", "end": "14:00"}):
        assert client.post("/api/reservations", json={**BOOKING, **payload}).status_code == 201
    path = f'/api/reservations/{reservation["id"]}/cancel'
    cancelled = client.post(path)
    assert cancelled.status_code == 200 and cancelled.json() == {**reservation, "status": "cancelled"}
    assert client.post(path, json={}).json() == cancelled.json()
    assert client.get(f'/api/reservations/{reservation["id"]}').json() == cancelled.json()
    replacement = client.post("/api/reservations", json=BOOKING)
    assert replacement.status_code == 201 and replacement.json()["id"] != reservation["id"]


@pytest.mark.parametrize("start,end", [("08:00", "08:15"), ("16:00", "20:00"), ("19:45", "20:00")])
def test_allowed_durations(client, start, end):
    assert client.post("/api/reservations", json={**BOOKING, "date": "2000-02-29", "start": start, "end": end}).status_code == 201


@pytest.mark.parametrize("start,end", [("05:45", "06:15"), ("21:45", "22:15"), ("08:00", "12:15")])
def test_opening_and_duration(client, start, end):
    for response in (client.get("/api/availability", params={**SEARCH, "start": start, "end": end}), client.post("/api/reservations", json={**BOOKING, "start": start, "end": end})):
        assert response.json()["error"]["field"] in ("start", "end")
        error(response, 422, "outside_opening_hours", response.json()["error"]["field"])


@pytest.mark.parametrize("field,value", [
    ("date", "1999-12-31"), ("date", "2100-01-01"), ("date", "2027-02-29"),
    ("date", "2027-3-15"), ("date", "2027-03-15T00:00:00"), ("date", None),
    ("start", "8:00"), ("start", "08:05"), ("start", "24:00"), ("end", "10:00:00"),
    ("end", "10:00"), ("end", "09:45"), ("title", "  "), ("title", "x" * 121),
    ("title", False), ("attendees", 0), ("attendees", -1), ("attendees", 1.5),
    ("attendees", True), ("attendees", "2"), ("room_id", None),
])
def test_invalid_reservation_fields(client, field, value):
    error(client.post("/api/reservations", json={**BOOKING, field: value}), 422, "invalid_request", field)


@pytest.mark.parametrize("body_value", [None, [], "text", 1, True])
def test_nonobject_bodies(client, body_value):
    error(client.post("/api/rooms", content=json.dumps(body_value)), 422, "invalid_request", None)


@pytest.mark.parametrize("raw", ["", "{", '{"id": NaN}', '{"id": Infinity}', '\u00ff'])
def test_malformed_bodies(client, raw):
    error(client.post("/api/rooms", content=raw), 422, "invalid_request", None)


def test_exact_body_field_sets(client):
    for endpoint, payload in (("rooms", {"id": "new", "name": "Name", "capacity": 1}), ("reservations", BOOKING)):
        error(client.post(f"/api/{endpoint}", json={**payload, "extra": 1}), 422, "invalid_request", "extra")
        for field in payload:
            error(client.post(f"/api/{endpoint}", json={k: v for k, v in payload.items() if k != field}), 422, "invalid_request", field)
    error(client.post("/api/rooms", content='{"id":"ab","id":"cd","name":"Test","capacity":1}'), 422, "invalid_request", "id")
    error(client.post("/api/reservations/r-001/cancel", json={"status": "cancelled"}), 422, "invalid_request", "status")
    error(client.post("/api/reservations/r-001/cancel", content="null"), 422, "invalid_request", None)


def test_query_validation(client):
    for endpoint, params in (("availability", SEARCH), ("reservations", {"date": DAY}), ("rooms/andes/free-intervals", {"date": DAY})):
        for field in params:
            error(client.get(f"/api/{endpoint}", params={k: v for k, v in params.items() if k != field}), 422, "invalid_request", field)
            error(client.get(f"/api/{endpoint}", params={**params, field: ""}), 422, "invalid_request", field)
            error(client.get(f"/api/{endpoint}", params=[*params.items(), (field, params[field])]), 422, "invalid_request", field)
        error(client.get(f"/api/{endpoint}", params={**params, "extra": "1"}), 422, "invalid_request", "extra")
    for value in ("0", "-1", "true", "1.0", "1e2", " 1"):
        error(client.get("/api/availability", params={**SEARCH, "attendees": value}), 422, "invalid_request", "attendees")
    error(client.get("/api/reservations", params={"date": DAY, "room_id": ""}), 422, "invalid_request", "room_id")
    error(client.get("/api/rooms?extra=1"), 422, "invalid_request", "extra")


def test_unknown_resources(client):
    error(client.get("/api/rooms/unknown"), 404, "room_not_found", None)
    error(client.get(f"/api/rooms/unknown/free-intervals?date={DAY}"), 404, "room_not_found", None)
    error(client.get(f"/api/reservations?date={DAY}&room_id=unknown"), 404, "room_not_found", "room_id")
    error(client.post("/api/reservations", json={**BOOKING, "room_id": "unknown"}), 404, "room_not_found", "room_id")
    error(client.get("/api/reservations/unknown"), 404, "reservation_not_found", None)
    error(client.post("/api/reservations/unknown/cancel"), 404, "reservation_not_found", None)


def test_validation_precedes_domain_errors(client):
    error(client.post("/api/reservations", json={**BOOKING, "start": "07:00", "attendees": False}), 422, "invalid_request", "attendees")
    error(client.get("/api/availability", params={**SEARCH, "end": "21:00", "attendees": "no"}), 422, "invalid_request", "attendees")
    error(client.post("/api/reservations", json={**BOOKING, "room_id": "unknown", "title": ""}), 422, "invalid_request", "title")
    error(client.post("/api/rooms", json={"id": "andes", "name": "Andes", "capacity": 0}), 422, "invalid_request", "capacity")


def test_overlap_cases_and_maximal_free_intervals(client):
    for start, end in (("08:45", "09:15"), ("09:15", "09:45"), ("09:45", "10:15"), ("08:00", "10:00"), ("09:00", "10:00")):
        error(client.post("/api/reservations", json={**BOOKING, "start": start, "end": end}), 409, "reservation_conflict", None)
    client.post("/api/reservations/r-006/cancel")
    client.post("/api/reservations/r-007/cancel")
    assert client.get(f"/api/rooms/huascaran/free-intervals?date={DAY}").json()["intervals"] == [{"start": "08:00", "end": "16:00"}]


def test_concurrent_booking_is_atomic(tmp_path):
    # Separate app instances use separate database connections, like separate server workers.
    with TestClient(create_app(tmp_path)) as a, TestClient(create_app(tmp_path)) as b:
        with ThreadPoolExecutor(max_workers=2) as executor:
            responses = list(executor.map(lambda c: c.post("/api/reservations", json=BOOKING), (a, b)))
        assert sorted(r.status_code for r in responses) == [201, 409]
        rows = a.get(f"/api/reservations?date={DAY}&room_id=andes").json()["reservations"]
        assert len([r for r in rows if r["start"] == "10:00"]) == 1


def test_persistence_reset_and_read_only(tmp_path):
    data_dir = tmp_path / "state"
    with TestClient(create_app(data_dir)) as client:
        created = client.post("/api/reservations", json=BOOKING).json()
        client.post("/api/reservations/r-001/cancel")
        client.post("/api/rooms", json={"id": "new", "name": "New", "capacity": 1})
        path = data_dir / "rooms.sqlite3"
        digest = hashlib.sha256(path.read_bytes()).digest()
        for endpoint in ("rooms", "rooms/andes", f"reservations?date={DAY}", "reservations/r-001", f"rooms/andes/free-intervals?date={DAY}", "availability?date=2027-03-15&start=10:00&end=10:30&attendees=4"):
            assert client.get(f"/api/{endpoint}").status_code == 200
        # Both reads and rejected writes preserve the stored database byte-for-byte.
        client.post("/api/reservations", json=BOOKING)
        client.post("/api/rooms", json={"id": "new", "name": "New", "capacity": 1})
        assert hashlib.sha256(path.read_bytes()).digest() == digest
    with TestClient(create_app(data_dir)) as client:
        assert client.get(f'/api/reservations/{created["id"]}').json() == created
        assert client.get("/api/reservations/r-001").json()["status"] == "cancelled"
        assert client.get("/api/rooms/new").status_code == 200
    shutil.rmtree(data_dir)
    with TestClient(create_app(data_dir)) as client:
        assert len(client.get("/api/rooms").json()["rooms"]) == 4
        assert client.get("/api/reservations/r-001").json()["status"] == "active"
        assert client.get(f'/api/reservations/{created["id"]}').status_code == 404
