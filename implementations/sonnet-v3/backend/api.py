"""HTTP layer: routes under `/api`, wire formats and the mapping of error codes to statuses.

Handlers parse and validate raw input with `backend.validation`, delegate to the service and
serialize domain objects into the exact field sets of the public contract.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from backend.domain import Reservation, Room, Slot, format_minute
from backend.errors import ErrorCode
from backend.service import FreeIntervals, ReservationService
from backend.validation import (
    date_query,
    parse_availability_query,
    parse_empty_body,
    parse_json_object,
    parse_new_reservation,
    parse_new_room,
    parse_query,
    parse_reference,
    parse_reservation_change,
)

STATUS_BY_CODE: dict[ErrorCode, int] = {
    ErrorCode.INVALID_REQUEST: 422,
    ErrorCode.OUTSIDE_OPENING_HOURS: 422,
    ErrorCode.CAPACITY_EXCEEDED: 422,
    ErrorCode.ROOM_EXISTS: 409,
    ErrorCode.RESERVATION_CONFLICT: 409,
    ErrorCode.OPENING_CONFLICT: 409,
    ErrorCode.RESERVATION_CANCELLED: 409,
    ErrorCode.ROOM_NOT_FOUND: 404,
    ErrorCode.RESERVATION_NOT_FOUND: 404,
    ErrorCode.EXCEPTION_NOT_FOUND: 404,
    ErrorCode.FORBIDDEN_ORIGIN: 403,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.METHOD_NOT_ALLOWED: 405,
    ErrorCode.INTERNAL_ERROR: 500,
}


class RoomOut(BaseModel):
    """Wire format of a room."""

    id: str
    name: str
    capacity: int


class ReservationOut(BaseModel):
    """Wire format of a reservation."""

    id: str
    room_id: str
    date: str
    start: str
    end: str
    title: str
    attendees: int
    status: str


class SlotOut(BaseModel):
    """Wire format of a time interval."""

    start: str
    end: str


class RoomsOut(BaseModel):
    """Response of `GET /api/rooms`."""

    rooms: list[RoomOut]


class AvailabilityOut(BaseModel):
    """Response of `GET /api/availability`."""

    date: str
    start: str
    end: str
    attendees: int
    rooms: list[RoomOut]


class FreeIntervalsOut(BaseModel):
    """Response of `GET /api/rooms/{room_id}/free-intervals`."""

    room_id: str
    date: str
    intervals: list[SlotOut]


class ReservationsOut(BaseModel):
    """Response of `GET /api/reservations`."""

    reservations: list[ReservationOut]


def _room_out(room: Room) -> RoomOut:
    return RoomOut(id=room.id, name=room.name, capacity=room.capacity)


def slot_out(slot: Slot) -> SlotOut:
    """Serialize a slot as `{"start", "end"}` (`HH:MM`)."""
    return SlotOut(start=format_minute(slot.start), end=format_minute(slot.end))


def _reservation_out(reservation: Reservation) -> ReservationOut:
    return ReservationOut(
        id=reservation.id,
        room_id=reservation.room_id,
        date=reservation.date,
        start=format_minute(reservation.slot.start),
        end=format_minute(reservation.slot.end),
        title=reservation.title,
        attendees=reservation.attendees,
        status=reservation.status.value,
    )


def _free_intervals_out(free: FreeIntervals) -> FreeIntervalsOut:
    return FreeIntervalsOut(
        room_id=free.room_id, date=free.date, intervals=[slot_out(s) for s in free.intervals]
    )


async def _body(request: Request) -> bytes:
    return await request.body()


Body = Annotated[bytes, Depends(_body)]


def query_items(request: Request) -> list[tuple[str, str]]:
    """Return the raw query parameters, repeats included, for boundary validation."""
    return request.query_params.multi_items()


def build_router(service: ReservationService) -> APIRouter:
    """Create the `/api` router bound to a service."""
    router = APIRouter(prefix="/api")

    @router.get("/rooms")
    def list_rooms(request: Request) -> RoomsOut:
        parse_query(query_items(request), [], [])
        return RoomsOut(rooms=[_room_out(r) for r in service.list_rooms()])

    @router.get("/rooms/{room_id}")
    def get_room(room_id: str, request: Request) -> RoomOut:
        parse_query(query_items(request), [], [])
        return _room_out(service.get_room(room_id))

    @router.post("/rooms", status_code=201)
    def register_room(raw: Body) -> RoomOut:
        new = parse_new_room(parse_json_object(raw))
        return _room_out(service.register_room(new))

    @router.get("/availability")
    def availability(request: Request) -> AvailabilityOut:
        query = parse_availability_query(query_items(request))
        rooms = service.find_available_rooms(query)
        return AvailabilityOut(
            date=query.date,
            start=format_minute(query.slot.start),
            end=format_minute(query.slot.end),
            attendees=query.attendees,
            rooms=[_room_out(r) for r in rooms],
        )

    @router.get("/rooms/{room_id}/free-intervals")
    def free_intervals(room_id: str, request: Request) -> FreeIntervalsOut:
        date, _ = date_query(query_items(request))
        return _free_intervals_out(service.free_intervals(room_id, date))

    @router.get("/reservations")
    def list_reservations(request: Request) -> ReservationsOut:
        date, params = date_query(query_items(request), ["room_id"])
        room_id = parse_reference(params["room_id"], "room_id") if "room_id" in params else None
        found = service.list_reservations(date, room_id)
        return ReservationsOut(reservations=[_reservation_out(r) for r in found])

    @router.get("/reservations/{reservation_id}")
    def get_reservation(reservation_id: str, request: Request) -> ReservationOut:
        parse_query(query_items(request), [], [])
        return _reservation_out(service.get_reservation(reservation_id))

    @router.post("/reservations", status_code=201)
    def book(raw: Body) -> ReservationOut:
        new = parse_new_reservation(parse_json_object(raw))
        return _reservation_out(service.book(new))

    @router.patch("/reservations/{reservation_id}")
    def reschedule(reservation_id: str, request: Request, raw: Body) -> ReservationOut:
        parse_query(query_items(request), [], [])
        change = parse_reservation_change(parse_json_object(raw))
        return _reservation_out(service.reschedule(reservation_id, change))

    @router.post("/reservations/{reservation_id}/cancel")
    def cancel(reservation_id: str, request: Request, raw: Body) -> ReservationOut:
        parse_query(query_items(request), [], [])
        parse_empty_body(raw)
        return _reservation_out(service.cancel(reservation_id))

    return router
