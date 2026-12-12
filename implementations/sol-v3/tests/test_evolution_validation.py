"""T2: schedule and patch boundaries, invalid-input precedence and rejection invariants."""

import pytest
from fastapi.testclient import TestClient

from app.opening import default_weekly


@pytest.mark.parametrize(
    "weekly",
    [
        {},
        {**default_weekly().model_dump(), "holiday": []},
        {**default_weekly().model_dump(), "monday": None},
        {**default_weekly().model_dump(), "monday": [{"start": "09:00"}]},
        {
            **default_weekly().model_dump(),
            "monday": [{"start": "09:00", "end": "10:00", "extra": 1}],
        },
        {**default_weekly().model_dump(), "monday": [{"start": "9:00", "end": "10:00"}]},
        {**default_weekly().model_dump(), "monday": [{"start": "09:05", "end": "10:00"}]},
        {**default_weekly().model_dump(), "monday": [{"start": "05:45", "end": "08:00"}]},
        {**default_weekly().model_dump(), "monday": [{"start": "21:00", "end": "22:15"}]},
        {**default_weekly().model_dump(), "monday": [{"start": "09:00", "end": "09:00"}]},
        {**default_weekly().model_dump(), "monday": [{"start": "10:00", "end": "09:00"}]},
        {
            **default_weekly().model_dump(),
            "monday": [{"start": "10:00", "end": "12:00"}, {"start": "09:00", "end": "10:00"}],
        },
        {
            **default_weekly().model_dump(),
            "monday": [{"start": "09:00", "end": "12:00"}, {"start": "11:00", "end": "13:00"}],
        },
    ],
)
def test_invalid_weekly_is_rejected_without_writes(client: TestClient, weekly: object) -> None:
    before = client.get("/api/rooms/andes/schedule").json()
    response = client.put("/api/rooms/andes/schedule", json={"weekly": weekly})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert response.json()["error"]["field"] == "weekly"
    assert client.get("/api/rooms/andes/schedule").json() == before


@pytest.mark.parametrize(
    "intervals",
    [
        None,
        {},
        "09:00-12:00",
        [None],
        [{"start": "08:00", "end": "08:01"}],
        [{"start": "05:45", "end": "07:00"}],
        [{"start": "21:00", "end": "22:15"}],
        [{"start": "08:00", "end": "08:00"}],
        [{"start": "10:00", "end": "12:00"}, {"start": "09:00", "end": "10:00"}],
        [{"start": "09:00", "end": "12:00"}, {"start": "11:45", "end": "13:00"}],
    ],
)
def test_invalid_exception_intervals_precede_conflict(
    client: TestClient, intervals: object
) -> None:
    before = client.get("/api/rooms/andes/exceptions").json()
    response = client.put("/api/rooms/andes/exceptions/2027-03-15", json={"intervals": intervals})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert response.json()["error"]["field"] == "intervals"
    assert client.get("/api/rooms/andes/exceptions").json() == before


@pytest.mark.parametrize(
    "date", ["2027-02-29", "1999-12-31", "2100-01-01", "2027-3-15", "nonsense"]
)
def test_exception_dates_validated_for_put_and_delete(client: TestClient, date: str) -> None:
    put = client.put(f"/api/rooms/andes/exceptions/{date}", json={"intervals": []})
    delete = client.delete(f"/api/rooms/andes/exceptions/{date}")
    assert put.status_code == 422
    assert delete.status_code == 422
    assert put.json()["error"]["field"] == "date"
    assert delete.json()["error"]["field"] == "date"


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"title": "Changed"},
        {"id": "changed"},
        {"status": "active"},
        {"room_id": None},
        {"room_id": ""},
        {"date": None},
        {"date": "2027-02-29"},
        {"date": "2100-01-01"},
        {"start": None},
        {"end": None},
        {"start": "09:01"},
        {"start": "10:00", "end": "09:00"},
        {"attendees": None},
        {"attendees": True},
        {"attendees": 0},
        {"attendees": 2.0},
    ],
)
def test_invalid_patch_precedes_cancelled_and_changes_nothing(
    client: TestClient, changes: object
) -> None:
    before = client.get("/api/reservations/r-005").json()
    response = client.patch("/api/reservations/r-005", json=changes)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert client.get("/api/reservations/r-005").json() == before


