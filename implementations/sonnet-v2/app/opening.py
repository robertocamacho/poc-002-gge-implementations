"""Effective opening hours of rooms: weekly schedules, calendar exceptions and defaults."""

from __future__ import annotations

import datetime
import json
import sqlite3
from typing import Any

from .validation import WEEKDAYS, Minutes, format_minutes

DEFAULT_INTERVAL: Minutes = (8 * 60, 20 * 60)


def to_json(intervals: list[Minutes]) -> list[dict[str, str]]:
    return [{"start": format_minutes(s), "end": format_minutes(e)} for s, e in intervals]


def from_json(items: list[dict[str, str]]) -> list[Minutes]:
    return [(_minutes(i["start"]), _minutes(i["end"])) for i in items]


def _minutes(text: str) -> int:
    return int(text[:2]) * 60 + int(text[3:])


def merge(intervals: list[Minutes]) -> list[Minutes]:
    """Sort intervals and join overlapping or touching ones."""
    merged: list[Minutes] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def contains(opening: list[Minutes], start: int, end: int) -> bool:
    """Whether [start, end) lies within one interval of a merged opening."""
    return any(s <= start and end <= e for s, e in opening)


def subtract(opening: list[Minutes], booked: list[Minutes]) -> list[Minutes]:
    """Maximal free intervals: opening minus booked intervals (sorted by start)."""
    free: list[Minutes] = []
    for open_start, open_end in opening:
        cursor = open_start
        for start, end in booked:
            if end <= cursor or start >= open_end:
                continue
            if start > cursor:
                free.append((cursor, start))
            cursor = max(cursor, end)
        if cursor < open_end:
            free.append((cursor, open_end))
    return free


def default_weekly() -> dict[str, list[Minutes]]:
    return {day: [DEFAULT_INTERVAL] for day in WEEKDAYS}


def load_weekly(conn: sqlite3.Connection, room_id: str) -> dict[str, list[Minutes]]:
    row = conn.execute("SELECT weekly FROM room_schedules WHERE room_id = ?", (room_id,)).fetchone()
    if row is None:
        return default_weekly()
    stored: dict[str, Any] = json.loads(row["weekly"])
    return {day: from_json(stored[day]) for day in WEEKDAYS}


def load_exception(conn: sqlite3.Connection, room_id: str, date: str) -> list[Minutes] | None:
    row = conn.execute(
        "SELECT intervals FROM room_exceptions WHERE room_id = ? AND date = ?", (room_id, date)
    ).fetchone()
    return None if row is None else from_json(json.loads(row["intervals"]))


def effective_opening(conn: sqlite3.Connection, room_id: str, date: str) -> list[Minutes]:
    """Merged opening intervals of a room on a date (exception, else weekly, else default)."""
    exception = load_exception(conn, room_id, date)
    if exception is not None:
        return merge(exception)
    weekday = WEEKDAYS[datetime.date.fromisoformat(date).weekday()]
    return merge(load_weekly(conn, room_id)[weekday])
