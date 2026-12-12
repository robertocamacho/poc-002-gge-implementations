"""HTTP routes under /api."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, Response

from .errors import ApiError, invalid_request
from .service import Service
from .validation import (
    check_fields,
    check_query,
    format_minutes,
    parse_date,
    parse_int_param,
    parse_int_value,
    parse_interval,
    parse_json_object,
    parse_opening_intervals,
    parse_reschedule,
    parse_room_id,
    parse_text,
    parse_weekly,
)

router = APIRouter(prefix="/api")


def get_service(request: Request) -> Service:
    service: Service = request.app.state.service
    return service


async def read_body(request: Request) -> bytes:
    return await request.body()


def query(request: Request, names: tuple[str, ...], required: tuple[str, ...]) -> dict[str, str]:
    """Validated query parameters (unknown, repeated, empty and missing ones are errors)."""
    multi = request.query_params.multi_items()
    params = dict(multi)
    check_query(params, multi, names, required)
    return params


@router.get("/rooms")
def list_rooms(request: Request, service: Service = Depends(get_service)) -> dict[str, Any]:
    query(request, (), ())
    return {"rooms": service.list_rooms()}


@router.get("/rooms/{room_id}")
def get_room(
    room_id: str, request: Request, service: Service = Depends(get_service)
) -> dict[str, Any]:
    query(request, (), ())
    return service.get_room(room_id)


@router.post("/rooms", status_code=201)
def create_room(
    body: bytes = Depends(read_body), service: Service = Depends(get_service)
) -> dict[str, Any]:
    data = parse_json_object(body)
    check_fields(data, ("id", "name", "capacity"))
    room_id = parse_room_id(data["id"], "id")
    name = parse_text(data["name"], "name", 80)
    capacity = parse_int_value(data["capacity"], "capacity", 1, 200)
    return service.create_room(room_id, name, capacity)


@router.get("/availability")
def availability(request: Request, service: Service = Depends(get_service)) -> dict[str, Any]:
    params = query(
        request,
        ("date", "start", "end", "attendees"),
        ("date", "start", "end", "attendees"),
    )
    date = parse_date(params["date"], "date")
    start, end = parse_interval(params["start"], params["end"])
    attendees = parse_int_param(params["attendees"], "attendees", 1)
    rooms = service.available_rooms(date, start, end, attendees)
    return {
        "date": date,
        "start": format_minutes(start),
        "end": format_minutes(end),
        "attendees": attendees,
        "rooms": rooms,
    }


@router.get("/rooms/{room_id}/free-intervals")
def free_intervals(
    room_id: str, request: Request, service: Service = Depends(get_service)
) -> dict[str, Any]:
    params = query(request, ("date",), ("date",))
    date = parse_date(params["date"], "date")
    return {
        "room_id": room_id,
        "date": date,
        "intervals": service.free_intervals(room_id, date),
    }


@router.get("/reservations")
def list_reservations(request: Request, service: Service = Depends(get_service)) -> dict[str, Any]:
    params = query(request, ("date", "room_id"), ("date",))
    date = parse_date(params["date"], "date")
    return {"reservations": service.list_reservations(date, params.get("room_id"))}


@router.get("/reservations/{reservation_id}")
def get_reservation(
    reservation_id: str, request: Request, service: Service = Depends(get_service)
) -> dict[str, Any]:
    query(request, (), ())
    return service.get_reservation(reservation_id)


@router.post("/reservations", status_code=201)
def create_reservation(
    body: bytes = Depends(read_body), service: Service = Depends(get_service)
) -> dict[str, Any]:
    data = parse_json_object(body)
    fields = ("room_id", "date", "start", "end", "title", "attendees")
    check_fields(data, fields)
    room_id = data["room_id"]
    if not isinstance(room_id, str) or not room_id:
        raise invalid_request("'room_id' must be a non-empty string.", "room_id")
    date = parse_date(data["date"], "date")
    start, end = parse_interval(data["start"], data["end"])
    title = parse_text(data["title"], "title", 120)
    attendees = parse_int_value(data["attendees"], "attendees", 1)
    return service.create_reservation(room_id, date, start, end, title, attendees)


@router.post("/reservations/{reservation_id}/cancel")
def cancel_reservation(
    reservation_id: str,
    body: bytes = Depends(read_body),
    service: Service = Depends(get_service),
) -> dict[str, Any]:
    data = parse_json_object(body, allow_empty=True)
    check_fields(data, ())
    return service.cancel_reservation(reservation_id)


@router.get("/rooms/{room_id}/schedule")
def get_schedule(
    room_id: str, request: Request, service: Service = Depends(get_service)
) -> dict[str, Any]:
    query(request, (), ())
    return service.get_schedule(room_id)


@router.put("/rooms/{room_id}/schedule")
def put_schedule(
    room_id: str,
    body: bytes = Depends(read_body),
    service: Service = Depends(get_service),
) -> dict[str, Any]:
    data = parse_json_object(body)
    check_fields(data, ("weekly",))
    return service.set_schedule(room_id, parse_weekly(data["weekly"]))


@router.get("/rooms/{room_id}/exceptions")
def list_exceptions(
    room_id: str, request: Request, service: Service = Depends(get_service)
) -> dict[str, Any]:
    query(request, (), ())
    return service.list_exceptions(room_id)


@router.put("/rooms/{room_id}/exceptions/{date}")
def put_exception(
    room_id: str,
    date: str,
    body: bytes = Depends(read_body),
    service: Service = Depends(get_service),
) -> dict[str, Any]:
    data = parse_json_object(body)
    check_fields(data, ("intervals",))
    parse_date(date, "date")
    intervals = parse_opening_intervals(data["intervals"], "intervals")
    return service.set_exception(room_id, date, intervals)


@router.delete("/rooms/{room_id}/exceptions/{date}", status_code=204)
def delete_exception(room_id: str, date: str, service: Service = Depends(get_service)) -> Response:
    parse_date(date, "date")
    service.delete_exception(room_id, date)
    return Response(status_code=204)


@router.patch("/reservations/{reservation_id}")
def reschedule_reservation(
    reservation_id: str,
    body: bytes = Depends(read_body),
    service: Service = Depends(get_service),
) -> dict[str, Any]:
    changes = parse_reschedule(parse_json_object(body))
    return service.reschedule_reservation(reservation_id, changes)


@router.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
def unknown_api_path(path: str) -> None:
    raise ApiError(404, "not_found", "The requested resource does not exist.")
