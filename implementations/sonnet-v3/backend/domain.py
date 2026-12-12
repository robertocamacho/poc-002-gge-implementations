"""Domain model and rules: rooms, reservations, time slots, opening hours, overlap.

Times of day are minutes since midnight in the office's local time (America/Lima, no DST), so no
time-zone arithmetic exists anywhere. A `Slot` is the half-open interval `[start, end)`.
This module is the single owner of what "overlaps", "is open" and "is free" mean.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date as calendar_date
from enum import StrEnum

from backend.errors import AppError, ErrorCode

DEFAULT_OPENING_MINUTE = 8 * 60
DEFAULT_CLOSING_MINUTE = 20 * 60
WINDOW_START_MINUTE = 6 * 60
WINDOW_END_MINUTE = 22 * 60
MIN_DURATION_MINUTES = 15
MAX_DURATION_MINUTES = 4 * 60
MAX_ROOM_CAPACITY = 200


class ReservationStatus(StrEnum):
    """Lifecycle of a reservation; only `ACTIVE` reservations block a room."""

    ACTIVE = "active"
    CANCELLED = "cancelled"


def format_minute(minute: int) -> str:
    """Render minutes since midnight as zero-padded `HH:MM`."""
    return f"{minute // 60:02d}:{minute % 60:02d}"


@dataclass(frozen=True)
class Slot:
    """Half-open interval `[start, end)` of minutes since midnight within one date."""

    start: int
    end: int

    def overlaps(self, other: "Slot") -> bool:
        """Return True when the intervals share time; touching endpoints do not overlap."""
        return self.start < other.end and other.start < self.end

    @property
    def minutes(self) -> int:
        """Length of the interval in minutes."""
        return self.end - self.start


# Outer bounds of every opening interval, reservation and availability query.
OPENING_WINDOW = Slot(WINDOW_START_MINUTE, WINDOW_END_MINUTE)
DEFAULT_OPENING = Slot(DEFAULT_OPENING_MINUTE, DEFAULT_CLOSING_MINUTE)


class Weekday(StrEnum):
    """Days of the week in calendar order; values are the wire names."""

    MONDAY = "monday"
    TUESDAY = "tuesday"
    WEDNESDAY = "wednesday"
    THURSDAY = "thursday"
    FRIDAY = "friday"
    SATURDAY = "saturday"
    SUNDAY = "sunday"

    @classmethod
    def of_date(cls, iso_date: str) -> "Weekday":
        """Weekday of an ISO `YYYY-MM-DD` office-local date."""
        return list(cls)[calendar_date.fromisoformat(iso_date).weekday()]


Opening = tuple[Slot, ...]


def merge_touching(slots: Iterable[Slot]) -> Opening:
    """Sort slots and join those that touch or overlap into continuous intervals."""
    merged: list[Slot] = []
    for slot in sorted(slots, key=lambda s: s.start):
        if merged and slot.start <= merged[-1].end:
            merged[-1] = Slot(merged[-1].start, max(merged[-1].end, slot.end))
        else:
            merged.append(slot)
    return tuple(merged)


@dataclass(frozen=True)
class WeeklySchedule:
    """Opening intervals for every weekday; a weekday without intervals is closed."""

    days: Mapping[Weekday, Opening]

    def on(self, weekday: Weekday) -> Opening:
        """Return the opening intervals of one weekday."""
        return self.days[weekday]


DEFAULT_SCHEDULE = WeeklySchedule({day: (DEFAULT_OPENING,) for day in Weekday})


@dataclass(frozen=True)
class RoomCalendar:
    """A room's weekly schedule plus the per-date exceptions that override it."""

    weekly: WeeklySchedule = DEFAULT_SCHEDULE
    exceptions: Mapping[str, Opening] = field(default_factory=dict)

    def opening_on(self, iso_date: str) -> Opening:
        """Effective opening of a date as continuous intervals: the exception, else the weekday."""
        if iso_date in self.exceptions:
            return merge_touching(self.exceptions[iso_date])
        return merge_touching(self.weekly.on(Weekday.of_date(iso_date)))

    def is_open_for(self, iso_date: str, slot: Slot) -> bool:
        """Return True when the whole slot lies within the effective opening of the date."""
        return any(o.start <= slot.start and slot.end <= o.end for o in self.opening_on(iso_date))


