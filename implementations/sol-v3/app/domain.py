"""Office-local contracts and pure reservation rules; intervals are half-open."""

import re
from datetime import date as calendar_date
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
)
from pydantic.json_schema import SkipJsonSchema

MAX_CAPACITY = 200

RoomId = Annotated[
    str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", min_length=2, max_length=32)
]
OfficeDate = Annotated[str, StringConstraints(pattern=r"^20[0-9]{2}-[0-9]{2}-[0-9]{2}$")]
OfficeTime = Annotated[str, StringConstraints(pattern=r"^(?:[01][0-9]|2[0-3]):(?:00|15|30|45)$")]
PositiveInt = Annotated[int, Field(strict=True, ge=1)]
Status = Literal["active", "cancelled"]


class ErrorCode(StrEnum):
    """Stable machine-readable outcomes, independent of English messages."""

    INVALID = "invalid_request"
    HOURS = "outside_opening_hours"
    CAPACITY = "capacity_exceeded"
    ROOM_EXISTS = "room_exists"
    CONFLICT = "reservation_conflict"
    ROOM_MISSING = "room_not_found"
    RESERVATION_MISSING = "reservation_not_found"
    OPENING_CONFLICT = "opening_conflict"
    EXCEPTION_MISSING = "exception_not_found"
    CANCELLED = "reservation_cancelled"
    FOREIGN_ORIGIN = "foreign_origin"
    NOT_FOUND = "not_found"
    METHOD = "method_not_allowed"
    UNAVAILABLE = "storage_unavailable"
    INTERNAL = "internal_error"


class Rejection(Exception):
    """A controlled rejection with the same shape throughout the application."""

    def __init__(self, code: ErrorCode, message: str, field: str | None = None, status: int = 422):
        """Carry an outcome and its safe public explanation across boundaries."""
        self.code, self.message, self.field, self.status = code, message, field, status
        super().__init__(message)


class Contract(BaseModel):
    """Reject extra fields and coercion at the exchange boundary."""

    model_config = ConfigDict(extra="forbid", strict=True)


class Room(Contract):
    """An immutable room registration."""

    id: RoomId
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    capacity: Annotated[int, Field(strict=True, ge=1, le=MAX_CAPACITY)]


class Day(Contract):
    """An actual calendar date in the office's supported century."""

    date: OfficeDate

    @field_validator("date")
    @classmethod
    def calendar_day(cls, value: str) -> str:
        """Reject impossible dates without referring to today's date."""
        calendar_date.fromisoformat(value)
        return value


class Interval(Contract):
    """Clock endpoints on a quarter-hour grid."""

    start: OfficeTime
    end: OfficeTime


class Search(Day, Interval):
    """Availability criteria shared with the browser."""

    attendees: PositiveInt


class Booking(Search):
    """A new reservation request, before assignment of identity and status."""

    room_id: str = Field(min_length=1)
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class Reservation(Booking):
    """A persisted reservation; identifiers are never reused."""

    id: str
    status: Status


class Reschedule(Contract):
    """Partial replacement; omitted fields retain their existing values."""

    room_id: Annotated[str, Field(min_length=1)] | SkipJsonSchema[None] = None
    date: OfficeDate | SkipJsonSchema[None] = None
    start: OfficeTime | SkipJsonSchema[None] = None
    end: OfficeTime | SkipJsonSchema[None] = None
    attendees: PositiveInt | SkipJsonSchema[None] = None

    @field_validator("*")
    @classmethod
    def supplied_value(cls, value: str | int | None, info: ValidationInfo) -> str | int:
        """Explicit null is invalid, while an absent field is allowed."""
        if value is None:
            raise ValueError("A supplied field cannot be null.")
        if info.field_name == "date":
            calendar_date.fromisoformat(str(value))
        return value


class ReservationFilter(Day):
    """Optional room restriction on a day's reservations."""

    room_id: str | None = Field(default=None, min_length=1)


class Rooms(Contract):
    """Room list response."""

    rooms: list[Room]


class Availability(Search, Rooms):
    """Available rooms for the exact validated search."""


class Reservations(Contract):
    """Reservation list response including both statuses."""

    reservations: list[Reservation]


class FreeIntervals(Day):
    """Maximal free intervals, unrestricted by the booking duration limit."""

    room_id: str
    intervals: list[Interval]


class ErrorDetail(Contract):
    """Error payload used by all HTTP failures."""

    code: ErrorCode
    message: str
    field: str | None


class ErrorResponse(Contract):
    """Common error envelope."""

    error: ErrorDetail


def validate_interval(interval: Interval) -> None:
    """Enforce ordered endpoints before applying hours and duration rules."""
    if interval.start >= interval.end:
        raise Rejection(ErrorCode.INVALID, "End must be after start.", "end")
    duration = minutes(interval.end) - minutes(interval.start)
    if interval.start < "06:00" or interval.end > "22:00" or not 15 <= duration <= 240:
        raise Rejection(
            ErrorCode.HOURS, "Book 15 minutes to 4 hours between 06:00 and 22:00.", "end"
        )


def minutes(value: str) -> int:
    """Convert a validated office time to minutes since midnight."""
    hour, minute = value.split(":")
    return int(hour) * 60 + int(minute)


def free_intervals(occupied: list[Interval], openings: list[Interval]) -> list[Interval]:
    """Subtract sorted active intervals from continuous effective openings."""
    free = []
    for opening in openings:
        cursor = opening.start
        for interval in occupied:
            if interval.end <= cursor or interval.start >= opening.end:
                continue
            if cursor < interval.start:
                free.append(Interval(start=cursor, end=interval.start))
            cursor = max(cursor, interval.end)
        if cursor < opening.end:
            free.append(Interval(start=cursor, end=opening.end))
    return free


def query_integer(value: str, field: str) -> int:
    """Accept decimal digits only; no floating point or implicit JSON coercion."""
    if not re.fullmatch(r"[0-9]+", value):
        raise Rejection(ErrorCode.INVALID, "Enter a positive integer.", field)
    try:
        return int(value)
    except ValueError as error:
        raise Rejection(ErrorCode.INVALID, "Enter a positive integer.", field) from error
