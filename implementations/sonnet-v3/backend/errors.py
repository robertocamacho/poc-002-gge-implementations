"""Controlled error outcomes shared by every backend layer.

Domain and validation code raise `AppError` with a stable `ErrorCode`; only the HTTP layer maps
codes to status codes. Messages are English sentences for people; clients must branch on codes.
"""

from enum import StrEnum


class ErrorCode(StrEnum):
    """Stable machine-readable error identifiers (part of the public API contract)."""

    INVALID_REQUEST = "invalid_request"
    OUTSIDE_OPENING_HOURS = "outside_opening_hours"
    CAPACITY_EXCEEDED = "capacity_exceeded"
    ROOM_EXISTS = "room_exists"
    RESERVATION_CONFLICT = "reservation_conflict"
    OPENING_CONFLICT = "opening_conflict"
    RESERVATION_CANCELLED = "reservation_cancelled"
    ROOM_NOT_FOUND = "room_not_found"
    RESERVATION_NOT_FOUND = "reservation_not_found"
    EXCEPTION_NOT_FOUND = "exception_not_found"
    FORBIDDEN_ORIGIN = "forbidden_origin"
    NOT_FOUND = "not_found"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    INTERNAL_ERROR = "internal_error"


class AppError(Exception):
    """A controlled failure: stable `code`, human `message`, and the offending `field` if any."""

    def __init__(self, code: ErrorCode, message: str, field: str | None = None) -> None:
        """Create the error; `field` is None when no single field applies."""
        super().__init__(message)
        self.code = code
        self.message = message
        self.field = field


def invalid_request(message: str, field: str | None) -> AppError:
    """Build the `invalid_request` error for a malformed, missing or unknown input."""
    return AppError(ErrorCode.INVALID_REQUEST, message, field)
