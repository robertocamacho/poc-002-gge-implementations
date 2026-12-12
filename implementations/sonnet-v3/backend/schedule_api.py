"""HTTP routes for room schedules and calendar exceptions (`/api/rooms/{room_id}/...`)."""

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from backend.api import Body, SlotOut, query_items, slot_out
from backend.domain import Weekday, WeeklySchedule
from backend.schedule_service import CalendarException, ScheduleService
from backend.schedule_validation import parse_exception_body, parse_schedule_body
from backend.validation import parse_date, parse_query


class ScheduleOut(BaseModel):
    """Wire format of a room's weekly schedule: all seven weekdays."""

    room_id: str
    weekly: dict[str, list[SlotOut]]


class ExceptionOut(BaseModel):
    """Wire format of one calendar exception."""

    date: str
    intervals: list[SlotOut]


class ExceptionsOut(BaseModel):
    """Response of `GET /api/rooms/{room_id}/exceptions`."""

    room_id: str
    exceptions: list[ExceptionOut]


def _schedule_out(room_id: str, schedule: WeeklySchedule) -> ScheduleOut:
    return ScheduleOut(
        room_id=room_id,
        weekly={day.value: [slot_out(s) for s in schedule.on(day)] for day in Weekday},
    )


def _exception_out(exception: CalendarException) -> ExceptionOut:
    return ExceptionOut(date=exception.date, intervals=[slot_out(s) for s in exception.intervals])


def build_schedule_router(service: ScheduleService) -> APIRouter:
    """Create the schedule and exception routes bound to a service."""
    router = APIRouter(prefix="/api/rooms/{room_id}")

    @router.get("/schedule")
    def get_schedule(room_id: str, request: Request) -> ScheduleOut:
        parse_query(query_items(request), [], [])
        return _schedule_out(room_id, service.get_schedule(room_id))

    @router.put("/schedule")
    def put_schedule(room_id: str, raw: Body) -> ScheduleOut:
        weekly = parse_schedule_body(raw)
        return _schedule_out(room_id, service.set_schedule(room_id, weekly))

    @router.get("/exceptions")
    def list_exceptions(room_id: str, request: Request) -> ExceptionsOut:
        parse_query(query_items(request), [], [])
        found = service.list_exceptions(room_id)
        return ExceptionsOut(room_id=room_id, exceptions=[_exception_out(e) for e in found])

    @router.put("/exceptions/{date}")
    def put_exception(room_id: str, date: str, raw: Body) -> ExceptionOut:
        valid_date = parse_date(date, "date")
        intervals = parse_exception_body(raw)
        return _exception_out(service.set_exception(room_id, valid_date, intervals))

    @router.delete("/exceptions/{date}", status_code=204)
    def delete_exception(room_id: str, date: str, request: Request) -> Response:
        parse_query(query_items(request), [], [])
        service.delete_exception(room_id, parse_date(date, "date"))
        return Response(status_code=204)

    return router
