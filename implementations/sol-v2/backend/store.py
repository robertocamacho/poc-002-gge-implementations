"""SQLite storage. Write transactions serialize conflict checks and mutations."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date as calendar_date
from pathlib import Path
from typing import Any
from uuid import uuid4

from backend import opening
from backend import validation as v
from backend.validation import Problem

ROOT = Path(__file__).resolve().parent.parent


class Store:
    def __init__(self, directory: Path):
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / "reservations.sqlite3"
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            initialized = db.execute("SELECT name FROM sqlite_master WHERE name='rooms'").fetchone()
            if initialized:
                return
            db.execute(
                "CREATE TABLE rooms (id TEXT PRIMARY KEY, name TEXT NOT NULL, capacity INTEGER NOT NULL)"
            )
            db.execute("""CREATE TABLE reservations (
                id TEXT PRIMARY KEY, room_id TEXT NOT NULL REFERENCES rooms(id),
                date TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL,
                title TEXT NOT NULL, attendees INTEGER NOT NULL, status TEXT NOT NULL)""")
            db.execute(
                "CREATE INDEX reservation_schedule ON reservations(room_id, date, status, start, end)"
            )
            db.execute("""CREATE TABLE schedules (
                room_id TEXT PRIMARY KEY REFERENCES rooms(id), weekly TEXT NOT NULL)""")
            db.execute("""CREATE TABLE exceptions (
                room_id TEXT NOT NULL REFERENCES rooms(id), date TEXT NOT NULL,
                intervals TEXT NOT NULL, PRIMARY KEY(room_id, date))""")
            seed = json.loads((ROOT / "fixtures/seed.json").read_text())
            db.executemany("INSERT INTO rooms VALUES (:id, :name, :capacity)", seed["rooms"])
            db.executemany(
                "INSERT INTO reservations VALUES (:id, :room_id, :date, :start, :end, :title, :attendees, :status)",
                seed["reservations"],
            )

            db.executemany(
                "INSERT INTO schedules VALUES (?, ?)",
                [
                    (room_id, json.dumps(weekly))
                    for room_id, weekly in seed.get("schedules", {}).items()
                ],
            )
            db.executemany(
                "INSERT INTO exceptions VALUES (?, ?, ?)",
                [
                    (room_id, item["date"], json.dumps(item["intervals"]))
                    for room_id, items in seed.get("exceptions", {}).items()
                    for item in items
                ],
            )

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def room(db: sqlite3.Connection, room_id: str, field: str | None = None) -> dict[str, Any]:
        row = db.execute("SELECT * FROM rooms WHERE id=?", (room_id,)).fetchone()
        if row is None:
            raise Problem(404, "room_not_found", "The room was not found.", field)
        return dict(row)

    @staticmethod
    def reservation(db: sqlite3.Connection, reservation_id: str) -> dict[str, Any]:
        row = db.execute("SELECT * FROM reservations WHERE id=?", (reservation_id,)).fetchone()
        if row is None:
            raise Problem(404, "reservation_not_found", "The reservation was not found.")
        return dict(row)

    def rooms(self) -> list[dict[str, Any]]:
        with self.connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM rooms ORDER BY id")]

    def register(self, data: dict[str, Any]) -> dict[str, Any]:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM rooms WHERE id=?", (data["id"],)).fetchone():
                raise Problem(409, "room_exists", "This room ID is already registered.", "id")
            db.execute("INSERT INTO rooms VALUES (:id, :name, :capacity)", data)
        return data

    def available(self, data: dict[str, Any]) -> list[dict[str, Any]]:
        if data["attendees"] > 200:
            return []
        with self.connect() as db:
            rows = db.execute(
                """SELECT * FROM rooms WHERE capacity >= :attendees AND NOT EXISTS (
                SELECT 1 FROM reservations r WHERE r.room_id=rooms.id AND r.date=:date
                AND r.status='active' AND r.start < :end AND r.end > :start) ORDER BY id""",
                data,
            )
            return [
                dict(row)
                for row in rows
                if opening.contains(
                    self.effective(db, row["id"], data["date"]), data["start"], data["end"]
                )
            ]

    def free(self, room_id: str, date: str) -> list[dict[str, str]]:
        with self.connect() as db:
            self.room(db, room_id)
            rows = db.execute(
                "SELECT start, end FROM reservations WHERE room_id=? AND date=? AND status='active' ORDER BY start",
                (room_id, date),
            )
            return opening.subtract(self.effective(db, room_id, date), [dict(row) for row in rows])

    def reservations(self, date: str, room_id: str | None) -> list[dict[str, Any]]:
        with self.connect() as db:
            if room_id is not None:
                self.room(db, room_id, "room_id")
            rows = db.execute(
                "SELECT * FROM reservations WHERE date=? AND (? IS NULL OR room_id=?) ORDER BY room_id, start, id",
                (date, room_id, room_id),
            )
            return [dict(row) for row in rows]

    def book(self, data: dict[str, Any]) -> dict[str, Any]:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self.check_booking(db, data)
            result = {**data, "id": str(uuid4()), "status": "active"}
            db.execute(
                "INSERT INTO reservations VALUES (:id, :room_id, :date, :start, :end, :title, :attendees, :status)",
                result,
            )
            return result

    def cancel(self, reservation_id: str) -> dict[str, Any]:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            result = self.reservation(db, reservation_id)
            if result["status"] == "active":
                db.execute(
                    "UPDATE reservations SET status='cancelled' WHERE id=?", (reservation_id,)
                )
            return {**result, "status": "cancelled"}

    def check_booking(self, db: sqlite3.Connection, data: dict[str, Any]) -> None:
        v.validate_interval(data)
        v.opening_hours(data)
        room = self.room(db, data["room_id"], "room_id")
        if data["attendees"] > room["capacity"]:
            raise Problem(
                422, "capacity_exceeded", "Attendees exceed this room's capacity.", "attendees"
            )
        if not opening.contains(
            self.effective(db, data["room_id"], data["date"]), data["start"], data["end"]
        ):
            raise Problem(
                422,
                "outside_opening_hours",
                "This room is closed for part or all of that time.",
                "end",
            )
        conflict = db.execute(
            """SELECT 1 FROM reservations WHERE room_id=:room_id AND date=:date
            AND status='active' AND start < :end AND end > :start AND id != :excluded_id""",
            {**data, "excluded_id": data.get("id", "")},
        ).fetchone()
        if conflict:
            raise Problem(
                409, "reservation_conflict", "This room is already booked during that time."
            )

    def reschedule(self, reservation_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            result = {**self.reservation(db, reservation_id), **changes}
            v.validate_interval(result)
            if result["status"] == "cancelled":
                raise Problem(
                    409, "reservation_cancelled", "A cancelled reservation cannot be rescheduled."
                )
            self.check_booking(db, result)
            db.execute(
                """UPDATE reservations SET room_id=:room_id, date=:date, start=:start,
                end=:end, attendees=:attendees WHERE id=:id""",
                result,
            )
            return result

    @staticmethod
    def weekly(db: sqlite3.Connection, room_id: str) -> dict[str, list[dict[str, str]]]:
        row = db.execute("SELECT weekly FROM schedules WHERE room_id=?", (room_id,)).fetchone()
        return json.loads(row["weekly"]) if row else opening.default_weekly()

    def effective(self, db: sqlite3.Connection, room_id: str, date: str) -> list[dict[str, str]]:
        row = db.execute(
            "SELECT intervals FROM exceptions WHERE room_id=? AND date=?", (room_id, date)
        ).fetchone()
        if row:
            return json.loads(row["intervals"])
        day = v.WEEKDAYS[calendar_date.fromisoformat(date).weekday()]
        return self.weekly(db, room_id)[day]

    def schedule(self, room_id: str) -> dict[str, Any]:
        with self.connect() as db:
            self.room(db, room_id)
            return {"room_id": room_id, "weekly": self.weekly(db, room_id)}

    def check_opening_conflicts(
        self, db: sqlite3.Connection, room_id: str, date: str | None = None
    ) -> None:
        rows = db.execute(
            "SELECT date, start, end FROM reservations WHERE room_id=? AND status='active' AND (? IS NULL OR date=?)",
            (room_id, date, date),
        ).fetchall()
        for row in rows:
            if not opening.contains(
                self.effective(db, room_id, row["date"]), row["start"], row["end"]
            ):
                raise Problem(
                    409,
                    "opening_conflict",
                    "These opening hours would exclude an active reservation.",
                )

    def save_schedule(
        self, room_id: str, weekly: dict[str, list[dict[str, str]]]
    ) -> dict[str, Any]:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self.room(db, room_id)
            db.execute(
                "INSERT INTO schedules VALUES (?, ?) ON CONFLICT(room_id) DO UPDATE SET weekly=excluded.weekly",
                (room_id, json.dumps(weekly)),
            )
            self.check_opening_conflicts(db, room_id)
            return {"room_id": room_id, "weekly": weekly}

    def exceptions(self, room_id: str) -> dict[str, Any]:
        with self.connect() as db:
            self.room(db, room_id)
            rows = db.execute(
                "SELECT date, intervals FROM exceptions WHERE room_id=? ORDER BY date", (room_id,)
            )
            return {
                "room_id": room_id,
                "exceptions": [
                    {"date": row["date"], "intervals": json.loads(row["intervals"])} for row in rows
                ],
            }

    def save_exception(
        self, room_id: str, date: str, intervals: list[dict[str, str]]
    ) -> dict[str, Any]:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self.room(db, room_id)
            db.execute(
                """INSERT INTO exceptions VALUES (?, ?, ?)
                ON CONFLICT(room_id, date) DO UPDATE SET intervals=excluded.intervals""",
                (room_id, date, json.dumps(intervals)),
            )
            self.check_opening_conflicts(db, room_id, date)
            return {"date": date, "intervals": intervals}

    def delete_exception(self, room_id: str, date: str) -> None:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self.room(db, room_id)
            cursor = db.execute(
                "DELETE FROM exceptions WHERE room_id=? AND date=?", (room_id, date)
            )
            if not cursor.rowcount:
                raise Problem(404, "exception_not_found", "The calendar exception was not found.")
            self.check_opening_conflicts(db, room_id, date)
