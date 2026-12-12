"""T2: persistence, read invariants and concurrent evolution operations on real SQLite."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from fastapi.testclient import TestClient

from app.api import ROOT, create_app
from app.domain import Booking, Interval, Rejection, Reschedule
from app.opening import ExceptionBody, ScheduleBody, default_weekly
from app.store import Store


def test_restart_preserves_schedule_exception_and_reschedule(tmp_path: Path) -> None:
    weekly = default_weekly().model_dump()
    weekly["sunday"] = []
    with TestClient(create_app(tmp_path)) as first:
        assert first.put("/api/rooms/andes/schedule", json={"weekly": weekly}).status_code == 200
        assert (
            first.put("/api/rooms/andes/exceptions/2027-03-20", json={"intervals": []}).status_code
            == 200
        )
        assert first.patch("/api/reservations/r-001", json={"start": "09:15"}).status_code == 200
    with TestClient(create_app(tmp_path)) as second:
        assert second.get("/api/rooms/andes/schedule").json()["weekly"] == weekly
        assert second.get("/api/rooms/andes/exceptions").json()["exceptions"] == [
            {"date": "2027-03-17", "intervals": []},
            {"date": "2027-03-20", "intervals": []},
        ]
        assert second.get("/api/reservations/r-001").json()["start"] == "09:15"


def test_new_reads_and_rejected_changes_preserve_database_bytes(
    client: TestClient, tmp_path: Path
) -> None:
    path = tmp_path / "reservations.sqlite3"
    before = path.read_bytes()
    client.get("/api/rooms/andes/schedule")
    client.get("/api/rooms/andes/exceptions")
    client.put("/api/rooms/andes/exceptions/2027-03-15", json={"intervals": []})
    client.delete("/api/rooms/andes/exceptions/2027-03-20")
    client.patch("/api/reservations/r-001", json={"attendees": 100})
    assert path.read_bytes() == before


def test_exception_overrides_weekly_change_and_cancelled_bookings_are_ignored(
    client: TestClient,
) -> None:
    assert (
        client.put(
            "/api/rooms/andes/exceptions/2027-03-15",
            json={"intervals": [{"start": "08:00", "end": "12:00"}]},
        ).status_code
        == 200
    )
    weekly = default_weekly().model_dump()
    weekly["monday"] = []
    assert client.put("/api/rooms/andes/schedule", json={"weekly": weekly}).status_code == 200
    assert client.get("/api/rooms/andes/free-intervals?date=2027-03-15").json()["intervals"] == [
        {"start": "08:00", "end": "09:00"},
        {"start": "10:00", "end": "10:30"},
        {"start": "11:30", "end": "12:00"},
    ]
    response = client.delete("/api/rooms/andes/exceptions/2027-03-15")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "opening_conflict"


def test_concurrent_reschedules_cannot_overlap(tmp_path: Path) -> None:
    store = Store(tmp_path, ROOT / "fixtures/seed.json")
    barrier = Barrier(2)
    changes = Reschedule(date="2027-04-01", start="10:00", end="11:00")

    def attempt(reservation_id: str) -> str:
        barrier.wait(timeout=5)
        try:
            store.reschedule(reservation_id, changes)
            return "updated"
        except Rejection as error:
            return error.code.value

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(attempt, "r-001")
        second = pool.submit(attempt, "r-002")
        results = sorted([first.result(), second.result()])
    assert results == ["reservation_conflict", "updated"]
    assert len(store.reservations("2027-04-01", "andes")) == 1
    assert len(store.reservations("2027-03-15", "andes")) == 2


def test_concurrent_closure_and_booking_preserve_opening_invariant(tmp_path: Path) -> None:
    store = Store(tmp_path, ROOT / "fixtures/seed.json")
    barrier = Barrier(2)
    booking = Booking(
        room_id="andes", date="2027-03-21", start="10:00", end="11:00", title="Race", attendees=1
    )

    def book() -> str:
        barrier.wait(timeout=5)
        try:
            store.book(booking)
            return "booked"
        except Rejection as error:
            return error.code.value

    def close() -> str:
        barrier.wait(timeout=5)
        try:
            store.save_exception("andes", booking.date, ExceptionBody(intervals=[]))
            return "closed"
        except Rejection as error:
            return error.code.value

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(book)
        second = pool.submit(close)
        results = [first.result(), second.result()]
    assert results in [["booked", "opening_conflict"], ["outside_opening_hours", "closed"]]
    assert store.free("andes", booking.date) in [
        [],
        [Interval(start="08:00", end="10:00"), Interval(start="11:00", end="20:00")],
    ]


def test_touching_weekly_intervals_remain_stored_but_free_time_is_merged(tmp_path: Path) -> None:
    store = Store(tmp_path, ROOT / "fixtures/seed.json")
    weekly = default_weekly()
    weekly.sunday = ExceptionBody.model_validate(
        {"intervals": [{"start": "06:00", "end": "12:00"}, {"start": "12:00", "end": "22:00"}]}
    ).intervals
    assert store.save_schedule("andes", ScheduleBody(weekly=weekly)).weekly.sunday == weekly.sunday
    assert store.schedule("andes").weekly.sunday == weekly.sunday
    assert (
        store.free("andes", "2027-03-21")
        == ExceptionBody.model_validate(
            {"intervals": [{"start": "06:00", "end": "22:00"}]}
        ).intervals
    )
