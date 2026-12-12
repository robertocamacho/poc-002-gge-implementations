"""Business rules and persistence for rooms and reservations."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from . import db
from . import opening as opening_mod
from .errors import (
    capacity_exceeded,
    exception_not_found,
    invalid_request,
    opening_conflict,
    outside_opening_hours,
    reservation_cancelled,
    reservation_conflict,
    reservation_not_found,
    room_exists,
    room_not_found,
)
from .validation import (
    MAX_DURATION,
    MIN_DURATION,
    SCHEDULE_FIRST,
    SCHEDULE_LAST,
    WEEKDAYS,
    Minutes,
    format_minutes,
)

Row = dict[str, Any]

_SELECT_RESERVATION = (
    'SELECT id, room_id, date, start_time AS start, end_time AS "end", title, attendees,'
    " status FROM reservations"
)


def _room(row: sqlite3.Row) -> Row:
    return {"id": row["id"], "name": row["name"], "capacity": row["capacity"]}


def _reservation(row: sqlite3.Row) -> Row:
    return {key: row[key] for key in row.keys()}  # noqa: SIM118 - sqlite3.Row has no dict API


def check_duration(start: int, end: int) -> None:
    """Enforce the duration limits for a valid, ordered interval."""
    duration = end - start
    if duration < MIN_DURATION:
        raise outside_opening_hours("A reservation must last at least 15 minutes.", "end")
    if duration > MAX_DURATION:
        raise outside_opening_hours("A reservation must last at most 4 hours.", "end")


def check_within_opening(opening: list[tuple[int, int]], start: int, end: int) -> None:
    """The interval must lie within the room's opening intervals of that date."""
    if not opening:
        raise outside_opening_hours("The room is closed on this date.", "start")
    if opening_mod.contains(opening, start, end):
        return
    if not any(s <= start < e for s, e in opening):
        raise outside_opening_hours("The start time is outside the room's opening hours.", "start")
    raise outside_opening_hours("The end time is outside the room's opening hours.", "end")


def check_query_window(start: int, end: int) -> None:
    """Availability queries must lie within 06:00-22:00 and satisfy the duration rules."""
    if start < SCHEDULE_FIRST:
        raise outside_opening_hours("The start time is before 06:00.", "start")
    if end > SCHEDULE_LAST:
        raise outside_opening_hours("The end time is after 22:00.", "end")
    check_duration(start, end)


