import pytest

from backend.domain import Slot
from backend.errors import AppError
from backend.validation import (
    parse_attendees_param,
    parse_date,
    parse_json_object,
    parse_new_reservation,
    parse_new_room,
    parse_query,
    parse_slot,
)


def field_of(call, *args) -> str | None:
    with pytest.raises(AppError) as caught:
        call(*args)
    return caught.value.field


@pytest.mark.parametrize("value", ["2000-01-01", "2099-12-31", "2028-02-29"])
def test_valid_dates_are_accepted(value: str):
    assert parse_date(value, "date") == value


@pytest.mark.parametrize(
    "value",
    [
        "1999-12-31",
        "2100-01-01",
        "2027-02-29",
        "2027-13-01",
        "2027-00-10",
        "20270315",
        "2027-3-5",
        "2027-03-15 ",
        "２０２７-03-15",
        "tomorrow",
    ],
)
def test_invalid_dates_are_rejected_naming_the_field(value: str):
    assert field_of(parse_date, value, "date") == "date"


def test_slot_parses_quarter_hours():
    assert parse_slot("08:15", "20:00") == Slot(495, 1200)


@pytest.mark.parametrize(
    ("start", "end", "field"),
    [
        ("9:00", "10:00", "start"),
        ("09:10", "10:00", "start"),
        ("09:00", "24:00", "end"),
        ("09:00", "10:60", "end"),
        ("10:00", "10:00", "end"),
        ("11:00", "10:00", "end"),
    ],
)
def test_malformed_or_unordered_slot_is_rejected(start: str, end: str, field: str):
    assert field_of(parse_slot, start, end) == field


@pytest.mark.parametrize("value", ["1", "42", "007"])
def test_attendees_parameter_accepts_digits(value: str):
    assert parse_attendees_param(value) >= 1


@pytest.mark.parametrize("value", ["0", "-1", "1.5", "abc", "1e3", " 1", "9" * 19])
def test_attendees_parameter_rejects_other_text(value: str):
    assert field_of(parse_attendees_param, value) == "attendees"


def test_query_reports_repeated_empty_unknown_and_missing_parameters():
    assert field_of(parse_query, [("a", "1"), ("a", "2")], ["a"], []) == "a"
    assert field_of(parse_query, [("a", "")], ["a"], []) == "a"
    assert field_of(parse_query, [("a", "1"), ("z", "1")], ["a"], []) == "z"
    assert field_of(parse_query, [], ["a"], []) == "a"


@pytest.mark.parametrize("raw", [b"", b"{", b"[]", b"null", b'"x"', b'{"a": NaN}', b"\xff"])
def test_malformed_json_body_has_no_field(raw: bytes):
    assert field_of(parse_json_object, raw) is None


def test_duplicate_json_key_is_rejected_naming_it():
    assert field_of(parse_json_object, b'{"id": "a", "id": "b"}') == "id"


def test_room_is_trimmed():
    room = parse_new_room({"id": "lab-1", "name": "  Lab  ", "capacity": 3})
    assert room.name == "Lab"


@pytest.mark.parametrize(
    "room_id", ["a", "A1", "-ab", "ab-", "a--b", "a_b", "a b", "x" * 33, "ñandú", 5, None]
)
def test_invalid_room_ids_are_rejected(room_id: object):
    body = {"id": room_id, "name": "N", "capacity": 3}
    assert field_of(parse_new_room, body) == "id"


@pytest.mark.parametrize("room_id", ["ab", "a1", "andes-2", "a-b-c", "x" * 32])
def test_valid_room_ids_are_accepted(room_id: str):
    assert parse_new_room({"id": room_id, "name": "N", "capacity": 3}).id == room_id


@pytest.mark.parametrize("capacity", [0, 201, -1, 1.5, "5", True, None])
def test_invalid_capacities_are_rejected(capacity: object):
    assert field_of(parse_new_room, {"id": "ab", "name": "N", "capacity": capacity}) == "capacity"


@pytest.mark.parametrize("name", ["", "   ", "x" * 81, 7, None])
def test_invalid_room_names_are_rejected(name: object):
    assert field_of(parse_new_room, {"id": "ab", "name": name, "capacity": 3}) == "name"


def test_room_name_of_80_characters_after_trimming_is_accepted():
    assert len(parse_new_room({"id": "ab", "name": f" {'x' * 80} ", "capacity": 3}).name) == 80


def test_unknown_and_missing_body_fields_are_named():
    assert (
        field_of(parse_new_room, {"id": "ab", "name": "N", "capacity": 3, "color": "red"})
        == "color"
    )
    assert field_of(parse_new_room, {"id": "ab", "name": "N"}) == "capacity"


@pytest.mark.parametrize("title", ["", "  ", "t" * 121, 3, None])
def test_invalid_titles_are_rejected(title: object):
    body = {
        "room_id": "andes",
        "date": "2027-03-15",
        "start": "09:00",
        "end": "10:00",
        "title": title,
        "attendees": 2,
    }
    assert field_of(parse_new_reservation, body) == "title"


@pytest.mark.parametrize("attendees", [0, -3, 2.0, "2", False, None])
def test_invalid_reservation_attendees_are_rejected(attendees: object):
    body = {
        "room_id": "andes",
        "date": "2027-03-15",
        "start": "09:00",
        "end": "10:00",
        "title": "t",
        "attendees": attendees,
    }
    assert field_of(parse_new_reservation, body) == "attendees"


@pytest.mark.parametrize("room_id", ["", 4, None])
def test_invalid_room_reference_is_rejected(room_id: object):
    body = {
        "room_id": room_id,
        "date": "2027-03-15",
        "start": "09:00",
        "end": "10:00",
        "title": "t",
        "attendees": 2,
    }
    assert field_of(parse_new_reservation, body) == "room_id"
