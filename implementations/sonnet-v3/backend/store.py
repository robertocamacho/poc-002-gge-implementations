"""SQLite persistence for rooms, reservations, weekly schedules and calendar exceptions.

`Store` owns the database file, its schema and first-run seeding; `Session` is one transaction and
speaks only domain types. All SQL is parameterized. Writes use `BEGIN IMMEDIATE` so concurrent
check-then-insert sequences (room registration, booking, cancellation) are serialized across
threads and processes. The default rollback journal is used on purpose: reads never modify the
database file (WAL mode would create side files and checkpoint).
"""

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from backend.domain import (
    DEFAULT_SCHEDULE,
    Opening,
    Reservation,
    ReservationStatus,
    Room,
    RoomCalendar,
    Slot,
    Weekday,
    WeeklySchedule,
    format_minute,
)

DATABASE_NAME = "meeting-rooms.sqlite3"
BUSY_TIMEOUT_SECONDS = 10

_SCHEMA = """
CREATE TABLE rooms (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    capacity INTEGER NOT NULL CHECK (capacity BETWEEN 1 AND 200)
);
CREATE TABLE reservations (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT NOT NULL UNIQUE,
    room_id TEXT NOT NULL REFERENCES rooms (id),
    date TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    title TEXT NOT NULL,
    attendees INTEGER NOT NULL CHECK (attendees >= 1),
    status TEXT NOT NULL CHECK (status IN ('active', 'cancelled')),
    CHECK (start_time < end_time)
);
CREATE INDEX reservations_by_date ON reservations (date, room_id, start_time, id);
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
"""
# `weekly` holds a JSON object weekday -> [{"start", "end"}, ...] and `intervals` a JSON list of
# {"start", "end"} ("HH:MM"), the same shapes as the seed file. Both are always replaced as a whole
# and never queried by content. A room without a `room_schedules` row has the default schedule.


def _minute(text: str) -> int:
    return int(text[:2]) * 60 + int(text[3:])


def _room(row: sqlite3.Row) -> Room:
    return Room(id=row["id"], name=row["name"], capacity=row["capacity"])


def _reservation(row: sqlite3.Row) -> Reservation:
    return Reservation(
        id=row["id"],
        room_id=row["room_id"],
        date=row["date"],
        slot=Slot(_minute(row["start_time"]), _minute(row["end_time"])),
        title=row["title"],
        attendees=row["attendees"],
        status=ReservationStatus(row["status"]),
    )


def _encode_opening(opening: Opening) -> list[dict[str, str]]:
    return [{"start": format_minute(s.start), "end": format_minute(s.end)} for s in opening]


def _decode_opening(items: list[dict[str, str]]) -> Opening:
    return tuple(Slot(_minute(item["start"]), _minute(item["end"])) for item in items)


def encode_weekly(schedule: WeeklySchedule) -> str:
    """Serialize a weekly schedule for the `room_schedules` table."""
    return json.dumps({day.value: _encode_opening(schedule.on(day)) for day in Weekday})


def _decode_weekly(text: str) -> WeeklySchedule:
    raw = json.loads(text)
    return WeeklySchedule({day: _decode_opening(raw[day.value]) for day in Weekday})


