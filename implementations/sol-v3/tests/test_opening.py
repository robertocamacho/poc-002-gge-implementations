"""T2: pure opening invariants, continuous spans and weekday selection."""

import pytest
from pydantic import ValidationError

from app.domain import Interval, free_intervals
from app.opening import Weekly, default_weekly, is_open, merge_touching, ordered_openings


def test_weekday_selection_uses_calendar_and_keeps_defaults_independent() -> None:
    weekly = default_weekly()
    weekly.monday.clear()
    assert weekly.on("2027-03-15") == []
    assert weekly.on("2027-03-16") == [Interval(start="08:00", end="20:00")]
    assert default_weekly().monday == [Interval(start="08:00", end="20:00")]


def test_touching_spans_merge_without_mutating_stored_intervals() -> None:
    intervals = [
        Interval(start="06:00", end="08:00"),
        Interval(start="08:00", end="10:00"),
        Interval(start="11:00", end="22:00"),
    ]
    assert merge_touching(intervals) == [
        Interval(start="06:00", end="10:00"),
        Interval(start="11:00", end="22:00"),
    ]
    assert intervals == [
        Interval(start="06:00", end="08:00"),
        Interval(start="08:00", end="10:00"),
        Interval(start="11:00", end="22:00"),
    ]
    assert is_open(Interval(start="07:00", end="09:00"), intervals)
    assert not is_open(Interval(start="09:00", end="12:00"), intervals)
    assert not is_open(Interval(start="06:00", end="06:15"), [])


def test_free_time_subtraction_clips_to_each_opening() -> None:
    assert free_intervals(
        [
            Interval(start="06:00", end="09:00"),
            Interval(start="10:00", end="14:00"),
            Interval(start="18:00", end="22:00"),
        ],
        [Interval(start="08:00", end="12:00"), Interval(start="13:00", end="20:00")],
    ) == [Interval(start="09:00", end="10:00"), Interval(start="14:00", end="18:00")]
    assert free_intervals([], []) == []


def test_full_window_and_closed_openings_are_valid() -> None:
    assert ordered_openings([]) == []
    assert ordered_openings([Interval(start="06:00", end="22:00")]) == [
        Interval(start="06:00", end="22:00")
    ]


def test_weekly_model_rejects_overlapping_intervals() -> None:
    with pytest.raises(ValidationError):
        Weekly.model_validate(
            {
                **default_weekly().model_dump(),
                "sunday": [{"start": "08:00", "end": "10:00"}, {"start": "09:00", "end": "11:00"}],
            }
        )
