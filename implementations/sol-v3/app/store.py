"""SQLite persistence and atomic use cases; domain rules do not know SQL."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from app.domain import (
    MAX_CAPACITY,
    Booking,
    ErrorCode,
    Interval,
    Rejection,
    Reschedule,
    Reservation,
    Room,
    Search,
    free_intervals,
    validate_interval,
)
from app.opening import (
    CalendarException,
    ExceptionBody,
    Schedule,
    ScheduleBody,
    Weekly,
    default_weekly,
    is_open,
    merge_touching,
)


class Store:
    """Use one connection per operation and serialize write decisions with BEGIN IMMEDIATE."""

    def __init__(self, directory: Path, seed: Path):
        """Initialize schema and seed atomically only when the database is new."""
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / "reservations.sqlite3"
        with self.connection(write=True) as db:
            if db.execute("SELECT name FROM sqlite_master WHERE name='rooms'").fetchone():
                return
            db.execute(
                "CREATE TABLE rooms (id TEXT PRIMARY KEY, name TEXT NOT NULL, capacity INTEGER NOT NULL)"
            )
            db.execute("""CREATE TABLE reservations (
                id TEXT PRIMARY KEY, room_id TEXT NOT NULL REFERENCES rooms(id),
                date TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL,
                title TEXT NOT NULL, attendees INTEGER NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('active','cancelled')))""")
            db.execute(
                "CREATE INDEX booking_schedule ON reservations(room_id,date,status,start,end)"
            )
            db.execute(
                "CREATE TABLE schedules (room_id TEXT PRIMARY KEY REFERENCES rooms(id), weekly TEXT NOT NULL)"
            )
            db.execute("""CREATE TABLE exceptions (room_id TEXT REFERENCES rooms(id),
                date TEXT NOT NULL, intervals TEXT NOT NULL, PRIMARY KEY(room_id,date))""")
            data = json.loads(seed.read_text())
            db.executemany("INSERT INTO rooms VALUES (:id,:name,:capacity)", data["rooms"])
            db.executemany(
                """INSERT INTO reservations VALUES
                (:id,:room_id,:date,:start,:end,:title,:attendees,:status)""",
                data["reservations"],
            )
            db.executemany(
                "INSERT INTO schedules VALUES (?,?)",
                [
                    (room_id, json.dumps(weekly))
                    for room_id, weekly in data.get("schedules", {}).items()
                ],
            )
            db.executemany(
                "INSERT INTO exceptions VALUES (?,?,?)",
                [
                    (room_id, item["date"], json.dumps(item["intervals"]))
                    for room_id, items in data.get("exceptions", {}).items()
                    for item in items
                ],
            )

    @contextmanager
    def connection(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        """Commit complete operations, roll back failures and always close the connection."""
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            with db:
                yield db
        finally:
            db.close()

    def rooms(self) -> list[Room]:
        """List all rooms ordered by identifier."""
        with self.connection() as db:
            return [
                Room.model_validate(dict(row))
                for row in db.execute("SELECT * FROM rooms ORDER BY id")
            ]

    def room(self, room_id: str, field: str | None = None) -> Room:
        """Fetch an existing room or classify its absence."""
        with self.connection() as db:
            return self._room(db, room_id, field)

    @staticmethod
    def _room(db: sqlite3.Connection, room_id: str, field: str | None) -> Room:
        row = db.execute("SELECT * FROM rooms WHERE id=?", (room_id,)).fetchone()
        if row is None:
            raise Rejection(ErrorCode.ROOM_MISSING, "Room was not found.", field, 404)
        return Room.model_validate(dict(row))

    def register(self, room: Room) -> Room:
        """Register once; a rejected duplicate changes nothing."""
        with self.connection(write=True) as db:
            if db.execute("SELECT 1 FROM rooms WHERE id=?", (room.id,)).fetchone():
                raise Rejection(ErrorCode.ROOM_EXISTS, "Room ID is already registered.", "id", 409)
            db.execute("INSERT INTO rooms VALUES (:id,:name,:capacity)", room.model_dump())
        return room

    def availability(self, search: Search) -> list[Room]:
        """Apply capacity and half-open overlap filtering in a single read snapshot."""
        validate_interval(search)
        if search.attendees > MAX_CAPACITY:
            return []
        with self.connection() as db:
            rows = db.execute(
                """SELECT * FROM rooms WHERE capacity >= :attendees
                AND NOT EXISTS (SELECT 1 FROM reservations WHERE room_id=rooms.id
                AND date=:date AND status='active' AND start < :end AND end > :start)
                ORDER BY id""",
                search.model_dump(),
            )
            return [
                Room.model_validate(dict(row))
                for row in rows
                if is_open(search, self._effective(db, row["id"], search.date))
            ]

    def free(self, room_id: str, date: str) -> list[Interval]:
        """Return maximal free time from the room's ordered active reservations."""
        with self.connection() as db:
            self._room(db, room_id, None)
            rows = db.execute(
                """SELECT start,end FROM reservations WHERE room_id=?
                AND date=? AND status='active' ORDER BY start""",
                (room_id, date),
            )
            return free_intervals(
                [Interval.model_validate(dict(row)) for row in rows],
                merge_touching(self._effective(db, room_id, date)),
            )

    def reservations(self, date: str, room_id: str | None) -> list[Reservation]:
        """List both statuses, optionally restricted to an existing room."""
        with self.connection() as db:
            if room_id is not None:
                self._room(db, room_id, "room_id")
            rows = db.execute(
                """SELECT * FROM reservations WHERE date=?
                AND (? IS NULL OR room_id=?) ORDER BY room_id,start,id""",
                (date, room_id, room_id),
            )
            return [Reservation.model_validate(dict(row)) for row in rows]

    @staticmethod
    def _reservation(db: sqlite3.Connection, reservation_id: str) -> Reservation:
        row = db.execute("SELECT * FROM reservations WHERE id=?", (reservation_id,)).fetchone()
        if row is None:
            raise Rejection(ErrorCode.RESERVATION_MISSING, "Reservation was not found.", status=404)
        return Reservation.model_validate(dict(row))

    def reservation(self, reservation_id: str) -> Reservation:
        """Fetch one reservation."""
        with self.connection() as db:
            return self._reservation(db, reservation_id)

    def book(self, booking: Booking) -> Reservation:
        """Check availability and insert under one lock, including concurrent requests."""
        validate_interval(booking)
        with self.connection(write=True) as db:
            self._validate_booking(db, booking)
            reservation = Reservation(**booking.model_dump(), id=str(uuid4()), status="active")
            db.execute(
                """INSERT INTO reservations VALUES
                (:id,:room_id,:date,:start,:end,:title,:attendees,:status)""",
                reservation.model_dump(),
            )
            return reservation

    def cancel(self, reservation_id: str) -> Reservation:
        """Cancel once; repeated cancellations return the same unchanged record."""
        with self.connection(write=True) as db:
            reservation = self._reservation(db, reservation_id)
            if reservation.status == "active":
                db.execute(
                    "UPDATE reservations SET status='cancelled' WHERE id=?", (reservation_id,)
                )
            return reservation.model_copy(update={"status": "cancelled"})

    def _validate_booking(
        self, db: sqlite3.Connection, booking: Booking, exclude_id: str = ""
    ) -> None:
        """Apply capacity, effective hours and overlap under the caller's transaction."""
        room = self._room(db, booking.room_id, "room_id")
        if booking.attendees > room.capacity:
            raise Rejection(ErrorCode.CAPACITY, "Attendees exceed room capacity.", "attendees")
        if not is_open(booking, self._effective(db, booking.room_id, booking.date)):
            raise Rejection(
                ErrorCode.HOURS, "The room is closed for part or all of this interval.", "start"
            )
        conflict = db.execute(
            """SELECT 1 FROM reservations WHERE room_id=:room_id AND date=:date
            AND status='active' AND start < :end AND end > :start AND id != :exclude_id""",
            {**booking.model_dump(), "exclude_id": exclude_id},
        ).fetchone()
        if conflict:
            raise Rejection(
                ErrorCode.CONFLICT, "This room is already booked for that time.", status=409
            )

    def reschedule(self, reservation_id: str, changes: Reschedule) -> Reservation:
        """Validate the complete replacement and atomically retain identity, title and status."""
        with self.connection(write=True) as db:
            previous = self._reservation(db, reservation_id)
            updated = Reservation.model_validate(
                {**previous.model_dump(), **changes.model_dump(exclude_unset=True)}
            )
            validate_interval(updated)
            if previous.status == "cancelled":
                raise Rejection(
                    ErrorCode.CANCELLED,
                    "A cancelled reservation cannot be rescheduled.",
                    status=409,
                )
            booking = Booking.model_validate(updated.model_dump(exclude={"id", "status"}))
            self._validate_booking(db, booking, previous.id)
            db.execute(
                """UPDATE reservations SET room_id=:room_id,date=:date,start=:start,
                end=:end,attendees=:attendees WHERE id=:id""",
                updated.model_dump(),
            )
            return updated

    @staticmethod
    def _weekly(db: sqlite3.Connection, room_id: str) -> Weekly:
        row = db.execute("SELECT weekly FROM schedules WHERE room_id=?", (room_id,)).fetchone()
        return Weekly.model_validate_json(row["weekly"]) if row else default_weekly()

    def _effective(self, db: sqlite3.Connection, room_id: str, date: str) -> list[Interval]:
        row = db.execute(
            "SELECT intervals FROM exceptions WHERE room_id=? AND date=?", (room_id, date)
        ).fetchone()
        if row:
            return ExceptionBody.model_validate(
                {"intervals": json.loads(row["intervals"])}
            ).intervals
        return self._weekly(db, room_id).on(date)

    def schedule(self, room_id: str) -> Schedule:
        """Return every weekday, including defaults for newly registered rooms."""
        with self.connection() as db:
            self._room(db, room_id, None)
            return Schedule(room_id=room_id, weekly=self._weekly(db, room_id))

    def _guard_openings(self, db: sqlite3.Connection, room_id: str) -> None:
        rows = db.execute(
            "SELECT * FROM reservations WHERE room_id=? AND status='active'", (room_id,)
        )
        for row in rows:
            reservation = Reservation.model_validate(dict(row))
            if not is_open(reservation, self._effective(db, room_id, reservation.date)):
                raise Rejection(
                    ErrorCode.OPENING_CONFLICT,
                    "Opening changes would exclude an active reservation.",
                    status=409,
                )

    def save_schedule(self, room_id: str, schedule: ScheduleBody) -> Schedule:
        """Replace weekly hours, rolling back if any active reservation would be excluded."""
        with self.connection(write=True) as db:
            self._room(db, room_id, None)
            db.execute(
                "INSERT INTO schedules VALUES (?,?) ON CONFLICT(room_id) DO UPDATE SET weekly=excluded.weekly",
                (room_id, schedule.weekly.model_dump_json()),
            )
            self._guard_openings(db, room_id)
            return Schedule(room_id=room_id, weekly=schedule.weekly)

    def exceptions(self, room_id: str) -> list[CalendarException]:
        """List date overrides chronologically without changing stored data."""
        with self.connection() as db:
            self._room(db, room_id, None)
            rows = db.execute(
                "SELECT date,intervals FROM exceptions WHERE room_id=? ORDER BY date", (room_id,)
            )
            return [
                CalendarException(date=row["date"], intervals=json.loads(row["intervals"]))
                for row in rows
            ]

    def save_exception(
        self, room_id: str, date: str, exception: ExceptionBody
    ) -> CalendarException:
        """Create or replace an override and reject changes that strand active reservations."""
        with self.connection(write=True) as db:
            self._room(db, room_id, None)
            db.execute(
                """INSERT INTO exceptions VALUES (?,?,?) ON CONFLICT(room_id,date)
                DO UPDATE SET intervals=excluded.intervals""",
                (room_id, date, json.dumps(exception.model_dump()["intervals"])),
            )
            self._guard_openings(db, room_id)
            return CalendarException(date=date, intervals=exception.intervals)

    def delete_exception(self, room_id: str, date: str) -> None:
        """Restore weekly hours only when all active reservations remain valid."""
        with self.connection(write=True) as db:
            self._room(db, room_id, None)
            result = db.execute(
                "DELETE FROM exceptions WHERE room_id=? AND date=?", (room_id, date)
            )
            if result.rowcount == 0:
                raise Rejection(
                    ErrorCode.EXCEPTION_MISSING, "Calendar exception was not found.", status=404
                )
            self._guard_openings(db, room_id)