class Session:
    """One database transaction exposing domain-typed reads and writes."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Wrap a connection that already has an open transaction."""
        self._db = connection

    def list_rooms(self) -> list[Room]:
        """All rooms sorted by id."""
        return [_room(r) for r in self._db.execute("SELECT * FROM rooms ORDER BY id")]

    def find_room(self, room_id: str) -> Room | None:
        """Return the room with this id, or None."""
        row = self._db.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()
        return _room(row) if row else None

    def add_room(self, room: Room) -> None:
        """Insert a room; the caller has checked that the id is unused in this transaction."""
        self._db.execute(
            "INSERT INTO rooms (id, name, capacity) VALUES (?, ?, ?)",
            (room.id, room.name, room.capacity),
        )

    def find_reservation(self, reservation_id: str) -> Reservation | None:
        """Return the reservation with this id, or None."""
        row = self._db.execute(
            "SELECT id, room_id, date, start_time, end_time, title, attendees, status "
            "FROM reservations WHERE id = ?",
            (reservation_id,),
        ).fetchone()
        return _reservation(row) if row else None

    def reservations_on(self, date: str, room_id: str | None = None) -> list[Reservation]:
        """Reservations of both statuses on a date, ordered by room, start and id."""
        if room_id is None:
            rows = self._db.execute(
                "SELECT id, room_id, date, start_time, end_time, title, attendees, status "
                "FROM reservations WHERE date = ? ORDER BY room_id, start_time, id",
                (date,),
            )
        else:
            rows = self._db.execute(
                "SELECT id, room_id, date, start_time, end_time, title, attendees, status "
                "FROM reservations WHERE date = ? AND room_id = ? ORDER BY room_id, start_time, id",
                (date, room_id),
            )
        return [_reservation(r) for r in rows]

    def active_reservations_of(self, room_id: str, date: str | None = None) -> list[Reservation]:
        """Active reservations of a room on every date, or on one `date`."""
        sql = (
            "SELECT id, room_id, date, start_time, end_time, title, attendees, status "
            "FROM reservations WHERE room_id = ? AND status = ?"
        )
        args: tuple[str, ...] = (room_id, ReservationStatus.ACTIVE.value)
        if date is not None:
            sql += " AND date = ?"
            args += (date,)
        return [_reservation(r) for r in self._db.execute(sql + " ORDER BY date, start_time", args)]

    def calendar(self, room_id: str) -> RoomCalendar:
        """Return the room's weekly schedule (default if never configured) and all its exceptions."""
        return RoomCalendar(self.weekly_schedule(room_id), self.exceptions(room_id))

    def calendars(self) -> dict[str, RoomCalendar]:
        """Return the calendar of every room, by room id."""
        weekly = {
            r["room_id"]: _decode_weekly(r["weekly"])
            for r in self._db.execute("SELECT room_id, weekly FROM room_schedules")
        }
        exceptions: dict[str, dict[str, Opening]] = {}
        for r in self._db.execute("SELECT room_id, date, intervals FROM room_exceptions"):
            exceptions.setdefault(r["room_id"], {})[r["date"]] = _decode_opening(
                json.loads(r["intervals"])
            )
        return {
            room.id: RoomCalendar(
                weekly.get(room.id, DEFAULT_SCHEDULE), exceptions.get(room.id, {})
            )
            for room in self.list_rooms()
        }

    def weekly_schedule(self, room_id: str) -> WeeklySchedule:
        """Return the room's weekly schedule, or the default schedule when none was stored."""
        row = self._db.execute(
            "SELECT weekly FROM room_schedules WHERE room_id = ?", (room_id,)
        ).fetchone()
        return _decode_weekly(row["weekly"]) if row else DEFAULT_SCHEDULE

    def exceptions(self, room_id: str) -> dict[str, Opening]:
        """Return the room's calendar exceptions by date, in date order."""
        rows = self._db.execute(
            "SELECT date, intervals FROM room_exceptions WHERE room_id = ? ORDER BY date",
            (room_id,),
        )
        return {r["date"]: _decode_opening(json.loads(r["intervals"])) for r in rows}

    def save_weekly_schedule(self, room_id: str, schedule: WeeklySchedule) -> None:
        """Create or replace the room's weekly schedule."""
        self._db.execute(
            "INSERT INTO room_schedules (room_id, weekly) VALUES (?, ?) "
            "ON CONFLICT (room_id) DO UPDATE SET weekly = excluded.weekly",
            (room_id, encode_weekly(schedule)),
        )

    def save_exception(self, room_id: str, date: str, opening: Opening) -> None:
        """Create or replace the room's exception for a date."""
        self._db.execute(
            "INSERT INTO room_exceptions (room_id, date, intervals) VALUES (?, ?, ?) "
            "ON CONFLICT (room_id, date) DO UPDATE SET intervals = excluded.intervals",
            (room_id, date, json.dumps(_encode_opening(opening))),
        )

    def delete_exception(self, room_id: str, date: str) -> bool:
        """Remove the room's exception for a date; False when there was none."""
        cursor = self._db.execute(
            "DELETE FROM room_exceptions WHERE room_id = ? AND date = ?", (room_id, date)
        )
        return cursor.rowcount > 0

    def update_reservation(self, reservation: Reservation) -> None:
        """Overwrite the placement and attendees of an existing reservation."""
        self._db.execute(
            "UPDATE reservations SET room_id = ?, date = ?, start_time = ?, end_time = ?, "
            "attendees = ? WHERE id = ?",
            (
                reservation.room_id,
                reservation.date,
                format_minute(reservation.slot.start),
                format_minute(reservation.slot.end),
                reservation.attendees,
                reservation.id,
            ),
        )

    def next_reservation_id(self) -> str:
        """Return the id for the next reservation; sequence numbers are never reused."""
        row = self._db.execute(
            "SELECT seq FROM sqlite_sequence WHERE name = 'reservations'"
        ).fetchone()
        return f"r-{(row['seq'] if row else 0) + 1:03d}"

    def add_reservation(self, reservation: Reservation) -> None:
        """Insert a reservation after the caller has verified the booking rules."""
        self._db.execute(
            "INSERT INTO reservations "
            "(id, room_id, date, start_time, end_time, title, attendees, status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                reservation.id,
                reservation.room_id,
                reservation.date,
                format_minute(reservation.slot.start),
                format_minute(reservation.slot.end),
                reservation.title,
                reservation.attendees,
                reservation.status.value,
            ),
        )

    def mark_cancelled(self, reservation_id: str) -> None:
        """Set a reservation's status to cancelled."""
        self._db.execute(
            "UPDATE reservations SET status = ? WHERE id = ?",
            (ReservationStatus.CANCELLED.value, reservation_id),
        )


