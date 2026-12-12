"""Use cases of the application. Each public method is one atomic operation.

Rule order for failures: request validation (done earlier, at the boundary), room-independent slot
rules (06:00-22:00 window, duration), existence of the referenced room, the room's opening on the
date, capacity, and finally conflicts. A rejected request rolls its transaction back, so it
changes nothing.
"""

from dataclasses import dataclass, replace

from backend.domain import (
    Reservation,
    ReservationStatus,
    Room,
    Slot,
    check_capacity,
    check_slot_rules,
    check_within_opening,
    free_intervals,
    is_free,
)
from backend.errors import AppError, ErrorCode, invalid_request
from backend.store import Session, Store
from backend.validation import AvailabilityQuery, NewReservation, NewRoom, ReservationChange


@dataclass(frozen=True)
class FreeIntervals:
    """A room's maximal free slots on a date, chronological."""

    room_id: str
    date: str
    intervals: list[Slot]


def require_room(session: Session, room_id: str, field: str | None) -> Room:
    """Return the room or raise `room_not_found` naming `field` (None for a path parameter)."""
    room = session.find_room(room_id)
    if room is None:
        raise AppError(ErrorCode.ROOM_NOT_FOUND, f"The room {room_id!r} does not exist.", field)
    return room


def _apply_change(current: Reservation, change: ReservationChange) -> Reservation:
    """Return the reservation as it would be after `change`; `invalid_request` if start >= end."""
    start = current.slot.start if change.start is None else change.start
    end = current.slot.end if change.end is None else change.end
    if start >= end:
        raise invalid_request("end must be after start.", "end")
    return replace(
        current,
        room_id=change.room_id or current.room_id,
        date=change.date or current.date,
        slot=Slot(start, end),
        attendees=change.attendees or current.attendees,
    )


def _require_reservation(session: Session, reservation_id: str) -> Reservation:
    reservation = session.find_reservation(reservation_id)
    if reservation is None:
        raise AppError(ErrorCode.RESERVATION_NOT_FOUND, "The reservation does not exist.")
    return reservation


def _check_placement(
    session: Session,
    room: Room,
    date: str,
    slot: Slot,
    attendees: int,
    ignored_reservation_id: str | None,
) -> None:
    """Room-dependent booking rules shared by booking and rescheduling."""
    check_within_opening(session.calendar(room.id), date, slot)
    check_capacity(room, attendees)
    others = (r for r in session.reservations_on(date, room.id) if r.id != ignored_reservation_id)
    if not is_free(slot, others):
        raise AppError(
            ErrorCode.RESERVATION_CONFLICT, "The room is already booked during part of that time."
        )


class ReservationService:
    """Rooms, availability and reservations on top of a `Store`."""

    def __init__(self, store: Store) -> None:
        """Bind the service to its store."""
        self._store = store

    def list_rooms(self) -> list[Room]:
        """All rooms sorted by id."""
        with self._store.read() as session:
            return session.list_rooms()

    def get_room(self, room_id: str) -> Room:
        """One room; `room_not_found` (no field) when unknown."""
        with self._store.read() as session:
            return require_room(session, room_id, None)

    def register_room(self, new: NewRoom) -> Room:
        """Register a room; `room_exists` if the id is taken."""
        room = Room(id=new.id, name=new.name, capacity=new.capacity)
        with self._store.write() as session:
            if session.find_room(room.id) is not None:
                raise AppError(ErrorCode.ROOM_EXISTS, f"The room id {room.id} is taken.", "id")
            session.add_room(room)
        return room

    def find_available_rooms(self, query: AvailabilityQuery) -> list[Room]:
        """Rooms big enough for the group with no active reservation overlapping the slot."""
        check_slot_rules(query.slot)
        with self._store.read() as session:
            booked = session.reservations_on(query.date)
            rooms = session.list_rooms()
            calendars = session.calendars()
        return [
            room
            for room in rooms
            if room.capacity >= query.attendees
            and calendars[room.id].is_open_for(query.date, query.slot)
            and is_free(query.slot, (r for r in booked if r.room_id == room.id))
        ]

    def free_intervals(self, room_id: str, date: str) -> FreeIntervals:
        """Maximal free slots of an existing room within opening hours on a date."""
        with self._store.read() as session:
            require_room(session, room_id, None)
            booked = session.reservations_on(date, room_id)
            opening = session.calendar(room_id).opening_on(date)
        return FreeIntervals(room_id, date, free_intervals(opening, booked))

    def list_reservations(self, date: str, room_id: str | None) -> list[Reservation]:
        """Reservations of both statuses on a date, optionally for one existing room."""
        with self._store.read() as session:
            if room_id is not None:
                require_room(session, room_id, "room_id")
            return session.reservations_on(date, room_id)

    def get_reservation(self, reservation_id: str) -> Reservation:
        """One reservation; `reservation_not_found` when unknown."""
        with self._store.read() as session:
            return _require_reservation(session, reservation_id)

    def book(self, new: NewReservation) -> Reservation:
        """Create an active reservation unless a booking rule forbids it."""
        check_slot_rules(new.slot)
        with self._store.write() as session:
            room = require_room(session, new.room_id, "room_id")
            _check_placement(session, room, new.date, new.slot, new.attendees, None)
            reservation = Reservation(
                id=session.next_reservation_id(),
                room_id=room.id,
                date=new.date,
                slot=new.slot,
                title=new.title,
                attendees=new.attendees,
                status=ReservationStatus.ACTIVE,
            )
            session.add_reservation(reservation)
        return reservation

    def reschedule(self, reservation_id: str, change: ReservationChange) -> Reservation:
        """Move or resize an active reservation; it must satisfy every booking rule.

        The reservation never conflicts with its own previous time. A rejected change leaves it
        exactly as it was.
        """
        with self._store.write() as session:
            current = _require_reservation(session, reservation_id)
            if current.status is ReservationStatus.CANCELLED:
                raise AppError(
                    ErrorCode.RESERVATION_CANCELLED,
                    "A cancelled reservation cannot be rescheduled.",
                )
            target = _apply_change(current, change)
            check_slot_rules(target.slot)
            room = require_room(session, target.room_id, "room_id")
            _check_placement(session, room, target.date, target.slot, target.attendees, current.id)
            session.update_reservation(target)
        return target

    def cancel(self, reservation_id: str) -> Reservation:
        """Cancel a reservation; cancelling an already cancelled one succeeds unchanged."""
        with self._store.write() as session:
            reservation = _require_reservation(session, reservation_id)
            if reservation.status is ReservationStatus.CANCELLED:
                return reservation
            session.mark_cancelled(reservation_id)
        return replace(reservation, status=ReservationStatus.CANCELLED)