@dataclass(frozen=True)
class Room:
    """A registered meeting room. Rooms are immutable once registered."""

    id: str
    name: str
    capacity: int


@dataclass(frozen=True)
class Reservation:
    """A booking of one room for a slot on a date (ISO `YYYY-MM-DD`, office-local)."""

    id: str
    room_id: str
    date: str
    slot: Slot
    title: str
    attendees: int
    status: ReservationStatus


def check_slot_rules(slot: Slot) -> None:
    """Reject a slot outside the 06:00-22:00 window or violating the duration limits.

    These rules do not depend on the room; the room's own opening is checked by
    `check_within_opening`.
    """
    if slot.start < OPENING_WINDOW.start:
        raise AppError(
            ErrorCode.OUTSIDE_OPENING_HOURS,
            f"The start time must not be before the earliest opening time {format_minute(WINDOW_START_MINUTE)}.",
            "start",
        )
    if slot.end > OPENING_WINDOW.end:
        raise AppError(
            ErrorCode.OUTSIDE_OPENING_HOURS,
            f"The end time must not be after the latest closing time {format_minute(WINDOW_END_MINUTE)}.",
            "end",
        )
    if slot.minutes < MIN_DURATION_MINUTES or slot.minutes > MAX_DURATION_MINUTES:
        raise AppError(
            ErrorCode.OUTSIDE_OPENING_HOURS,
            "A reservation must last between 15 minutes and 4 hours.",
            "end",
        )


def check_within_opening(calendar: RoomCalendar, iso_date: str, slot: Slot) -> None:
    """Reject a slot that is not entirely inside the room's effective opening on the date."""
    if calendar.is_open_for(iso_date, slot):
        return
    opening = calendar.opening_on(iso_date)
    starts_open = any(o.start <= slot.start < o.end for o in opening)
    raise AppError(
        ErrorCode.OUTSIDE_OPENING_HOURS,
        "The room is not open for the whole requested time on that date.",
        "end" if starts_open else "start",
    )


def check_capacity(room: Room, attendees: int) -> None:
    """Reject more attendees than the room holds."""
    if attendees > room.capacity:
        raise AppError(
            ErrorCode.CAPACITY_EXCEEDED,
            f"The room {room.id} holds at most {room.capacity} attendees.",
            "attendees",
        )


def active_slots(reservations: Iterable[Reservation]) -> list[Slot]:
    """Slots of the active reservations only; cancelled reservations block nothing."""
    return [r.slot for r in reservations if r.status is ReservationStatus.ACTIVE]


def is_free(slot: Slot, reservations: Iterable[Reservation]) -> bool:
    """Return True when no active reservation in `reservations` overlaps `slot`."""
    return not any(slot.overlaps(booked) for booked in active_slots(reservations))


def free_intervals(opening: Opening, reservations: Iterable[Reservation]) -> list[Slot]:
    """Maximal free slots within `opening` (continuous intervals) given a room's reservations."""
    booked = sorted(active_slots(reservations), key=lambda s: s.start)
    free: list[Slot] = []
    for interval in opening:
        cursor = interval.start
        for slot in booked:
            if slot.end <= cursor or slot.start >= interval.end:
                continue
            if slot.start > cursor:
                free.append(Slot(cursor, slot.start))
            cursor = max(cursor, slot.end)
        if cursor < interval.end:
            free.append(Slot(cursor, interval.end))
    return free


def has_opening_conflict(calendar: RoomCalendar, reservations: Iterable[Reservation]) -> bool:
    """Return True when an active reservation would lie outside the effective opening."""
    return any(
        not calendar.is_open_for(r.date, r.slot)
        for r in reservations
        if r.status is ReservationStatus.ACTIVE
    )
