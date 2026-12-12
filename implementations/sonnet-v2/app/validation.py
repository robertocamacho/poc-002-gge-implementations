"""Strict parsing of request bodies and query parameters."""

from __future__ import annotations

import datetime
import json
import re
from collections.abc import Callable, Mapping
from typing import Any

from .errors import invalid_request

OPEN_MINUTES = 8 * 60
CLOSE_MINUTES = 20 * 60
MIN_DURATION = 15
MAX_DURATION = 4 * 60

_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_TIME_RE = re.compile(r"(?:[01][0-9]|2[0-3]):(?:00|15|30|45)")
_ROOM_ID_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_DIGITS_RE = re.compile(r"[0-9]+")


def format_minutes(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def parse_date(value: object, field: str) -> str:
    """Return the value unchanged if it is a valid ISO date in 2000-2099."""
    if not isinstance(value, str) or not _DATE_RE.fullmatch(value):
        raise invalid_request(f"'{field}' must be a date in the form YYYY-MM-DD.", field)
    try:
        parsed = datetime.date.fromisoformat(value)
    except ValueError:
        raise invalid_request(f"'{field}' is not a real calendar date.", field) from None
    if not 2000 <= parsed.year <= 2099:
        raise invalid_request(f"'{field}' must be in the years 2000 to 2099.", field)
    return value


def parse_time(value: object, field: str) -> int:
    """Return minutes since midnight for an HH:MM value on a 15-minute grid."""
    if not isinstance(value, str) or not _TIME_RE.fullmatch(value):
        raise invalid_request(
            f"'{field}' must be a 24-hour time HH:MM with minutes 00, 15, 30 or 45.", field
        )
    return int(value[:2]) * 60 + int(value[3:])


def parse_room_id(value: object, field: str = "id") -> str:
    ok = (
        isinstance(value, str)
        and 2 <= len(value) <= 32
        and _ROOM_ID_RE.fullmatch(value) is not None
    )
    if not ok:
        raise invalid_request(
            f"'{field}' must be 2-32 lowercase letters, digits and single hyphens, "
            "starting and ending with a letter or digit.",
            field,
        )
    assert isinstance(value, str)
    return value


def parse_text(value: object, field: str, max_length: int) -> str:
    if not isinstance(value, str):
        raise invalid_request(f"'{field}' must be a string.", field)
    text = value.strip()
    if not 1 <= len(text) <= max_length:
        raise invalid_request(f"'{field}' must be 1 to {max_length} characters long.", field)
    return text


def parse_int_value(value: object, field: str, minimum: int, maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise invalid_request(f"'{field}' must be an integer.", field)
    if value < minimum or (maximum is not None and value > maximum):
        raise invalid_request(f"'{field}' is out of range.", field)
    return value


def parse_int_param(value: str, field: str, minimum: int) -> int:
    if not (value.isascii() and _DIGITS_RE.fullmatch(value)):
        raise invalid_request(f"'{field}' must be a whole number.", field)
    number = int(value)
    if number < minimum:
        raise invalid_request(f"'{field}' must be at least {minimum}.", field)
    return number


def parse_interval(start_value: object, end_value: object) -> tuple[int, int]:
    """Parse start and end; ensure start is before end."""
    start = parse_time(start_value, "start")
    end = parse_time(end_value, "end")
    if start >= end:
        raise invalid_request("'end' must be later than 'start'.", "end")
    return start, end


def _reject_constant(name: str) -> Any:
    raise ValueError(name)


def parse_json_object(raw: bytes, allow_empty: bool = False) -> dict[str, Any]:
    """Decode a request body that must be a JSON object."""
    if allow_empty and not raw.strip():
        return {}
    try:
        data = json.loads(raw.decode("utf-8"), parse_constant=_reject_constant)
    except (ValueError, UnicodeDecodeError):
        raise invalid_request("The request body must be valid JSON.") from None
    if not isinstance(data, dict):
        raise invalid_request("The request body must be a JSON object.")
    return data


def check_fields(data: Mapping[str, Any], required: tuple[str, ...]) -> None:
    """Reject unknown and missing fields."""
    for key in data:
        if key not in required:
            raise invalid_request(f"Unknown field '{key}'.", key)
    for key in required:
        if key not in data:
            raise invalid_request(f"The field '{key}' is required.", key)


def check_query(
    params: Mapping[str, str],
    multi: list[tuple[str, str]],
    names: tuple[str, ...],
    required: tuple[str, ...],
) -> None:
    """Reject unknown, repeated, empty and missing query parameters."""
    seen: set[str] = set()
    for key, value in multi:
        if key not in names:
            raise invalid_request(f"Unknown parameter '{key}'.", key)
        if key in seen:
            raise invalid_request(f"Parameter '{key}' must not be repeated.", key)
        if value == "":
            raise invalid_request(f"Parameter '{key}' must not be empty.", key)
        seen.add(key)
    for key in required:
        if key not in params:
            raise invalid_request(f"The parameter '{key}' is required.", key)


# Weekly schedules and calendar exceptions ---------------------------------------------------

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
SCHEDULE_FIRST = 6 * 60
SCHEDULE_LAST = 22 * 60

Minutes = tuple[int, int]


def _opening_interval(value: object, field: str) -> Minutes:
    """One `{"start","end"}` object inside the 06:00-22:00 window, as minutes."""
    if not isinstance(value, dict) or set(value) != {"start", "end"}:
        raise invalid_request(
            f"Each interval in '{field}' must have exactly 'start' and 'end'.", field
        )
    times: list[int] = []
    for key in ("start", "end"):
        text = value[key]
        if not isinstance(text, str) or not _TIME_RE.fullmatch(text):
            raise invalid_request(
                f"Interval '{key}' in '{field}' must be a time HH:MM with minutes 00, 15, 30 or 45.",
                field,
            )
        times.append(int(text[:2]) * 60 + int(text[3:]))
    start, end = times
    if start >= end:
        raise invalid_request(f"Each interval in '{field}' must start before it ends.", field)
    if start < SCHEDULE_FIRST or end > SCHEDULE_LAST:
        raise invalid_request(f"Intervals in '{field}' must lie within 06:00-22:00.", field)
    return start, end


def parse_opening_intervals(value: object, field: str) -> list[Minutes]:
    """A list of sorted, non-overlapping opening intervals (touching ones are allowed)."""
    if not isinstance(value, list):
        raise invalid_request(f"'{field}' must be a list of intervals.", field)
    result: list[Minutes] = []
    for item in value:
        interval = _opening_interval(item, field)
        if result and interval[0] < result[-1][1]:
            raise invalid_request(
                f"Intervals in '{field}' must be sorted by start and must not overlap.", field
            )
        result.append(interval)
    return result


def parse_weekly(value: object) -> dict[str, list[Minutes]]:
    """A weekly schedule with exactly the seven weekdays."""
    if not isinstance(value, dict):
        raise invalid_request("'weekly' must be an object keyed by weekday.", "weekly")
    for key in value:
        if key not in WEEKDAYS:
            raise invalid_request(f"Unknown weekday '{key}' in 'weekly'.", "weekly")
    for day in WEEKDAYS:
        if day not in value:
            raise invalid_request(f"The weekday '{day}' is missing in 'weekly'.", "weekly")
    return {day: parse_opening_intervals(value[day], "weekly") for day in WEEKDAYS}


def _parse_room_ref(value: object, field: str) -> str:
    if not isinstance(value, str) or not value:
        raise invalid_request(f"'{field}' must be a non-empty string.", field)
    return value


_RESCHEDULE_PARSERS: dict[str, Callable[[object, str], Any]] = {
    "room_id": _parse_room_ref,
    "date": parse_date,
    "start": parse_time,
    "end": parse_time,
    "attendees": lambda value, field: parse_int_value(value, field, 1),
}


def parse_reschedule(data: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a reschedule body; times are returned as minutes."""
    for key in data:
        if key not in _RESCHEDULE_PARSERS:
            raise invalid_request(f"Unknown field '{key}'.", key)
    if not data:
        raise invalid_request("At least one field must be given.")
    changes = {key: _RESCHEDULE_PARSERS[key](value, key) for key, value in data.items()}
    if "start" in changes and "end" in changes and changes["start"] >= changes["end"]:
        raise invalid_request("'end' must be later than 'start'.", "end")
    return changes
