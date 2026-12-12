"""Use cases for room schedules and calendar exceptions.

A change is accepted only if every active reservation of the room still lies within the room's
effective opening afterwards; otherwise `opening_conflict` is raised and nothing is stored.
"""

from dataclasses import dataclass, replace

from backend.domain import (
    Opening,
    Reservation,
    RoomCalendar,
    WeeklySchedule,
    has_opening_conflict,
)
from backend.errors import AppError, ErrorCode
from backend.service import require_room
from backend.store import Store


@dataclass(frozen=True)
class CalendarException:
    """The opening intervals that replace the weekly schedule on one date."""

    date: str
    intervals: Opening


def _reject_if_reservations_outside(
    calendar: RoomCalendar, reservations: list[Reservation]
) -> None:
    if has_opening_conflict(calendar, reservations):
        raise AppError(
            ErrorCode.OPENING_CONFLICT,
            "An active reservation of this room would lie outside its opening hours.",
        )


class ScheduleService:
    """Weekly schedules and calendar exceptions of rooms on top of a `Store`."""

    def __init__(self, store: Store) -> None:
        """Bind the service to its store."""
        self._store = store

    def get_schedule(self, room_id: str) -> WeeklySchedule:
        """Return the weekly schedule of an existing room (the default one if never configured)."""
        with self._store.read() as session:
            require_room(session, room_id, None)
            return session.weekly_schedule(room_id)

    def set_schedule(self, room_id: str, weekly: WeeklySchedule) -> WeeklySchedule:
        """Replace a room's weekly schedule unless an active reservation would fall outside it."""
        with self._store.write() as session:
            require_room(session, room_id, None)
            calendar = replace(session.calendar(room_id), weekly=weekly)
            _reject_if_reservations_outside(calendar, session.active_reservations_of(room_id))
            session.save_weekly_schedule(room_id, weekly)
        return weekly

    def list_exceptions(self, room_id: str) -> list[CalendarException]:
        """Return a room's calendar exceptions sorted by date."""
        with self._store.read() as session:
            require_room(session, room_id, None)
            return [CalendarException(d, o) for d, o in session.exceptions(room_id).items()]

    def set_exception(self, room_id: str, date: str, intervals: Opening) -> CalendarException:
        """Create or replace the exception of a date unless a reservation would fall outside."""
        with self._store.write() as session:
            require_room(session, room_id, None)
            calendar = session.calendar(room_id)
            changed = replace(calendar, exceptions={**calendar.exceptions, date: intervals})
            _reject_if_reservations_outside(changed, session.active_reservations_of(room_id, date))
            session.save_exception(room_id, date, intervals)
        return CalendarException(date, intervals)

    def delete_exception(self, room_id: str, date: str) -> None:
        """Remove the exception of a date so the weekly schedule applies again."""
        with self._store.write() as session:
            require_room(session, room_id, None)
            calendar = session.calendar(room_id)
            if date not in calendar.exceptions:
                raise AppError(
                    ErrorCode.EXCEPTION_NOT_FOUND, "The room has no exception on that date."
                )
            remaining = {d: o for d, o in calendar.exceptions.items() if d != date}
            changed = replace(calendar, exceptions=remaining)
            _reject_if_reservations_outside(changed, session.active_reservations_of(room_id, date))
            session.delete_exception(room_id, date)
