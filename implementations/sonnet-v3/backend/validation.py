"""Input validation at the API boundary: raw query parameters and JSON bodies to typed commands.

Every violation raises `AppError(invalid_request)` naming the offending field. Opening-hours,
duration, capacity and existence rules are domain/service concerns and are not checked here.
"""

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date as calendar_date

from backend.domain import MAX_ROOM_CAPACITY, Slot
from backend.errors import invalid_request

_DATE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")
TIME_PATTERN = re.compile(r"([01][0-9]|2[0-3]):(00|15|30|45)")
_ROOM_ID = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
_DIGITS = re.compile(r"[0-9]{1,18}")
_MAX_DIGITS_VALUE = 10**18
MIN_YEAR, MAX_YEAR = 2000, 2099
MAX_NAME_LENGTH = 80
MAX_TITLE_LENGTH = 120


@dataclass(frozen=True)
class NewRoom:
    """Validated request to register a room."""

    id: str
    name: str
    capacity: int


@dataclass(frozen=True)
class NewReservation:
    """Validated request to book a room; business rules are still to be checked."""

    room_id: str
    date: str
    slot: Slot
    title: str
    attendees: int


@dataclass(frozen=True)
class ReservationChange:
    """Validated partial update of a reservation; `None` fields keep their current value."""

    room_id: str | None
    date: str | None
    start: int | None
    end: int | None
    attendees: int | None


@dataclass(frozen=True)
class AvailabilityQuery:
    """Validated search for rooms free during a slot for a number of attendees."""

    date: str
    slot: Slot
    attendees: int


def parse_date(value: str, field: str) -> str:
    """Return `value` if it is a real ISO date in 2000-2099, else raise `invalid_request`."""
    match = _DATE.fullmatch(value)
    if match:
        year, month, day = (int(part) for part in match.groups())
        if MIN_YEAR <= year <= MAX_YEAR:
            try:
                calendar_date(year, month, day)
            except ValueError:
                pass
            else:
                return value
    raise invalid_request(f"{field} must be a valid date in YYYY-MM-DD format (2000-2099).", field)


def parse_minute(value: str, field: str) -> int:
    """Parse `HH:MM` (15-minute granularity) into minutes since midnight."""
    match = TIME_PATTERN.fullmatch(value)
    if not match:
        raise invalid_request(
            f"{field} must be a time in HH:MM format with minutes 00, 15, 30 or 45.", field
        )
    return int(match.group(1)) * 60 + int(match.group(2))


def parse_slot(start: str, end: str) -> Slot:
    """Parse `HH:MM` strings (15-minute granularity) into a slot whose start precedes its end."""
    first = parse_minute(start, "start")
    last = parse_minute(end, "end")
    if first >= last:
        raise invalid_request("end must be after start.", "end")
    return Slot(first, last)


def _parse_text(value: object, field: str, max_length: int) -> str:
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= max_length:
        raise invalid_request(
            f"{field} must be text of 1 to {max_length} characters after trimming.", field
        )
    return value.strip()


def _parse_int(value: object, field: str, low: int, high: int | None = None) -> int:
    if (
        isinstance(value, int)
        and not isinstance(value, bool)
        and value >= low
        and (high is None or value <= high)
    ):
        return value
    bound = f" between {low} and {high}" if high is not None else f" of at least {low}"
    raise invalid_request(f"{field} must be an integer{bound}.", field)


def parse_room_id(value: object, field: str = "id") -> str:
    """Validate a new room identifier: lowercase letters, digits, single hyphens, 2-32 chars."""
    if not isinstance(value, str) or not 2 <= len(value) <= 32 or not _ROOM_ID.fullmatch(value):
        raise invalid_request(
            f"{field} must be 2 to 32 lowercase letters, digits or single hyphens, "
            "starting and ending with a letter or digit.",
            field,
        )
    return value


def parse_reference(value: object, field: str) -> str:
    """Validate a reference to an existing room: a non-empty string (existence is checked later)."""
    if not isinstance(value, str) or not value:
        raise invalid_request(f"{field} must be a non-empty string.", field)
    return value


def parse_json_object(raw: bytes) -> dict[str, object]:
    """Decode a JSON object body; duplicate keys, NaN/Infinity and non-objects are rejected."""

    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        keys = [key for key, _ in pairs]
        for key in keys:
            if keys.count(key) > 1:
                raise invalid_request(f"{key} is repeated.", key)
        return dict(pairs)

    def reject_constant(name: str) -> object:
        raise ValueError(name)

    try:
        decoded = json.loads(
            raw, object_pairs_hook=reject_duplicates, parse_constant=reject_constant
        )
    except (ValueError, RecursionError):
        raise invalid_request("The request body must be valid JSON.", None) from None
    if not isinstance(decoded, dict):
        raise invalid_request("The request body must be a JSON object.", None)
    return decoded


