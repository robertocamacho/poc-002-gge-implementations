"""SQLite persistence."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE rooms (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    capacity INTEGER NOT NULL
);
CREATE TABLE reservations (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT NOT NULL UNIQUE,
    room_id TEXT NOT NULL REFERENCES rooms(id),
    date TEXT NOT NULL,
    start TEXT NOT NULL,
    end TEXT NOT NULL,
    title TEXT NOT NULL,
    attendees INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'cancelled'))
);
CREATE TABLE schedules (
    room_id TEXT PRIMARY KEY REFERENCES rooms(id),
    weekly TEXT NOT NULL
);
CREATE TABLE exceptions (
    room_id TEXT NOT NULL REFERENCES rooms(id),
    date TEXT NOT NULL,
    intervals TEXT NOT NULL,
    PRIMARY KEY (room_id, date)
);
CREATE INDEX idx_res_room_date ON reservations(room_id, date);
CREATE INDEX idx_res_date ON reservations(date);
"""


def _connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=30, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _build_from_seed(target: Path, seed_path: Path) -> None:
    seed = json.loads(seed_path.read_text(encoding="utf-8"))
    conn = _connect(target)
    try:
        conn.executescript(SCHEMA)
        conn.execute("BEGIN")
        for r in seed["rooms"]:
            conn.execute("INSERT INTO rooms VALUES (?,?,?)", (r["id"], r["name"], r["capacity"]))
        for r in seed["reservations"]:
            conn.execute(
                "INSERT INTO reservations (id, room_id, date, start, end, title, attendees, status)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (r["id"], r["room_id"], r["date"], r["start"], r["end"], r["title"],
                 r["attendees"], r["status"]),
            )
        for room_id, weekly in seed.get("schedules", {}).items():
            conn.execute("INSERT INTO schedules VALUES (?,?)", (room_id, json.dumps(weekly)))
        for room_id, items in seed.get("exceptions", {}).items():
            for ex in items:
                conn.execute("INSERT INTO exceptions VALUES (?,?,?)",
                             (room_id, ex["date"], json.dumps(ex["intervals"])))
        conn.execute("COMMIT")
    finally:
        conn.close()


class Database:
    def __init__(self, data_dir: Path, seed_path: Path):
        data_dir.mkdir(parents=True, exist_ok=True)
        self.path = data_dir / "meeting-rooms.sqlite3"
        if not self.path.exists():
            tmp = data_dir / f".init-{os.getpid()}.tmp"
            tmp.unlink(missing_ok=True)
            _build_from_seed(tmp, seed_path)
            os.replace(tmp, self.path)  # atomic: never a half-initialised database
        self._lock = threading.Lock()
        self._conn = _connect(self.path)

    # -- helpers -------------------------------------------------------
    def query(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql, params).fetchall()]

    def one(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def transaction(self):
        return _Tx(self)


class _Tx:
    """Write transaction: holds the process lock and a SQLite write lock."""

    def __init__(self, db: Database):
        self.db = db

    def __enter__(self) -> sqlite3.Connection:
        self.db._lock.acquire()
        try:
            self.db._conn.execute("BEGIN IMMEDIATE")
        except BaseException:
            self.db._lock.release()
            raise
        return self.db._conn

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            self.db._conn.execute("ROLLBACK" if exc_type else "COMMIT")
        finally:
            self.db._lock.release()
