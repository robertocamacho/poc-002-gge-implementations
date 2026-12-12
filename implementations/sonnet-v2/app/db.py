"""SQLite storage: schema, seeding and connections."""

from __future__ import annotations

import contextlib
import json
import os
import re
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

DB_NAME = "meeting-rooms.sqlite3"

SCHEMA = """
CREATE TABLE rooms (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    capacity INTEGER NOT NULL CHECK (capacity BETWEEN 1 AND 200)
);
CREATE TABLE reservations (
    id TEXT PRIMARY KEY,
    room_id TEXT NOT NULL REFERENCES rooms (id),
    date TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    title TEXT NOT NULL,
    attendees INTEGER NOT NULL CHECK (attendees >= 1),
    status TEXT NOT NULL CHECK (status IN ('active', 'cancelled'))
);
CREATE INDEX reservations_by_date ON reservations (date, room_id, start_time);
CREATE TABLE room_schedules (
    room_id TEXT PRIMARY KEY REFERENCES rooms (id),
    weekly TEXT NOT NULL
);
CREATE TABLE room_exceptions (
    room_id TEXT NOT NULL REFERENCES rooms (id),
    date TEXT NOT NULL,
    intervals TEXT NOT NULL,
    PRIMARY KEY (room_id, date)
);
CREATE TABLE counters (name TEXT PRIMARY KEY, value INTEGER NOT NULL);
"""

_NUMBER_RE = re.compile(r"(\d+)$")


def database_path(data_dir: Path) -> Path:
    return data_dir / DB_NAME


def connect(path: Path) -> sqlite3.Connection:
    """Open a connection in autocommit mode; callers manage transactions explicitly."""
    conn = sqlite3.connect(path, timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextlib.contextmanager
def write_transaction(path: Path) -> Iterator[sqlite3.Connection]:
    """A connection inside an immediate transaction, committed on success."""
    conn = connect(path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def _next_counter(seed_ids: list[str]) -> int:
    numbers = [int(m.group(1)) for i in seed_ids if (m := _NUMBER_RE.search(i))]
    return max(numbers, default=0) + 1


def _populate(path: Path, seed: dict[str, Any]) -> None:
    conn = connect(path)
    try:
        conn.execute("BEGIN")
        for statement in filter(None, (s.strip() for s in SCHEMA.split(";"))):
            conn.execute(statement)
        conn.executemany(
            "INSERT INTO rooms (id, name, capacity) VALUES (:id, :name, :capacity)",
            seed.get("rooms", []),
        )
        for room_id, weekly in seed.get("schedules", {}).items():
            conn.execute(
                "INSERT INTO room_schedules (room_id, weekly) VALUES (?, ?)",
                (room_id, json.dumps(weekly)),
            )
        for room_id, exceptions in seed.get("exceptions", {}).items():
            conn.executemany(
                "INSERT INTO room_exceptions (room_id, date, intervals) VALUES (?, ?, ?)",
                [(room_id, e["date"], json.dumps(e["intervals"])) for e in exceptions],
            )
        reservations = seed.get("reservations", [])
        conn.executemany(
            "INSERT INTO reservations (id, room_id, date, start_time, end_time, title,"
            " attendees, status) VALUES (:id, :room_id, :date, :start, :end, :title,"
            " :attendees, :status)",
            reservations,
        )
        conn.execute(
            "INSERT INTO counters (name, value) VALUES ('reservation', ?)",
            (_next_counter([str(r["id"]) for r in reservations]),),
        )
        conn.execute("COMMIT")
    finally:
        conn.close()


def ensure_database(data_dir: Path, seed_file: Path) -> Path:
    """Create the database from the seed if the data directory has none."""
    data_dir.mkdir(parents=True, exist_ok=True)
    path = database_path(data_dir)
    if path.exists():
        return path
    seed = json.loads(seed_file.read_text(encoding="utf-8"))
    temp = data_dir / f".{DB_NAME}.{os.getpid()}.tmp"
    temp.unlink(missing_ok=True)
    try:
        _populate(temp, seed)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    return path
