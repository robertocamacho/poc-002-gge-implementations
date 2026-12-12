"""Strict request parsing, including duplicate keys and repeated query parameters."""

import json
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Request
from pydantic import ValidationError

from app.domain import Booking, Contract, ErrorCode, Rejection, Reschedule, Room, query_integer
from app.opening import ExceptionBody, ScheduleBody


def invalid(
    field: str | None, message: str = "The request contains an invalid field."
) -> Rejection:
    """Build the common validation rejection."""
    return Rejection(ErrorCode.INVALID, message, field)


def validate[Model: Contract](model: type[Model], value: object) -> Model:
    """Map schema validation to a stable error without echoing input values."""
    try:
        return model.model_validate(value)
    except ValidationError as error:
        location = error.errors()[0]["loc"]
        field = str(location[0]) if location else None
        raise invalid(field) from error


def query[Model: Contract](request: Request, model: type[Model]) -> Model:
    """Require exact query fields and reject duplicates before schema validation."""
    values: dict[str, str | int] = {}
    for key, value in request.query_params.multi_items():
        if key in values or key not in model.model_fields or not value:
            raise invalid(key)
        values[key] = query_integer(value, key) if key == "attendees" else value
    return validate(model, values)


@dataclass
class JsonObject:
    """Preserve JSON member pairs until their containing request field is known."""

    pairs: list[tuple[str, object]]


def decode_json(value: object, field: str | None = None) -> object:
    """Reject duplicate members with their top-level field, including nested openings."""
    if isinstance(value, JsonObject):
        return unique_object(value.pairs, field)
    if isinstance(value, list):
        return [decode_json(item, field) for item in value]
    return value


def unique_object(pairs: list[tuple[str, object]], field: str | None = None) -> dict[str, object]:
    """Reject repeated JSON fields instead of accepting the last occurrence."""
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise invalid(field or key)
        result[key] = decode_json(value, field or key)
    return result


def reject_constant(value: str) -> None:
    """NaN and Infinity are not JSON values."""
    raise invalid(None, "The body must be valid JSON.")


async def body[Model: Contract](
    request: Request, model: type[Model], *, empty: bool = False
) -> Model:
    """Parse JSON bodies explicitly so duplicate fields cannot bypass validation."""
    raw = await request.body()
    if empty and not raw:
        return validate(model, {})
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise invalid(None, "The body must use application/json.")
    try:
        value: object = decode_json(
            json.loads(raw, object_pairs_hook=JsonObject, parse_constant=reject_constant)
        )
    except (ValueError, UnicodeDecodeError, RecursionError) as error:
        raise invalid(None, "The body must be valid JSON.") from error
    return validate(model, value)


async def room_body(request: Request) -> Room:
    """Parse room registration."""
    return await body(request, Room)


async def booking_body(request: Request) -> Booking:
    """Parse reservation creation."""
    return await body(request, Booking)


async def cancel_body(request: Request) -> Contract:
    """Accept only an absent body or an empty JSON object for cancellation."""
    return await body(request, Contract, empty=True)


def query_dependency[Model: Contract](model: type[Model]) -> Callable[[Request], Model]:
    """Bind a query contract to a FastAPI dependency."""

    def parse(request: Request) -> Model:
        return query(request, model)

    return parse


async def reschedule_body(request: Request) -> Reschedule:
    """Reject an empty patch and validate supplied fields before domain decisions."""
    changes = await body(request, Reschedule)
    if not changes.model_fields_set:
        raise invalid(None, "Supply at least one rescheduling field.")
    if changes.start is not None and changes.end is not None and changes.start >= changes.end:
        raise invalid("end", "End must be after start.")
    return changes


async def schedule_body(request: Request) -> ScheduleBody:
    """Parse a complete weekly replacement."""
    return await body(request, ScheduleBody)


async def exception_body(request: Request) -> ExceptionBody:
    """Parse a date override's ordered intervals."""
    return await body(request, ExceptionBody)
