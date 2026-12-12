"""Same-origin HTTP boundary and built frontend hosting."""

import logging
import os
import sqlite3
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from app.domain import (
    Availability,
    Booking,
    Contract,
    Day,
    ErrorCode,
    FreeIntervals,
    Rejection,
    Reschedule,
    Reservation,
    ReservationFilter,
    Reservations,
    Room,
    Rooms,
    Search,
)
from app.opening import CalendarException, ExceptionBody, Exceptions, Schedule, ScheduleBody
from app.store import Store
from app.validation import (
    booking_body,
    cancel_body,
    exception_body,
    query_dependency,
    reschedule_body,
    room_body,
    schedule_body,
    validate,
)

ROOT = Path(__file__).resolve().parent.parent


def failure(error: Rejection) -> JSONResponse:
    """Return the exact error envelope without storage details or request values."""
    return JSONResponse(
        status_code=error.status,
        content={
            "error": {
                "code": error.code.value,
                "message": error.message,
                "field": error.field,
            }
        },
    )


def create_app(data_dir: Path | None = None) -> FastAPI:
    """Create a local application with isolated, durable state under data_dir."""
    application = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    store = Store(
        data_dir or Path(os.environ.get("DATA_DIR", "./data")), ROOT / "fixtures/seed.json"
    )
    application.state.store = store
    install_errors(application)
    install_routes(application, store)
    install_evolution_routes(application, store)
    dist = ROOT / "frontend/dist"
    if (dist / "assets").is_dir():
        application.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @application.get("/", response_class=FileResponse)
    def index() -> FileResponse:
        return FileResponse(dist / "index.html")

    return application


def install_errors(application: FastAPI) -> None:
    """Centralize controlled and unexpected failures and origin enforcement."""

    @application.middleware("http")
    async def protect_origin(request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("origin")
            expected = f"{request.url.scheme}://{request.url.netloc}"
            if (origin is not None and origin != expected) or request.headers.get(
                "sec-fetch-site"
            ) == "cross-site":
                return failure(
                    Rejection(
                        ErrorCode.FOREIGN_ORIGIN,
                        "Cross-origin changes are not allowed.",
                        status=403,
                    )
                )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        )
        return response

    @application.exception_handler(Rejection)
    async def rejected(request: Request, error: Rejection) -> JSONResponse:
        return failure(error)

    @application.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException) -> JSONResponse:
        code = ErrorCode.METHOD if error.status_code == 405 else ErrorCode.NOT_FOUND
        return failure(
            Rejection(code, "The requested endpoint is unavailable.", status=error.status_code)
        )

    @application.exception_handler(sqlite3.Error)
    async def storage_error(request: Request, error: sqlite3.Error) -> JSONResponse:
        logging.getLogger(__name__).error("SQLite operation failed: %s", type(error).__name__)
        return failure(
            Rejection(
                ErrorCode.UNAVAILABLE, "Storage is unavailable. Please try again.", status=503
            )
        )

    @application.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception) -> JSONResponse:
        logging.getLogger(__name__).error(
            "Unexpected application failure: %s", type(error).__name__
        )
        return failure(Rejection(ErrorCode.INTERNAL, "An unexpected error occurred.", status=500))


def install_routes(application: FastAPI, store: Store) -> None:
    """Bind exact exchange contracts to persistence operations."""
    no_query = Depends(query_dependency(Contract))

    @application.get("/api/rooms", dependencies=[no_query])
    def rooms() -> Rooms:
        return Rooms(rooms=store.rooms())

    @application.post("/api/rooms", status_code=201, dependencies=[no_query])
    def register(room: Annotated[Room, Depends(room_body)]) -> Room:
        return store.register(room)

    @application.get("/api/rooms/{room_id}", dependencies=[no_query])
    def room(room_id: str) -> Room:
        return store.room(room_id)

    @application.get("/api/availability")
    def availability(search: Annotated[Search, Depends(query_dependency(Search))]) -> Availability:
        return Availability(**search.model_dump(), rooms=store.availability(search))

    @application.get("/api/rooms/{room_id}/free-intervals")
    def free(room_id: str, day: Annotated[Day, Depends(query_dependency(Day))]) -> FreeIntervals:
        return FreeIntervals(
            room_id=room_id, date=day.date, intervals=store.free(room_id, day.date)
        )

    @application.get("/api/reservations")
    def reservations(
        filters: Annotated[ReservationFilter, Depends(query_dependency(ReservationFilter))],
    ) -> Reservations:
        return Reservations(reservations=store.reservations(filters.date, filters.room_id))

    @application.post("/api/reservations", status_code=201, dependencies=[no_query])
    def book(booking: Annotated[Booking, Depends(booking_body)]) -> Reservation:
        return store.book(booking)

    @application.get("/api/reservations/{reservation_id}", dependencies=[no_query])
    def reservation(reservation_id: str) -> Reservation:
        return store.reservation(reservation_id)

    @application.post(
        "/api/reservations/{reservation_id}/cancel", dependencies=[no_query, Depends(cancel_body)]
    )
    def cancel(reservation_id: str) -> Reservation:
        return store.cancel(reservation_id)


def install_evolution_routes(application: FastAPI, store: Store) -> None:
    """Expose schedule, exception and rescheduling contracts with exact query fields."""
    no_query = Depends(query_dependency(Contract))

    @application.get("/api/rooms/{room_id}/schedule", dependencies=[no_query])
    def schedule(room_id: str) -> Schedule:
        return store.schedule(room_id)

    @application.put("/api/rooms/{room_id}/schedule", dependencies=[no_query])
    def save_schedule(
        room_id: str, value: Annotated[ScheduleBody, Depends(schedule_body)]
    ) -> Schedule:
        return store.save_schedule(room_id, value)

    @application.get("/api/rooms/{room_id}/exceptions", dependencies=[no_query])
    def exceptions(room_id: str) -> Exceptions:
        return Exceptions(room_id=room_id, exceptions=store.exceptions(room_id))

    @application.put("/api/rooms/{room_id}/exceptions/{date}", dependencies=[no_query])
    def save_exception(
        room_id: str, date: str, value: Annotated[ExceptionBody, Depends(exception_body)]
    ) -> CalendarException:
        day = validate(Day, {"date": date})
        return store.save_exception(room_id, day.date, value)

    @application.delete(
        "/api/rooms/{room_id}/exceptions/{date}", status_code=204, dependencies=[no_query]
    )
    def delete_exception(room_id: str, date: str) -> Response:
        day = validate(Day, {"date": date})
        store.delete_exception(room_id, day.date)
        return Response(status_code=204)

    @application.patch("/api/reservations/{reservation_id}", dependencies=[no_query])
    def reschedule(
        reservation_id: str, changes: Annotated[Reschedule, Depends(reschedule_body)]
    ) -> Reservation:
        return store.reschedule(reservation_id, changes)