class Service:
    def __init__(self, path: Path) -> None:
        self.path = path

    # Rooms -----------------------------------------------------------------
    def list_rooms(self) -> list[Row]:
        conn = db.connect(self.path)
        try:
            rows = conn.execute("SELECT id, name, capacity FROM rooms ORDER BY id").fetchall()
        finally:
            conn.close()
        return [_room(r) for r in rows]

    def get_room(self, room_id: str) -> Row:
        conn = db.connect(self.path)
        try:
            return self._require_room(conn, room_id, None)
        finally:
            conn.close()

    @staticmethod
    def _require_room(conn: sqlite3.Connection, room_id: str, field: str | None) -> Row:
        row = conn.execute(
            "SELECT id, name, capacity FROM rooms WHERE id = ?", (room_id,)
        ).fetchone()
        if row is None:
            raise room_not_found(field)
        return _room(row)

    def create_room(self, room_id: str, name: str, capacity: int) -> Row:
        try:
            with db.write_transaction(self.path) as conn:
                conn.execute(
                    "INSERT INTO rooms (id, name, capacity) VALUES (?, ?, ?)",
                    (room_id, name, capacity),
                )
        except sqlite3.IntegrityError:
            raise room_exists(room_id) from None
        return {"id": room_id, "name": name, "capacity": capacity}

    # Availability ----------------------------------------------------------
    def available_rooms(self, date: str, start: int, end: int, attendees: int) -> list[Row]:
        check_query_window(start, end)
        conn = db.connect(self.path)
        try:
            rows = conn.execute(
                "SELECT id, name, capacity FROM rooms WHERE id NOT IN ("
                " SELECT room_id FROM reservations WHERE date = ? AND status = 'active'"
                " AND start_time < ? AND end_time > ?) ORDER BY id",
                (date, format_minutes(end), format_minutes(start)),
            ).fetchall()
            return [
                _room(r)
                for r in rows
                if r["capacity"] >= attendees
                and opening_mod.contains(
                    opening_mod.effective_opening(conn, r["id"], date), start, end
                )
            ]
        finally:
            conn.close()

    def free_intervals(self, room_id: str, date: str) -> list[Row]:
        conn = db.connect(self.path)
        try:
            self._require_room(conn, room_id, None)
            opening = opening_mod.effective_opening(conn, room_id, date)
            rows = conn.execute(
                "SELECT start_time, end_time FROM reservations WHERE room_id = ? AND date = ?"
                " AND status = 'active' ORDER BY start_time, end_time",
                (room_id, date),
            ).fetchall()
        finally:
            conn.close()
        booked = [(_minutes(r["start_time"]), _minutes(r["end_time"])) for r in rows]
        return opening_mod.to_json(opening_mod.subtract(opening, booked))

    # Schedules and exceptions ----------------------------------------------
    def get_schedule(self, room_id: str) -> Row:
        conn = db.connect(self.path)
        try:
            self._require_room(conn, room_id, None)
            weekly = opening_mod.load_weekly(conn, room_id)
        finally:
            conn.close()
        return _schedule_body(room_id, weekly)

    def set_schedule(self, room_id: str, weekly: dict[str, list[Minutes]]) -> Row:
        stored = {day: opening_mod.to_json(weekly[day]) for day in WEEKDAYS}
        with db.write_transaction(self.path) as conn:
            self._require_room(conn, room_id, None)
            conn.execute(
                "INSERT INTO room_schedules (room_id, weekly) VALUES (?, ?)"
                " ON CONFLICT (room_id) DO UPDATE SET weekly = excluded.weekly",
                (room_id, json.dumps(stored)),
            )
            self._check_reservations_fit(conn, room_id)
        return {"room_id": room_id, "weekly": stored}

    def list_exceptions(self, room_id: str) -> Row:
        conn = db.connect(self.path)
        try:
            self._require_room(conn, room_id, None)
            rows = conn.execute(
                "SELECT date, intervals FROM room_exceptions WHERE room_id = ? ORDER BY date",
                (room_id,),
            ).fetchall()
        finally:
            conn.close()
        return {
            "room_id": room_id,
            "exceptions": [
                {"date": r["date"], "intervals": json.loads(r["intervals"])} for r in rows
            ],
        }

    def set_exception(self, room_id: str, date: str, intervals: list[Minutes]) -> Row:
        stored = opening_mod.to_json(intervals)
        with db.write_transaction(self.path) as conn:
            self._require_room(conn, room_id, None)
            conn.execute(
                "INSERT INTO room_exceptions (room_id, date, intervals) VALUES (?, ?, ?)"
                " ON CONFLICT (room_id, date) DO UPDATE SET intervals = excluded.intervals",
                (room_id, date, json.dumps(stored)),
            )
            self._check_reservations_fit(conn, room_id)
        return {"date": date, "intervals": stored}

    def delete_exception(self, room_id: str, date: str) -> None:
        with db.write_transaction(self.path) as conn:
            self._require_room(conn, room_id, None)
            deleted = conn.execute(
                "DELETE FROM room_exceptions WHERE room_id = ? AND date = ?", (room_id, date)
            )
            if deleted.rowcount == 0:
                raise exception_not_found()
            self._check_reservations_fit(conn, room_id)

    @staticmethod
    def _check_reservations_fit(conn: sqlite3.Connection, room_id: str) -> None:
        """Raise opening_conflict if an active reservation is outside the effective opening.

        Called inside a write transaction, so raising rolls the change back.
        """
        rows = conn.execute(
            "SELECT date, start_time, end_time FROM reservations"
            " WHERE room_id = ? AND status = 'active'",
            (room_id,),
        ).fetchall()
        openings: dict[str, list[Minutes]] = {}
        for row in rows:
            date = row["date"]
            if date not in openings:
                openings[date] = opening_mod.effective_opening(conn, room_id, date)
            if not opening_mod.contains(
                openings[date], _minutes(row["start_time"]), _minutes(row["end_time"])
            ):
                raise opening_conflict()

    # Reservations ----------------------------------------------------------
    def list_reservations(self, date: str, room_id: str | None) -> list[Row]:
        conn = db.connect(self.path)
        try:
            if room_id is not None:
                self._require_room(conn, room_id, "room_id")
            sql = _SELECT_RESERVATION + " WHERE date = ?"
            args: list[str] = [date]
            if room_id is not None:
                sql += " AND room_id = ?"
                args.append(room_id)
            rows = conn.execute(sql + " ORDER BY room_id, start_time, id", args).fetchall()
        finally:
            conn.close()
        return [_reservation(r) for r in rows]

    def get_reservation(self, reservation_id: str) -> Row:
        conn = db.connect(self.path)
        try:
            return self._require_reservation(conn, reservation_id)
        finally:
            conn.close()

    @staticmethod
    def _require_reservation(conn: sqlite3.Connection, reservation_id: str) -> Row:
        row = conn.execute(_SELECT_RESERVATION + " WHERE id = ?", (reservation_id,)).fetchone()
        if row is None:
            raise reservation_not_found()
        return _reservation(row)

    @staticmethod
    def _check_placement(
        conn: sqlite3.Connection,
        room_id: str,
        date: str,
        start: int,
        end: int,
        attendees: int,
        exclude_id: str | None,
    ) -> None:
        """Every rule a reservation must satisfy, ignoring the reservation `exclude_id`."""
        room = Service._require_room(conn, room_id, "room_id")
        check_duration(start, end)
        check_within_opening(opening_mod.effective_opening(conn, room_id, date), start, end)
        if attendees > room["capacity"]:
            raise capacity_exceeded(room["capacity"])
        clash = conn.execute(
            "SELECT 1 FROM reservations WHERE room_id = ? AND date = ? AND status = 'active'"
            " AND start_time < ? AND end_time > ? AND id <> ? LIMIT 1",
            (room_id, date, format_minutes(end), format_minutes(start), exclude_id or ""),
        ).fetchone()
        if clash is not None:
            raise reservation_conflict()

    def create_reservation(
        self,
        room_id: str,
        date: str,
        start: int,
        end: int,
        title: str,
        attendees: int,
    ) -> Row:
        with db.write_transaction(self.path) as conn:
            self._check_placement(conn, room_id, date, start, end, attendees, None)
            start_text, end_text = format_minutes(start), format_minutes(end)
            reservation_id = self._next_reservation_id(conn)
            conn.execute(
                "INSERT INTO reservations (id, room_id, date, start_time, end_time, title,"
                " attendees, status) VALUES (?, ?, ?, ?, ?, ?, ?, 'active')",
                (reservation_id, room_id, date, start_text, end_text, title, attendees),
            )
        return {
            "id": reservation_id,
            "room_id": room_id,
            "date": date,
            "start": start_text,
            "end": end_text,
            "title": title,
            "attendees": attendees,
            "status": "active",
        }

    def reschedule_reservation(self, reservation_id: str, changes: dict[str, Any]) -> Row:
        """Apply validated changes (room_id, date, start/end as minutes, attendees)."""
        with db.write_transaction(self.path) as conn:
            current = self._require_reservation(conn, reservation_id)
            if current["status"] == "cancelled":
                raise reservation_cancelled()
            merged = {**current, **{k: v for k, v in changes.items() if k not in ("start", "end")}}
            start = changes.get("start", _minutes(current["start"]))
            end = changes.get("end", _minutes(current["end"]))
            if start >= end:
                raise invalid_request("'end' must be later than 'start'.", "end")
            self._check_placement(
                conn,
                merged["room_id"],
                merged["date"],
                start,
                end,
                merged["attendees"],
                current["id"],
            )
            merged["start"], merged["end"] = format_minutes(start), format_minutes(end)
            conn.execute(
                "UPDATE reservations SET room_id = ?, date = ?, start_time = ?, end_time = ?,"
                " attendees = ? WHERE id = ?",
                (
                    merged["room_id"],
                    merged["date"],
                    merged["start"],
                    merged["end"],
                    merged["attendees"],
                    reservation_id,
                ),
            )
            return merged

    @staticmethod
    def _next_reservation_id(conn: sqlite3.Connection) -> str:
        number = conn.execute("SELECT value FROM counters WHERE name = 'reservation'").fetchone()[0]
        conn.execute("UPDATE counters SET value = ? WHERE name = 'reservation'", (number + 1,))
        return f"r-{number:03d}"

    def cancel_reservation(self, reservation_id: str) -> Row:
        with db.write_transaction(self.path) as conn:
            current = self._require_reservation(conn, reservation_id)
            if current["status"] != "cancelled":
                conn.execute(
                    "UPDATE reservations SET status = 'cancelled' WHERE id = ?", (reservation_id,)
                )
                current["status"] = "cancelled"
            return current


def _minutes(text: str) -> int:
    return int(text[:2]) * 60 + int(text[3:])


def _schedule_body(room_id: str, weekly: dict[str, list[Minutes]]) -> Row:
    return {"room_id": room_id, "weekly": {d: opening_mod.to_json(weekly[d]) for d in WEEKDAYS}}