def check_fields(body: dict[str, object], required: Iterable[str]) -> None:
    """Reject unknown body fields first, then missing ones."""
    names = list(required)
    for key in body:
        if key not in names:
            raise invalid_request(f"{key} is not a recognised field.", key)
    for name in names:
        if name not in body:
            raise invalid_request(f"{name} is required.", name)


def parse_new_room(body: dict[str, object]) -> NewRoom:
    """Validate the body of `POST /api/rooms`."""
    check_fields(body, ["id", "name", "capacity"])
    return NewRoom(
        id=parse_room_id(body["id"]),
        name=_parse_text(body["name"], "name", MAX_NAME_LENGTH),
        capacity=_parse_int(body["capacity"], "capacity", 1, MAX_ROOM_CAPACITY),
    )


def _text_field(body: dict[str, object], field: str) -> str:
    value = body[field]
    if not isinstance(value, str):
        raise invalid_request(f"{field} must be a string.", field)
    return value


def parse_new_reservation(body: dict[str, object]) -> NewReservation:
    """Validate the body of `POST /api/reservations`."""
    check_fields(body, ["room_id", "date", "start", "end", "title", "attendees"])
    return NewReservation(
        room_id=parse_reference(body["room_id"], "room_id"),
        date=parse_date(_text_field(body, "date"), "date"),
        slot=parse_slot(_text_field(body, "start"), _text_field(body, "end")),
        title=_parse_text(body["title"], "title", MAX_TITLE_LENGTH),
        attendees=_parse_int(body["attendees"], "attendees", 1),
    )


def parse_reservation_change(body: dict[str, object]) -> ReservationChange:
    """Validate the body of `PATCH /api/reservations/{id}`: one or more reschedulable fields."""
    allowed = ["room_id", "date", "start", "end", "attendees"]
    for key in body:
        if key not in allowed:
            raise invalid_request(f"{key} is not a recognised field.", key)
    if not body:
        raise invalid_request("At least one field to change is required.", None)
    start = parse_minute(_text_field(body, "start"), "start") if "start" in body else None
    end = parse_minute(_text_field(body, "end"), "end") if "end" in body else None
    if start is not None and end is not None and start >= end:
        raise invalid_request("end must be after start.", "end")
    return ReservationChange(
        room_id=parse_reference(body["room_id"], "room_id") if "room_id" in body else None,
        date=parse_date(_text_field(body, "date"), "date") if "date" in body else None,
        start=start,
        end=end,
        attendees=_parse_int(body["attendees"], "attendees", 1) if "attendees" in body else None,
    )


def parse_empty_body(raw: bytes) -> None:
    """Accept the cancel request body: absent, blank or an empty JSON object."""
    if raw.strip():
        check_fields(parse_json_object(raw), [])


def parse_query(
    items: list[tuple[str, str]], required: list[str], optional: list[str]
) -> dict[str, str]:
    """Check query parameters: no unknown, repeated or empty ones, all `required` present."""
    allowed = required + optional
    found: dict[str, str] = {}
    for key, value in items:
        if key not in allowed:
            raise invalid_request(f"{key} is not a recognised parameter.", key)
        if key in found:
            raise invalid_request(f"{key} must not be repeated.", key)
        if not value:
            raise invalid_request(f"{key} must not be empty.", key)
        found[key] = value
    for key in required:
        if key not in found:
            raise invalid_request(f"{key} is required.", key)
    return found


def parse_attendees_param(value: str) -> int:
    """Parse the `attendees` query parameter: a positive integer written in digits."""
    if not _DIGITS.fullmatch(value) or int(value) < 1 or int(value) >= _MAX_DIGITS_VALUE:
        raise invalid_request("attendees must be a positive integer.", "attendees")
    return int(value)


def parse_availability_query(items: list[tuple[str, str]]) -> AvailabilityQuery:
    """Validate `GET /api/availability` parameters."""
    params = parse_query(items, ["date", "start", "end", "attendees"], [])
    return AvailabilityQuery(
        date=parse_date(params["date"], "date"),
        slot=parse_slot(params["start"], params["end"]),
        attendees=parse_attendees_param(params["attendees"]),
    )


def date_query(
    items: list[tuple[str, str]], optional: list[str] | None = None
) -> tuple[str, dict[str, str]]:
    """Validate a query made of a required `date` plus the `optional` parameters."""
    params = parse_query(items, ["date"], optional or [])
    return parse_date(params["date"], "date"), params
