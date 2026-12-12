"""API error type and the JSON error envelope."""

from __future__ import annotations

from fastapi.responses import JSONResponse


class ApiError(Exception):
    """An error that maps onto the documented error response."""

    def __init__(self, status: int, code: str, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.field = field

    def to_response(self) -> JSONResponse:
        body = {"error": {"code": self.code, "message": self.message, "field": self.field}}
        return JSONResponse(body, status_code=self.status)


def invalid_request(message: str, field: str | None = None) -> ApiError:
    return ApiError(422, "invalid_request", message, field)


def outside_opening_hours(message: str, field: str = "end") -> ApiError:
    return ApiError(422, "outside_opening_hours", message, field)


def capacity_exceeded(capacity: int) -> ApiError:
    return ApiError(
        422,
        "capacity_exceeded",
        f"The number of attendees exceeds the room capacity of {capacity}.",
        "attendees",
    )


def room_exists(room_id: str) -> ApiError:
    return ApiError(409, "room_exists", f"A room with id '{room_id}' already exists.", "id")


def reservation_conflict() -> ApiError:
    return ApiError(
        409,
        "reservation_conflict",
        "The room already has an active reservation that overlaps this time.",
        None,
    )


def room_not_found(field: str | None = "room_id") -> ApiError:
    return ApiError(404, "room_not_found", "The requested room does not exist.", field)


def reservation_not_found() -> ApiError:
    return ApiError(404, "reservation_not_found", "The requested reservation does not exist.", None)


def exception_not_found() -> ApiError:
    return ApiError(404, "exception_not_found", "The requested exception does not exist.", None)


def reservation_cancelled() -> ApiError:
    return ApiError(
        409, "reservation_cancelled", "A cancelled reservation cannot be rescheduled.", None
    )


def opening_conflict() -> ApiError:
    return ApiError(
        409,
        "opening_conflict",
        "The change would leave an active reservation outside the room's opening hours.",
        None,
    )
