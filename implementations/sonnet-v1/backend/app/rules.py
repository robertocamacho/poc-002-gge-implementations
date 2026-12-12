"""Pure validation helpers and domain rules (no I/O)."""
from __future__ import annotations

import datetime as _dt
import re
from typing import Any

OPEN = "08:00"
CLOSE = "20:00"
MIN_MINUTES = 15
MAX_MINUTES = 240

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):(00|15|30|45)$")
_ROOM_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_INT_RE = re.compile(r"^[0-9]{1,9}$")


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, field: str | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.field = field


def invalid(message: str, field: str | None) -> ApiError:
    return ApiError(422, "invalid_request", message, field)


def parse_date(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _DATE_RE.match(value):
        raise invalid(f"'{field}' must be a date formatted as YYYY-MM-DD.", field)
    if not 2000 <= int(value[:4]) <= 2099:
        raise invalid(f"'{field}' must be a year between 2000 and 2099.", field)
    try:
        _dt.date.fromisoformat(value)
    except ValueError:
        raise invalid(f"'{field}' is not a valid calendar date.", field) from None
    return value


def parse_time(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _TIME_RE.match(value):
        raise invalid(
            f"'{field}' must be a time formatted as HH:MM with minutes 00, 15, 30 or 45.",
            field,
        )
    return value


def to_minutes(t: str) -> int:
    return int(t[:2]) * 60 + int(t[3:])


def to_hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def parse_interval(start: Any, end: Any) -> tuple[str, str]:
    """Format + ordering validation (invalid_request)."""
    s = parse_time(start, "start")
    e = parse_time(end, "end")
    if to_minutes(s) >= to_minutes(e):
        raise invalid("'start' must be before 'end'.", "end")
    return s, e


WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
SCHED_OPEN = "06:00"
SCHED_CLOSE = "22:00"
Interval = tuple[int, int]  # minutes since midnight, half-open


def default_weekly() -> dict[str, list[dict[str, str]]]:
    return {d: [{"start": OPEN, "end": CLOSE}] for d in WEEKDAYS}


def weekday_name(date: str) -> str:
    return WEEKDAYS[_dt.date.fromisoformat(date).weekday()]


def parse_opening_intervals(value: Any, field: str) -> list[dict[str, str]]:
    """Validate a list of opening intervals (one weekday or one exception)."""
    if not isinstance(value, list):
        raise invalid(f"'{field}' must be a list of {{start, end}} intervals.", field)
    out: list[dict[str, str]] = []
    prev_end = -1
    for item in value:
        if not isinstance(item, dict) or set(item) != {"start", "end"}:
            raise invalid(f"Every interval in '{field}' must be an object with 'start' and 'end'.",
                          field)
        for k in ("start", "end"):
            t = item[k]
            if not isinstance(t, str) or not _TIME_RE.match(t):
                raise invalid(
                    f"Interval times in '{field}' must be HH:MM with minutes 00, 15, 30 or 45.",
                    field)
        s, e = to_minutes(item["start"]), to_minutes(item["end"])
        if s >= e:
            raise invalid(f"Each interval in '{field}' must start before it ends.", field)
        if s < to_minutes(SCHED_OPEN) or e > to_minutes(SCHED_CLOSE):
            raise invalid(f"Intervals in '{field}' must lie within {SCHED_OPEN}-{SCHED_CLOSE}.",
                          field)
        if s < prev_end:
            raise invalid(f"Intervals in '{field}' must be sorted and must not overlap.", field)
        prev_end = e
        out.append({"start": item["start"], "end": item["end"]})
    return out


def parse_weekly(value: Any) -> dict[str, list[dict[str, str]]]:
    if not isinstance(value, dict):
        raise invalid("'weekly' must be an object with the seven weekdays.", "weekly")
    if set(value) != set(WEEKDAYS):
        raise invalid("'weekly' must contain exactly the weekdays monday to sunday.", "weekly")
    return {d: parse_opening_intervals(value[d], "weekly") for d in WEEKDAYS}


def merge_intervals(intervals: list[dict[str, str]]) -> list[Interval]:
    """Sorted intervals as minute pairs, with touching/overlapping ones merged."""
    out: list[list[int]] = []
    for iv in sorted(intervals, key=lambda i: i["start"]):
        s, e = to_minutes(iv["start"]), to_minutes(iv["end"])
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return [(a, b) for a, b in out]


def contained(start: str, end: str, intervals: list[dict[str, str]]) -> bool:
    s, e = to_minutes(start), to_minutes(end)
    return any(a <= s and e <= b for a, b in merge_intervals(intervals))


def check_interval_rules(start: str, end: str, opening: list[dict[str, str]]) -> None:
    """Opening hours (effective opening of the date) and duration (outside_opening_hours)."""
    if not opening:
        raise ApiError(422, "outside_opening_hours", "The room is closed on that date.", "start")
    if not contained(start, end, opening):
        raise ApiError(422, "outside_opening_hours",
                       "The reservation must lie within the room's opening hours on that date.",
                       "start")
    check_duration(start, end)


def check_duration(start: str, end: str) -> None:
    minutes = to_minutes(end) - to_minutes(start)
    if minutes < MIN_MINUTES:
        raise ApiError(422, "outside_opening_hours",
                       "A reservation must last at least 15 minutes.", "end")
    if minutes > MAX_MINUTES:
        raise ApiError(422, "outside_opening_hours",
                       "A reservation can last at most 4 hours.", "end")


def check_query_interval(start: str, end: str) -> None:
    """Availability query interval: 06:00-22:00 window plus duration rules."""
    if start < SCHED_OPEN:
        raise ApiError(422, "outside_opening_hours",
                       f"The interval cannot start before {SCHED_OPEN}.", "start")
    if end > SCHED_CLOSE:
        raise ApiError(422, "outside_opening_hours",
                       f"The interval must end by {SCHED_CLOSE}.", "end")
    check_duration(start, end)


def parse_int_text(value: str, field: str, minimum: int) -> int:
    if not _INT_RE.match(value):
        raise invalid(f"'{field}' must be a whole number.", field)
    n = int(value)
    if n < minimum:
        raise invalid(f"'{field}' must be at least {minimum}.", field)
    return n


def parse_int_json(value: Any, field: str, minimum: int, maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise invalid(f"'{field}' must be an integer.", field)
    if value < minimum or (maximum is not None and value > maximum):
        if maximum is None:
            raise invalid(f"'{field}' must be at least {minimum}.", field)
        raise invalid(f"'{field}' must be between {minimum} and {maximum}.", field)
    return value


def parse_text(value: Any, field: str, max_len: int) -> str:
    if not isinstance(value, str):
        raise invalid(f"'{field}' must be a string.", field)
    v = value.strip()
    if not 1 <= len(v) <= max_len:
        raise invalid(f"'{field}' must be between 1 and {max_len} characters.", field)
    return v


def parse_room_id(value: Any, field: str = "id") -> str:
    if not isinstance(value, str) or not 2 <= len(value) <= 32 or not _ROOM_ID_RE.match(value):
        raise invalid(
            f"'{field}' must be 2-32 characters: lowercase letters, digits and single hyphens, "
            "starting and ending with a letter or digit.",
            field,
        )
    return value


def free_intervals(opening: list[dict[str, str]],
                   busy: list[tuple[str, str]]) -> list[dict[str, str]]:
    """Maximal free intervals within the opening intervals, given busy [start, end) pairs."""
    out: list[dict[str, str]] = []
    busy_m = sorted((to_minutes(s), to_minutes(e)) for s, e in busy)
    for open_s, open_e in merge_intervals(opening):
        cursor = open_s
        for sm, em in busy_m:
            if em <= cursor or sm >= open_e:
                continue
            if sm > cursor:
                out.append({"start": to_hhmm(cursor), "end": to_hhmm(sm)})
            cursor = max(cursor, em)
        if cursor < open_e:
            out.append({"start": to_hhmm(cursor), "end": to_hhmm(open_e)})
    return out