class Store:
    """The SQLite database inside a data directory, created from the seed file on first start."""

    def __init__(self, data_dir: Path, seed_file: Path) -> None:
        """Open the database in `data_dir`, creating it from `seed_file` if absent."""
        self.path = data_dir / DATABASE_NAME
        data_dir.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._create_from_seed(seed_file)

    def _create_from_seed(self, seed_file: Path) -> None:
        # Built beside the target and renamed so an interrupted start never leaves a partial DB.
        building = self.path.with_name(self.path.name + ".building")
        building.unlink(missing_ok=True)
        seed = json.loads(seed_file.read_text(encoding="utf-8"))
        with closing(sqlite3.connect(building)) as db:
            db.executescript(_SCHEMA)
            db.executemany(
                "INSERT INTO rooms (id, name, capacity) VALUES (:id, :name, :capacity)",
                seed["rooms"],
            )
            db.executemany(
                "INSERT INTO reservations "
                "(id, room_id, date, start_time, end_time, title, attendees, status) VALUES "
                "(:id, :room_id, :date, :start, :end, :title, :attendees, :status)",
                seed["reservations"],
            )
            db.executemany(
                "INSERT INTO room_schedules (room_id, weekly) VALUES (?, ?)",
                [
                    (room_id, json.dumps(weekly))
                    for room_id, weekly in seed.get("schedules", {}).items()
                ],
            )
            db.executemany(
                "INSERT INTO room_exceptions (room_id, date, intervals) VALUES (?, ?, ?)",
                [
                    (room_id, item["date"], json.dumps(item["intervals"]))
                    for room_id, items in seed.get("exceptions", {}).items()
                    for item in items
                ],
            )
            db.commit()
        os.replace(building, self.path)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=BUSY_TIMEOUT_SECONDS, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    @contextmanager
    def read(self) -> Iterator[Session]:
        """Yield a consistent read-only view; nothing is written."""
        with closing(self._connect()) as db:
            db.execute("BEGIN")
            try:
                yield Session(db)
            finally:
                db.execute("ROLLBACK")

    @contextmanager
    def write(self) -> Iterator[Session]:
        """Yield an exclusive transaction: committed on success, rolled back on any exception."""
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield Session(db)
            except BaseException:
                db.execute("ROLLBACK")
                raise
            db.execute("COMMIT")
