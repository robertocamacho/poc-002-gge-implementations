import hashlib
import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app import SEED_FILE, create_app
from backend.store import DATABASE_NAME
from tests.conftest import booking


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_first_start_loads_the_seed_data(client: TestClient):
    seed = json.loads(SEED_FILE.read_text(encoding="utf-8"))

    rooms = client.get("/api/rooms").json()["rooms"]
    reservations = client.get("/api/reservations", params={"date": "2027-03-15"}).json()

    assert rooms == sorted(seed["rooms"], key=lambda room: room["id"])
    assert len(reservations["reservations"]) == 8
    assert client.get("/api/reservations/r-009").json()["date"] == "2027-03-16"


def test_data_survives_a_restart(data_dir: Path):
    with TestClient(create_app(data_dir)) as first:
        first.post("/api/rooms", json={"id": "extra", "name": "Extra", "capacity": 5})
        first.post("/api/reservations", json=booking(room_id="extra", attendees=2))
        first.post("/api/reservations/r-001/cancel")

    with TestClient(create_app(data_dir)) as second:
        assert second.get("/api/rooms/extra").status_code == 200
        assert second.get("/api/reservations/r-010").json()["room_id"] == "extra"
        assert second.get("/api/reservations/r-001").json()["status"] == "cancelled"
        assert (
            second.post(
                "/api/reservations",
                json=booking(room_id="extra", start="11:00", end="12:00", attendees=2),
            ).json()["id"]
            == "r-011"
        )


def test_deleting_the_data_directory_resets_to_the_seed(data_dir: Path):
    with TestClient(create_app(data_dir)) as first:
        first.post("/api/reservations/r-001/cancel")
    (data_dir / DATABASE_NAME).unlink()

    with TestClient(create_app(data_dir)) as second:
        assert second.get("/api/reservations/r-001").json()["status"] == "active"


def test_existing_database_is_not_reseeded(data_dir: Path):
    with TestClient(create_app(data_dir)) as first:
        first.post("/api/rooms", json={"id": "extra", "name": "Extra", "capacity": 5})

    with TestClient(create_app(data_dir)) as second:
        assert len(second.get("/api/rooms").json()["rooms"]) == 5


def test_all_mutable_data_lives_under_the_data_directory(data_dir: Path):
    with TestClient(create_app(data_dir)) as client:
        client.post("/api/reservations", json=booking())

    assert sorted(path.name for path in data_dir.iterdir()) == [DATABASE_NAME]


def test_reads_leave_the_database_file_byte_identical(client: TestClient, data_dir: Path):
    before = digest(data_dir / DATABASE_NAME)

    client.get("/api/rooms")
    client.get("/api/rooms/andes")
    client.get(
        "/api/availability",
        params={"date": "2027-03-15", "start": "09:00", "end": "10:00", "attendees": 2},
    )
    client.get("/api/rooms/andes/free-intervals", params={"date": "2027-03-15"})
    client.get("/api/reservations", params={"date": "2027-03-15"})
    client.get("/api/reservations/r-001")
    client.get("/api/rooms/andes/schedule")
    client.get("/api/rooms/titicaca/exceptions")

    assert digest(data_dir / DATABASE_NAME) == before


def test_rejected_writes_leave_the_database_file_byte_identical(client: TestClient, data_dir: Path):
    before = digest(data_dir / DATABASE_NAME)

    client.post("/api/rooms", json={"id": "andes", "name": "Dup", "capacity": 3})
    client.post("/api/reservations", json=booking(date="2027-03-15", start="09:30", end="10:30"))
    client.post("/api/reservations", json=booking(attendees=99))
    client.post("/api/reservations/r-404/cancel")
    client.patch("/api/reservations/r-001", json={"start": "10:00", "end": "11:00"})
    client.patch("/api/reservations/r-005", json={"attendees": 2})
    closed_week: dict[str, list[object]] = {
        day: []
        for day in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
    }
    client.put("/api/rooms/andes/schedule", json={"weekly": closed_week})
    client.put("/api/rooms/andes/exceptions/2027-03-15", json={"intervals": []})
    client.put("/api/rooms/andes/exceptions/2027-03-15", json={"intervals": [1]})
    client.delete("/api/rooms/andes/exceptions/2027-03-18")

    assert digest(data_dir / DATABASE_NAME) == before


def test_seed_file_is_loaded_without_modification(data_dir: Path):
    before = digest(SEED_FILE)

    with TestClient(create_app(data_dir)) as client:
        client.post("/api/reservations", json=booking())

    assert digest(SEED_FILE) == before


def test_database_rejects_overlapping_state_never_created_by_the_api(
    client: TestClient, data_dir: Path
):
    client.post("/api/reservations", json=booking())
    client.post("/api/reservations", json=booking(start="09:30", end="10:30"))

    with sqlite3.connect(data_dir / DATABASE_NAME) as db:
        rows = db.execute(
            "SELECT start_time, end_time FROM reservations WHERE date = '2027-04-01' AND status = 'active'"
        ).fetchall()

    assert rows == [("09:00", "10:00")]


def test_interrupted_seeding_does_not_leave_a_usable_partial_database(data_dir: Path):
    data_dir.mkdir()
    (data_dir / f"{DATABASE_NAME}.building").write_bytes(b"garbage from a crashed start")

    with TestClient(create_app(data_dir)) as client:
        assert len(client.get("/api/rooms").json()["rooms"]) == 4


def test_data_directory_defaults_to_the_environment_variable(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("DATA_DIR", str(data_dir))

    with TestClient(create_app()) as client:
        client.post("/api/reservations/r-001/cancel")

    assert (data_dir / DATABASE_NAME).is_file()


def test_schedules_and_exceptions_survive_a_restart(data_dir: Path):
    interval = [{"start": "09:00", "end": "11:00"}]
    with TestClient(create_app(data_dir)) as first:
        first.put("/api/rooms/andes/exceptions/2027-06-01", json={"intervals": interval})
        first.delete("/api/rooms/titicaca/exceptions/2027-03-19")
        first.patch("/api/reservations/r-001", json={"start": "09:15", "end": "10:15"})

    with TestClient(create_app(data_dir)) as second:
        assert second.get("/api/rooms/andes/exceptions").json()["exceptions"][-1] == {
            "date": "2027-06-01",
            "intervals": interval,
        }
        assert second.get("/api/rooms/titicaca/exceptions").json()["exceptions"] == []
        assert second.get("/api/reservations/r-001").json()["start"] == "09:15"
        assert second.get("/api/rooms/atacama/schedule").json()["weekly"]["saturday"] == []


def test_seed_schedules_and_exceptions_are_loaded_unchanged(client: TestClient):
    seed = json.loads(SEED_FILE.read_text(encoding="utf-8"))

    for room_id, weekly in seed["schedules"].items():
        assert client.get(f"/api/rooms/{room_id}/schedule").json()["weekly"] == weekly
    for room_id, exceptions in seed["exceptions"].items():
        listed = client.get(f"/api/rooms/{room_id}/exceptions").json()["exceptions"]
        assert listed == sorted(exceptions, key=lambda e: e["date"])
