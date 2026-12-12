"""Boundary validation of weekly schedules and calendar exceptions.

Opening intervals are lists of `{"start", "end"}` objects: 15-minute times within the 06:00-22:00
window, `start` before `end`, sorted by `start` and non-overlapping (touching is allowed). Failures
are `invalid_request` naming `weekly` for schedules and `intervals` for exceptions.
"""

from backend.domain import OPENING_WINDOW, Opening, Slot, Weekday, WeeklySchedule, format_minute
from backend.errors import invalid_request
from backend.validation import TIME_PATTERN, check_fields, parse_json_object


def _parse_interval(item: object, field: str) -> Slot:
    if not isinstance(item, dict) or set(item) != {"start", "end"}:
        raise invalid_request(f"Each interval in {field} must have exactly start and end.", field)
    times: list[int] = []
    for key in ("start", "end"):
        value = item[key]
        match = TIME_PATTERN.fullmatch(value) if isinstance(value, str) else None
        if match is None:
            raise invalid_request(
                f"Interval {key} in {field} must be HH:MM with minutes 00, 15, 30 or 45.", field
            )
        times.append(int(match.group(1)) * 60 + int(match.group(2)))
    slot = Slot(times[0], times[1])
    if slot.start >= slot.end:
        raise invalid_request(f"Each interval in {field} must start before it ends.", field)
    window = f"{format_minute(OPENING_WINDOW.start)} and {format_minute(OPENING_WINDOW.end)}"
    if slot.start < OPENING_WINDOW.start or slot.end > OPENING_WINDOW.end:
        raise invalid_request(f"Intervals in {field} must lie between {window}.", field)
    return slot


def _parse_opening(value: object, field: str) -> Opening:
    if not isinstance(value, list):
        raise invalid_request(f"{field} must be a list of intervals.", field)
    slots = tuple(_parse_interval(item, field) for item in value)
    for previous, current in zip(slots, slots[1:], strict=False):
        if current.start < previous.end:
            raise invalid_request(
                f"Intervals in {field} must be sorted by start and must not overlap.", field
            )
    return slots


def parse_schedule_body(raw: bytes) -> WeeklySchedule:
    """Validate the body of `PUT /api/rooms/{id}/schedule`: all seven weekdays, nothing else."""
    body = parse_json_object(raw)
    check_fields(body, ["weekly"])
    weekly = body["weekly"]
    if not isinstance(weekly, dict):
        raise invalid_request("weekly must be an object with the seven weekdays.", "weekly")
    names = {day.value for day in Weekday}
    if set(weekly) != names:
        raise invalid_request("weekly must contain exactly monday to sunday.", "weekly")
    return WeeklySchedule({day: _parse_opening(weekly[day.value], "weekly") for day in Weekday})


def parse_exception_body(raw: bytes) -> Opening:
    """Validate the body of `PUT /api/rooms/{id}/exceptions/{date}`."""
    body = parse_json_object(raw)
    check_fields(body, ["intervals"])
    return _parse_opening(body["intervals"], "intervals")
