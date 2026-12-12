"""Weekly and date-specific opening contracts and pure interval operations."""

from datetime import date as calendar_date
from typing import Literal

from pydantic import field_validator

from app.domain import Contract, Day, Interval

Weekday = Literal["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
WEEKDAYS: tuple[Weekday, ...] = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)


def ordered_openings(intervals: list[Interval]) -> list[Interval]:
    """Require sorted, non-overlapping quarter-hour intervals within 06:00–22:00."""
    previous = "06:00"
    for interval in intervals:
        if not previous <= interval.start < interval.end <= "22:00":
            raise ValueError("Opening intervals must be ordered and non-overlapping.")
        previous = interval.end
    return intervals


class Weekly(Contract):
    """All seven weekdays are mandatory; an empty day is closed."""

    monday: list[Interval]
    tuesday: list[Interval]
    wednesday: list[Interval]
    thursday: list[Interval]
    friday: list[Interval]
    saturday: list[Interval]
    sunday: list[Interval]

    _ordered = field_validator("*")(ordered_openings)

    def on(self, date: str) -> list[Interval]:
        """Select the weekday without consulting machine time or locale."""
        return getattr(self, WEEKDAYS[calendar_date.fromisoformat(date).weekday()])


class ScheduleBody(Contract):
    """Replacement weekly schedule."""

    weekly: Weekly


class Schedule(ScheduleBody):
    """Effective stored or default weekly schedule for a room."""

    room_id: str


class ExceptionBody(Contract):
    """Replacement opening for a single date, including an all-day closure."""

    intervals: list[Interval]
    _ordered = field_validator("intervals")(ordered_openings)


class CalendarException(ExceptionBody, Day):
    """One dated override of the weekly schedule."""


class Exceptions(Contract):
    """Date-ordered exception list."""

    room_id: str
    exceptions: list[CalendarException]


def default_weekly() -> Weekly:
    """Return independent default intervals for an unconfigured room."""
    return Weekly.model_validate({day: [{"start": "08:00", "end": "20:00"}] for day in WEEKDAYS})


def merge_touching(intervals: list[Interval]) -> list[Interval]:
    """Merge touching ordered openings without changing their stored representation."""
    merged: list[Interval] = []
    for interval in intervals:
        if merged and merged[-1].end == interval.start:
            merged[-1] = Interval(start=merged[-1].start, end=interval.end)
        else:
            merged.append(interval)
    return merged


def is_open(interval: Interval, openings: list[Interval]) -> bool:
    """Check whether the interval fits wholly in one continuous effective opening."""
    return any(
        span.start <= interval.start and interval.end <= span.end
        for span in merge_touching(openings)
    )
