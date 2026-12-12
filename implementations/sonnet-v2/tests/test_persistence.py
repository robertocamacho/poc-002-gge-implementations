from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from app import db
from app.main import create_app


def test_seed_loaded_and_data_survives_restart(data_dir: Path) -> None:
    with TestClient(create_app(data_dir, static_dir=None)) as first:
        assert (
            first.post(
                "/api/rooms", json={"id": "nuevo", "name": "Nuevo", "capacity": 3}
            ).status_code
            == 201
        )
        first.post("/api/reservations/r-001/cancel")
    with TestClient(create_app(data_dir, static_dir=None)) as second:
        assert second.get("/api/rooms/nuevo").status_code == 200
        assert second.get("/api/reservations/r-001").json()["status"] == "cancelled"


def test_delete_data_dir_resets(data_dir: Path) -> None:
    with TestClient(create_app(data_dir, static_dir=None)) as first:
        first.post("/api/rooms", json={"id": "nuevo", "name": "Nuevo", "capacity": 3})
    for item in data_dir.iterdir():
        item.unlink()
    data_dir.rmdir()
    with TestClient(create_app(data_dir, static_dir=None)) as second:
        assert second.get("/api/rooms/nuevo").status_code == 404
        assert len(second.get("/api/rooms").json()["rooms"]) == 4


def test_only_database_in_data_dir(data_dir: Path) -> None:
    with TestClient(create_app(data_dir, static_dir=None)):
        pass
    assert [p.name for p in data_dir.iterdir()] == [db.DB_NAME]


def test_reads_do_not_modify_database(data_dir: Path) -> None:
    with TestClient(create_app(data_dir, static_dir=None)) as client:
        before = (data_dir / db.DB_NAME).read_bytes()
        client.get("/api/rooms")
        client.get("/api/reservations?date=2027-03-15")
        client.get("/api/availability?date=2027-03-15&start=09:00&end=10:00&attendees=1")
        client.get("/api/rooms/andes/free-intervals?date=2027-03-15")
        client.get("/api/reservations/r-001")
        assert (data_dir / db.DB_NAME).read_bytes() == before


def test_seed_counter_follows_seed_ids(tmp_path: Path) -> None:
    seed = tmp_path / "seed.json"
    seed.write_text(json.dumps({"rooms": [{"id": "ab", "name": "Ab", "capacity": 2}]}))
    path = db.ensure_database(tmp_path / "d", seed)
    conn = sqlite3.connect(path)
    assert conn.execute("SELECT value FROM counters").fetchone()[0] == 1


def test_env_data_dir(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "envdata"))
    from app.main import app_factory

    with TestClient(app_factory()) as client:
        assert client.get("/api/rooms").status_code == 200
    assert (tmp_path / "envdata" / db.DB_NAME).exists()


def test_static_ui_served(tmp_path: Path, data_dir: Path) -> None:
    static = tmp_path / "dist"
    static.mkdir()
    (static / "index.html").write_text("<h1>hi</h1>")
    with TestClient(create_app(data_dir, static_dir=static)) as client:
        assert "hi" in client.get("/").text
        assert client.get("/api/rooms").status_code == 200
        assert client.get("/api/missing").json()["error"]["code"] == "not_found"


def test_concurrent_bookings_one_wins(data_dir: Path) -> None:
    from concurrent.futures import ThreadPoolExecutor

    app = create_app(data_dir, static_dir=None)
    body = {
        "room_id": "andes",
        "date": "2027-06-01",
        "start": "09:00",
        "end": "10:00",
        "title": "t",
        "attendees": 2,
    }
    with TestClient(app) as client, ThreadPoolExecutor(8) as pool:
        codes = list(
            pool.map(lambda _: client.post("/api/reservations", json=body).status_code, range(8))
        )
    assert sorted(codes) == [201] + [409] * 7


def test_unknown_ui_path_is_json_404(tmp_path: Path, data_dir: Path) -> None:
    static = tmp_path / "dist"
    static.mkdir()
    (static / "index.html").write_text("<h1>hi</h1>")
    with TestClient(create_app(data_dir, static_dir=static)) as client:
        response = client.get("/missing.js")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"
