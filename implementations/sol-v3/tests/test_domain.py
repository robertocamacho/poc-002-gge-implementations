"""T1/T2: pure time rules, partitions and boundary behavior."""

import pytest
from pydantic import ValidationError

from app.domain import Day, ErrorCode, Interval, Rejection, Room, free_intervals, validate_interval
from app.opening import default_weekly


@pytest.mark.parametrize("date", ["2000-01-01", "2000-02-29", "2099-12-31", "2027-03-15"])
def test_supported_calendar_dates(date: str) -> None:
    assert Day(date=date).date == date


@pytest.mark.parametrize(
    "date",
    ["1999-12-31", "2100-01-01", "2027-02-29", "2027-04-31", "2027-3-15", "2027-03-15T00:00", ""],
)
def test_invalid_calendar_dates(date: str) -> None:
    with pytest.raises(ValidationError):
        Day(date=date)


@pytest.mark.parametrize(
    ("start", "end"), [("08:00", "08:15"), ("16:00", "20:00"), ("19:45", "20:00")]
)
def test_minimum_and_maximum_booking_boundaries(start: str, end: str) -> None:
    validate_interval(Interval(start=start, end=end))


@pytest.mark.parametrize(
    ("start", "end"), [("05:45", "06:15"), ("21:45", "22:15"), ("08:00", "12:15")]
)
def test_hours_and_duration_rejections(start: str, end: str) -> None:
    with pytest.raises(Rejection) as rejection:
        validate_interval(Interval(start=start, end=end))
    assert rejection.value.code == ErrorCode.HOURS


@pytest.mark.parametrize(("start", "end"), [("09:00", "09:00"), ("10:00", "09:00")])
def test_end_order_precedes_hours_rules(start: str, end: str) -> None:
    with pytest.raises(Rejection) as rejection:
        validate_interval(Interval(start=start, end=end))
    assert rejection.value.code == ErrorCode.INVALID
    assert rejection.value.field == "end"


def test_full_open_day_is_one_maximal_interval() -> None:
    assert free_intervals([], default_weekly().monday) == [Interval(start="08:00", end="20:00")]


def test_adjacent_bookings_leave_only_maximal_gaps() -> None:
    assert free_intervals(
        [
            Interval(start="09:00", end="10:00"),
            Interval(start="10:00", end="11:00"),
            Interval(start="12:00", end="20:00"),
        ],
        default_weekly().monday,
    ) == [Interval(start="08:00", end="09:00"), Interval(start="11:00", end="12:00")]


def test_fully_occupied_day_has_no_free_time() -> None:
    assert free_intervals([Interval(start="08:00", end="20:00")], default_weekly().monday) == []


@pytest.mark.parametrize("room_id", ["ab", "a-1", "a" * 32, "99"])
def test_valid_room_identifiers(room_id: str) -> None:
    assert Room(id=room_id, name=" Office ", capacity=1).name == "Office"


@pytest.mark.parametrize("room_id", ["a", "a" * 33, "A1", "a--b", "-ab", "ab-", "a_b", "ab\n"])
def test_invalid_room_identifiers(room_id: str) -> None:
    with pytest.raises(ValidationError):
        Room(id=room_id, name="Office", capacity=1)
