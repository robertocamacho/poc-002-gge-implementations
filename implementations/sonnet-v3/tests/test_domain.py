import pytest

from backend.domain import (
    DEFAULT_OPENING,
    DEFAULT_SCHEDULE,
    Reservation,
    ReservationStatus,
    Room,
    RoomCalendar,
    Slot,
    Weekday,
    WeeklySchedule,
    check_capacity,
    check_slot_rules,
    check_within_opening,
    format_minute,
    free_intervals,
    has_opening_conflict,
    is_free,
    merge_touching,
)
from backend.errors import AppError, ErrorCode


def reservation(start: int, end: int, status: ReservationStatus = ReservationStatus.ACTIVE):
    return Reservation("r-1", "andes", "2027-03-15", Slot(start, end), "t", 1, status)


def test_touching_slots_do_not_overlap():
    assert not Slot(540, 600).overlaps(Slot(600, 660))
    assert not Slot(600, 660).overlaps(Slot(540, 600))


def test_slots_sharing_one_minute_overlap():
    assert Slot(540, 601).overlaps(Slot(600, 660))
    assert Slot(600, 660).overlaps(Slot(540, 601))


def test_contained_and_identical_slots_overlap():
    assert Slot(480, 720).overlaps(Slot(540, 600))
    assert Slot(540, 600).overlaps(Slot(540, 600))


def test_cancelled_reservation_does_not_block_slot():
    assert is_free(Slot(540, 600), [reservation(540, 600, ReservationStatus.CANCELLED)])


def test_active_reservation_blocks_overlapping_slot():
    assert not is_free(Slot(570, 630), [reservation(540, 600)])


@pytest.mark.parametrize(
    ("start", "end"), [(360, 375), (480, 720), (1305, 1320), (960, 1200), (360, 600), (600, 840)]
)
def test_slots_at_the_limits_are_bookable(start: int, end: int):
    check_slot_rules(Slot(start, end))


@pytest.mark.parametrize(
    ("start", "end", "field"),
    [
        (345, 540, "start"),
        (1260, 1325, "end"),
        (480, 721, "end"),
        (480, 480, "end"),
        (480, 494, "end"),
    ],
)
def test_slots_beyond_limits_are_rejected(start: int, end: int, field: str):
    with pytest.raises(AppError) as caught:
        check_slot_rules(Slot(start, end))
    assert caught.value.code is ErrorCode.OUTSIDE_OPENING_HOURS
    assert caught.value.field == field


def test_attendees_equal_to_capacity_are_accepted():
    check_capacity(Room("andes", "Andes", 8), 8)


def test_attendees_above_capacity_are_rejected():
    with pytest.raises(AppError) as caught:
        check_capacity(Room("andes", "Andes", 8), 9)
    assert caught.value.code is ErrorCode.CAPACITY_EXCEEDED


def test_free_intervals_of_empty_day_is_whole_opening_period():
    assert free_intervals((DEFAULT_OPENING,), []) == [Slot(480, 1200)]


def test_free_intervals_merge_adjacent_free_time_around_cancelled_reservation():
    booked = [reservation(540, 600), reservation(600, 660, ReservationStatus.CANCELLED)]
    assert free_intervals((DEFAULT_OPENING,), booked) == [Slot(480, 540), Slot(600, 1200)]


def test_free_intervals_ignore_unsorted_input_and_back_to_back_bookings():
    booked = [reservation(660, 720), reservation(480, 660)]
    assert free_intervals((DEFAULT_OPENING,), booked) == [Slot(720, 1200)]


def test_fully_booked_day_has_no_free_intervals():
    assert free_intervals((DEFAULT_OPENING,), [reservation(480, 720), reservation(720, 1200)]) == []


def test_format_minute_zero_pads():
    assert format_minute(485 + 10) == "08:15"


def test_free_intervals_follow_each_opening_interval_and_never_cross_a_gap():
    opening = (Slot(420, 720), Slot(780, 1140))
    booked = [reservation(660, 840)]
    assert free_intervals(opening, booked) == [Slot(420, 660), Slot(840, 1140)]


def test_free_intervals_of_a_closed_date_are_empty():
    assert free_intervals((), []) == []


def test_free_intervals_ignore_reservations_entirely_outside_the_opening():
    assert free_intervals((Slot(540, 600),), [reservation(480, 540), reservation(600, 660)]) == [
        Slot(540, 600)
    ]


def test_merge_touching_joins_touching_and_overlapping_but_not_separated_slots():
    merged = merge_touching([Slot(780, 840), Slot(480, 720), Slot(720, 780), Slot(900, 960)])
    assert merged == (Slot(480, 840), Slot(900, 960))


def test_weekday_of_date_maps_calendar_dates():
    assert Weekday.of_date("2027-03-15") is Weekday.MONDAY
    assert Weekday.of_date("2027-03-21") is Weekday.SUNDAY


def weekly(**days: tuple[Slot, ...]) -> WeeklySchedule:
    return WeeklySchedule({day: days.get(day.value, ()) for day in Weekday})


def test_default_calendar_is_open_8_to_20_every_day():
    calendar = RoomCalendar()
    assert calendar.opening_on("2027-03-20") == (Slot(480, 1200),)
    assert calendar.is_open_for("2027-03-21", Slot(480, 1200))
    assert not calendar.is_open_for("2027-03-21", Slot(465, 540))


def test_exception_replaces_the_weekly_schedule_of_its_date_only():
    calendar = RoomCalendar(DEFAULT_SCHEDULE, {"2027-03-17": ()})
    assert calendar.opening_on("2027-03-17") == ()
    assert calendar.opening_on("2027-03-18") == (Slot(480, 1200),)


def test_reservation_may_span_touching_opening_intervals_but_not_a_gap():
    calendar = RoomCalendar(weekly(monday=(Slot(480, 720), Slot(720, 840), Slot(900, 960))))
    assert calendar.is_open_for("2027-03-15", Slot(660, 780))
    assert not calendar.is_open_for("2027-03-15", Slot(780, 930))


def test_slot_on_a_closed_weekday_is_rejected_on_start():
    with pytest.raises(AppError) as caught:
        check_within_opening(RoomCalendar(weekly()), "2027-03-15", Slot(540, 600))
    assert (caught.value.code, caught.value.field) == (ErrorCode.OUTSIDE_OPENING_HOURS, "start")


def test_slot_starting_open_but_ending_after_closing_is_rejected_on_end():
    calendar = RoomCalendar(weekly(monday=(Slot(480, 720),)))
    with pytest.raises(AppError) as caught:
        check_within_opening(calendar, "2027-03-15", Slot(660, 780))
    assert caught.value.field == "end"


def test_opening_conflict_ignores_cancelled_reservations():
    calendar = RoomCalendar(weekly())
    assert has_opening_conflict(calendar, [reservation(540, 600)])
    assert not has_opening_conflict(calendar, [reservation(540, 600, ReservationStatus.CANCELLED)])