@pytest.mark.parametrize(
    ("changes", "status", "code"),
    [
        ({"start": "10:00", "end": "11:00"}, 409, "reservation_conflict"),
        ({"room_id": "atacama"}, 422, "capacity_exceeded"),
        ({"attendees": 9}, 422, "capacity_exceeded"),
        ({"room_id": "missing"}, 404, "room_not_found"),
        ({"date": "2027-03-17"}, 422, "outside_opening_hours"),
        ({"start": "07:45"}, 422, "outside_opening_hours"),
        ({"start": "05:45"}, 422, "outside_opening_hours"),
        ({"end": "13:15"}, 422, "outside_opening_hours"),
        ({"end": "08:00"}, 422, "invalid_request"),
    ],
)
def test_rejected_reschedule_preserves_every_field(
    client: TestClient, changes: dict[str, object], status: int, code: str
) -> None:
    before = client.get("/api/reservations/r-001").json()
    response = client.patch("/api/reservations/r-001", json=changes)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert client.get("/api/reservations/r-001").json() == before


@pytest.mark.parametrize(
    "path",
    [
        "/api/rooms/missing/schedule",
        "/api/rooms/missing/exceptions",
    ],
)
def test_unknown_schedule_room(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "room_not_found"
    assert response.json()["error"]["field"] is None


def test_unknown_room_writes_and_unknown_reservation(client: TestClient) -> None:
    assert (
        client.put(
            "/api/rooms/missing/schedule", json={"weekly": default_weekly().model_dump()}
        ).status_code
        == 404
    )
    assert (
        client.put("/api/rooms/missing/exceptions/2027-03-15", json={"intervals": []}).status_code
        == 404
    )
    assert (
        client.delete("/api/rooms/missing/exceptions/2027-03-15").json()["error"]["code"]
        == "room_not_found"
    )
    response = client.patch("/api/reservations/missing", json={"attendees": 1})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "reservation_not_found"


@pytest.mark.parametrize(
    "path", ["/api/rooms/andes/schedule?x=1", "/api/rooms/andes/exceptions?x=1"]
)
def test_new_reads_reject_unknown_queries(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 422


@pytest.mark.parametrize(
    ("start", "end"), [("06:00", "06:15"), ("21:45", "22:00"), ("06:00", "10:00")]
)
def test_expanded_availability_window_boundaries(client: TestClient, start: str, end: str) -> None:
    client.put(
        "/api/rooms/andes/exceptions/2027-03-20",
        json={"intervals": [{"start": "06:00", "end": "22:00"}]},
    )
    response = client.get(
        "/api/availability",
        params={"date": "2027-03-20", "start": start, "end": end, "attendees": 8},
    )
    assert response.status_code == 200
    assert response.json()["rooms"] == [{"id": "andes", "name": "Andes", "capacity": 8}]
    assert (
        client.post(
            "/api/reservations",
            json={
                "room_id": "andes",
                "date": "2027-03-20",
                "start": start,
                "end": end,
                "title": "At boundary",
                "attendees": 8,
            },
        ).status_code
        == 201
    )


@pytest.mark.parametrize(
    ("path", "body", "field"),
    [
        (
            "/api/rooms/andes/exceptions/2027-03-20",
            '{"intervals":[{"start":"09:00","start":"10:00","end":"11:00"}]}',
            "intervals",
        ),
        (
            "/api/rooms/andes/schedule",
            '{"weekly":{"monday":[{"start":"09:00","end":"10:00","end":"11:00"}]}}',
            "weekly",
        ),
    ],
)
def test_nested_duplicate_fields_report_the_opening_body_field(
    client: TestClient, path: str, body: str, field: str
) -> None:
    response = client.put(path, content=body, headers={"content-type": "application/json"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert response.json()["error"]["field"] == field


def test_deep_json_returns_controlled_invalid_request(client: TestClient) -> None:
    response = client.patch(
        "/api/reservations/r-001",
        content="[" * 600 + "{}" + "]" * 600,
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
