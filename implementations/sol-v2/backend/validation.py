"""Strict wire-format validation, independent of business rules."""

import json
import re
from datetime import date
from typing import Any, Never

from starlette.requests import Request


class Problem(Exception):
    def __init__(self, status: int, code: str, message: str, field: str | None = None):
        self.status = status
        self.code = code
        self.message = message
        self.field = field


def invalid(field: str | None, message: str = "Please provide a valid value.") -> Never:
    raise Problem(422, "invalid_request", message, field)


def exact_fields(data: dict[str, Any], required: set[str], optional: set[str]) -> None:
    for key in data.keys() - required - optional:
        invalid(key, f"Unknown field: {key}.")
    for key in required - data.keys():
        invalid(key, f"The {key} field is required.")


def query(request: Request, required: set[str], optional: set[str] | None = None) -> dict[str, str]:
    data = dict(request.query_params)
    exact_fields(data, required, optional or set())
    for key, value in data.items():
        if len(request.query_params.getlist(key)) != 1 or not value:
            invalid(key, f"Provide exactly one non-empty {key} parameter.")
    return data


class JsonObject(dict[str, Any]):
    """Keep duplicate keys until their enclosing request field is known."""

    def __init__(self, pairs: list[tuple[str, Any]]):
        super().__init__()
        self.duplicate: str | None = None
        for key, value in pairs:
            if key in self:
                self.duplicate = key
            self[key] = value


def validate_duplicates(value: Any, field: str | None = None) -> None:
    if isinstance(value, JsonObject):
        if value.duplicate is not None:
            invalid(field or value.duplicate, "Each request field must appear only once.")
        for key, item in value.items():
            validate_duplicates(item, field or key)
    elif isinstance(value, list):
        for item in value:
            validate_duplicates(item, field)


async def body(
    request: Request,
    fields: set[str],
    allow_empty: bool = False,
    partial: bool = False,
) -> dict[str, Any]:
    raw = await request.body()
    if not raw and allow_empty:
        return {}
    if (
        raw
        and request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        != "application/json"
    ):
        invalid(None, "Send the request body as application/json.")
    try:
        data = json.loads(
            raw,
            object_pairs_hook=JsonObject,
            parse_constant=lambda _: invalid(None, "The request body must be valid JSON."),
        )
    except (ValueError, UnicodeDecodeError):
        invalid(None, "The request body must be valid JSON.")
    if not isinstance(data, dict):
        invalid(None, "The request body must be a JSON object.")
    exact_fields(data, set() if partial else fields, fields if partial else set())
    validate_duplicates(data)
    if partial and not data:
        invalid(None, "Provide at least one field to change.")
    return data


def text_value(value: Any, field: str, maximum: int) -> str:
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= maximum:
        invalid(field, f"The {field} field must contain 1 to {maximum} characters.")
    return str(value).strip()


def room_id(value: Any, field: str = "room_id") -> str:
    if not isinstance(value, str) or not re.fullmatch(
        r"[a-z0-9](?:[a-z0-9]|-(?=[a-z0-9])){0,30}[a-z0-9]", value
    ):
        invalid(field, "Room IDs must use 2–32 lowercase letters, digits or single hyphens.")
    return str(value)


def integer(value: Any, field: str, maximum: int | None = None, from_query: bool = False) -> int:
    if from_query and isinstance(value, str) and re.fullmatch(r"[0-9]+", value):
        try:
            value = int(value)
        except ValueError:
            invalid(field, f"The {field} value is too large to parse.")
    if type(value) is not int or value < 1 or (maximum is not None and value > maximum):
        invalid(
            field,
            f"The {field} field must be a positive integer"
            + (f" up to {maximum}." if maximum else "."),
        )
    return int(value)


def office_date(value: Any) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}", value):
        invalid("date", "Use a valid date from 2000 to 2099 in YYYY-MM-DD format.")
    try:
        date.fromisoformat(value)
    except ValueError:
        invalid("date", "Use a valid calendar date.")
    return str(value)


def time_value(value: Any, field: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(
        r"(?:[01][0-9]|2[0-3]):(?:00|15|30|45)", value
    ):
        invalid(field, "Use HH:MM with minutes 00, 15, 30 or 45.")
    return str(value)


def interval(data: dict[str, Any], from_query: bool = False) -> dict[str, Any]:
    return {
        "date": office_date(data["date"]),
        "start": time_value(data["start"], "start"),
        "end": time_value(data["end"], "end"),
        "attendees": integer(data["attendees"], "attendees", from_query=from_query),
    }


def validate_interval(data: dict[str, Any]) -> None:
    start, end = data["start"], data["end"]
    if start >= end:
        invalid("end", "End time must be after start time.")


def opening_hours(data: dict[str, Any]) -> None:
    start, end = data["start"], data["end"]

    def minutes(t: str) -> int:
        return int(t[:2]) * 60 + int(t[3:])

    if start < "06:00" or end > "22:00" or not 15 <= minutes(end) - minutes(start) <= 240:
        raise Problem(
            422,
            "outside_opening_hours",
            "Book within the room's opening hours for 15 minutes to 4 hours (06:00–22:00).",
            "end",
        )


WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def opening_intervals(value: Any, field: str = "intervals") -> list[dict[str, str]]:
    if not isinstance(value, list):
        invalid(field, "Opening intervals must be a list.")
    result = []
    previous_end = "06:00"
    for item in value:
        if not isinstance(item, dict) or set(item) != {"start", "end"}:
            invalid(field, "Each opening interval must contain only start and end.")
        try:
            start = time_value(item["start"], field)
            end = time_value(item["end"], field)
        except Problem:
            invalid(field, "Use quarter-hour times in each opening interval.")
        if start < previous_end or start >= end or end > "22:00":
            invalid(
                field, "Opening intervals must be ordered, non-overlapping and within 06:00–22:00."
            )
        result.append({"start": start, "end": end})
        previous_end = end
    return result


def weekly(value: Any) -> dict[str, list[dict[str, str]]]:
    if not isinstance(value, dict) or set(value) != set(WEEKDAYS):
        invalid(
            "weekly", "The weekly schedule must contain all seven weekdays and no other fields."
        )
    return {day: opening_intervals(value[day], "weekly") for day in WEEKDAYS}


def reservation_changes(raw: dict[str, Any]) -> dict[str, Any]:
    validators = {
        "room_id": room_id,
        "date": office_date,
        "start": lambda value: time_value(value, "start"),
        "end": lambda value: time_value(value, "end"),
        "attendees": lambda value: integer(value, "attendees"),
    }
    return {key: validators[key](value) for key, value in raw.items()}
