"""T2: durable state, atomic rejection, repetition and concurrent writes."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from fastapi.testclient import TestClient

from app.api import ROOT, create_app
from app.domain import Booking, Rejection
from app.store import Store
from scripts.generate_contract import TARGET, generate


def test_restart_preserves_registered_rooms_and_cancellations(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path)) as first:
        first.post("/api/rooms", json={"id": "durable", "name": "Durable", "capacity": 1})
        booking = first.post(
            "/api/reservations",
            json={
                "room_id": "durable",
                "date": "2099-12-31",
                "start": "19:45",
                "end": "20:00",
                "title": "Survives restart",
                "attendees": 1,
            },
        ).json()
        first.post(f"/api/reservations/{booking['id']}/cancel")
    with TestClient(create_app(tmp_path)) as second:
        assert second.get("/api/rooms/durable").json() == {
            "id": "durable",
            "name": "Durable",
            "capacity": 1,
        }
        assert second.get(f"/api/reservations/{booking['id']}").json() == {
            **booking,
            "status": "cancelled",
        }
        replacement = second.post(
            "/api/reservations",
            json={
                "room_id": "durable",
                "date": "2099-12-31",
                "start": "19:45",
                "end": "20:00",
                "title": "New identity",
                "attendees": 1,
            },
        ).json()
        assert replacement["id"] != booking["id"]


def test_separate_empty_data_directory_resets_to_seed(tmp_path: Path) -> None:
    first = Store(tmp_path / "first", ROOT / "fixtures/seed.json")
    first.cancel("r-001")
    reset = Store(tmp_path / "reset", ROOT / "fixtures/seed.json")
    assert reset.reservation("r-001").status == "active"
    assert len(reset.rooms()) == 4


def test_reads_and_repeated_cancellation_do_not_change_database(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path)) as client:
        path = tmp_path / "reservations.sqlite3"
        before = path.read_bytes()
        client.get("/api/rooms")
        client.get("/api/rooms/andes")
        client.get("/api/availability?date=2027-03-15&start=08:00&end=09:00&attendees=1")
        client.get("/api/rooms/andes/free-intervals?date=2027-03-15")
        client.get("/api/reservations?date=2027-03-15")
        client.get("/api/reservations/r-001")
        client.post("/api/reservations/r-005/cancel")
        assert path.read_bytes() == before


def test_concurrent_booking_has_one_winner_and_one_conflict(tmp_path: Path) -> None:
    store = Store(tmp_path, ROOT / "fixtures/seed.json")
    booking = Booking(
        room_id="andes",
        date="2027-03-15",
        start="08:00",
        end="09:00",
        title="Concurrent",
        attendees=1,
    )
    barrier = Barrier(2)

    def attempt() -> str:
        barrier.wait(timeout=5)
        try:
            store.book(booking)
            return "created"
        except Rejection as rejection:
            return rejection.code.value

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(attempt)
        second = pool.submit(attempt)
        results = sorted([first.result(), second.result()])
    assert results == ["created", "reservation_conflict"]
    assert len(store.reservations("2027-03-15", "andes")) == 4


def test_repeated_booking_request_cannot_duplicate_reservation(client: TestClient) -> None:
    booking = {
        "room_id": "andes",
        "date": "2027-03-15",
        "start": "08:00",
        "end": "08:15",
        "title": "Once",
        "attendees": 1,
    }
    assert client.post("/api/reservations", json=booking).status_code == 201
    assert client.post("/api/reservations", json=booking).status_code == 409
    assert (
        len(client.get("/api/reservations?date=2027-03-15&room_id=andes").json()["reservations"])
        == 4
    )


def test_storage_failure_is_safe_json_and_page_recovers(client: TestClient, tmp_path: Path) -> None:
    with sqlite3.connect(tmp_path / "reservations.sqlite3") as db:
        db.execute("ALTER TABLE reservations RENAME TO unavailable")
    response = client.get("/api/reservations?date=2027-03-15")
    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "storage_unavailable",
            "message": "Storage is unavailable. Please try again.",
            "field": None,
        }
    }
    assert client.get("/api/rooms").status_code == 200
    with sqlite3.connect(tmp_path / "reservations.sqlite3") as db:
        db.execute("ALTER TABLE unavailable RENAME TO reservations")
    assert client.get("/api/reservations?date=2027-03-15").status_code == 200


def test_browser_contract_matches_server_schema() -> None:
    assert TARGET.read_text() == generate()
