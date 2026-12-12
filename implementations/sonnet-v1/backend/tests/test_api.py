import json
import threading
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app

D = "2027-03-15"


def err(resp, status, code, field="*"):
    assert resp.status_code == status, resp.text
    e = resp.json()["error"]
    assert e["code"] == code
    assert isinstance(e["message"], str) and e["message"]
    if field != "*":
        assert e["field"] == field
    return e


def book(client, **over):
    body = {"room_id": "andes", "date": "2027-04-01", "start": "09:00", "end": "10:00",
            "title": "T", "attendees": 2}
    body.update(over)
    return client.post("/api/reservations", json=body)


# ---- rooms ---------------------------------------------------------------
def test_seed_rooms_sorted(client):
    r = client.get("/api/rooms")
    assert r.status_code == 200
    assert [x["id"] for x in r.json()["rooms"]] == ["andes", "atacama", "huascaran", "titicaca"]
    assert client.get("/api/rooms/andes").json() == {"id": "andes", "name": "Andes", "capacity": 8}


def test_room_not_found(client):
    err(client.get("/api/rooms/nope"), 404, "room_not_found", None)


def test_create_room(client):
    r = client.post("/api/rooms", json={"id": "andes-2", "name": "  Andes Two ", "capacity": 6})
    assert r.status_code == 201
    assert r.json() == {"id": "andes-2", "name": "Andes Two", "capacity": 6}
    assert client.get("/api/rooms/andes-2").json()["name"] == "Andes Two"
    err(client.post("/api/rooms", json={"id": "andes-2", "name": "x", "capacity": 6}),
        409, "room_exists", "id")


def test_create_room_validation(client):
    bad = [
        ({"id": "a", "name": "x", "capacity": 1}, "id"),
        ({"id": "Abc", "name": "x", "capacity": 1}, "id"),
        ({"id": "a--b", "name": "x", "capacity": 1}, "id"),
        ({"id": "-ab", "name": "x", "capacity": 1}, "id"),
        ({"id": "ab-", "name": "x", "capacity": 1}, "id"),
        ({"id": "a" * 33, "name": "x", "capacity": 1}, "id"),
        ({"id": "ab", "name": "   ", "capacity": 1}, "name"),
        ({"id": "ab", "name": "x" * 81, "capacity": 1}, "name"),
        ({"id": "ab", "name": 5, "capacity": 1}, "name"),
        ({"id": "ab", "name": "x", "capacity": 0}, "capacity"),
        ({"id": "ab", "name": "x", "capacity": 201}, "capacity"),
        ({"id": "ab", "name": "x", "capacity": 1.5}, "capacity"),
        ({"id": "ab", "name": "x", "capacity": "3"}, "capacity"),
        ({"id": "ab", "name": "x", "capacity": True}, "capacity"),
        ({"id": "ab", "name": "x"}, "capacity"),
        ({"id": "ab", "name": "x", "capacity": 1, "extra": 1}, "extra"),
    ]
    for body, field in bad:
        err(client.post("/api/rooms", json=body), 422, "invalid_request", field)
    assert len(client.get("/api/rooms").json()["rooms"]) == 4
    ok = client.post("/api/rooms", json={"id": "a" * 32, "name": "x" * 80, "capacity": 200})
    assert ok.status_code == 201


def test_malformed_json_and_non_object(client):
    err(client.post("/api/rooms", content="{oops", headers={"content-type": "application/json"}),
        422, "invalid_request", None)
    err(client.post("/api/rooms", content=""), 422, "invalid_request", None)
    err(client.post("/api/rooms", json=[1]), 422, "invalid_request", None)


# ---- availability ----------------------------------------------------------
def avail(client, **p):
    q = {"date": D, "start": "09:00", "end": "10:00", "attendees": "1"}
    q.update(p)
    return client.get("/api/availability", params={k: v for k, v in q.items() if v is not None})


def test_availability_basic(client):
    r = avail(client)
    assert r.status_code == 200
    body = r.json()
    assert body["date"] == D and body["attendees"] == 1
    # andes (r-001 09-10), atacama (r-003 09-09:30) and huascaran (08-12) are busy
    assert [x["id"] for x in body["rooms"]] == ["titicaca"]


def test_availability_half_open_and_cancelled(client):
    ids = lambda r: [x["id"] for x in r.json()["rooms"]]  # noqa: E731
    assert "andes" in ids(avail(client, start="10:00", end="10:30"))  # touches r-001 end
    assert "andes" not in ids(avail(client, start="09:45", end="10:15"))
    assert "andes" in ids(avail(client, start="13:00", end="14:00"))  # cancelled r-005
    assert "atacama" in ids(avail(client, start="09:30", end="10:00"))


def test_availability_capacity_filter(client):
    ids = [x["id"] for x in avail(client, start="17:00", end="18:00", attendees="10").json()["rooms"]]
    assert ids == ["titicaca"]
    assert avail(client, start="17:00", end="18:00", attendees="300").json()["rooms"] == []


def test_availability_validation(client):
    err(avail(client, date=None), 422, "invalid_request", "date")
    err(avail(client, start=None), 422, "invalid_request", "start")
    err(avail(client, end=None), 422, "invalid_request", "end")
    err(avail(client, attendees=None), 422, "invalid_request", "attendees")
    err(avail(client, date="2027-02-30"), 422, "invalid_request", "date")
    err(avail(client, date="2100-01-01"), 422, "invalid_request", "date")
    err(avail(client, date="1999-12-31"), 422, "invalid_request", "date")
    err(avail(client, start="9:00"), 422, "invalid_request", "start")
    err(avail(client, start="09:10"), 422, "invalid_request", "start")
    err(avail(client, end="24:00"), 422, "invalid_request", "end")
    err(avail(client, start="10:00", end="10:00"), 422, "invalid_request", "end")
    err(avail(client, start="11:00", end="10:00"), 422, "invalid_request", "end")
    err(avail(client, attendees="0"), 422, "invalid_request", "attendees")
    err(avail(client, attendees="-1"), 422, "invalid_request", "attendees")
    err(avail(client, attendees="x"), 422, "invalid_request", "attendees")
    err(avail(client, attendees="1.5"), 422, "invalid_request", "attendees")
    err(avail(client, attendees=""), 422, "invalid_request", "attendees")
    err(client.get("/api/availability?date=2027-03-15&date=2027-03-16&start=09:00&end=10:00"
                   "&attendees=1"), 422, "invalid_request", "date")
    err(client.get("/api/availability?date=2027-03-15&start=09:00&end=10:00&attendees=1&x=1"),
        422, "invalid_request", "x")


def test_availability_opening_hours_and_duration(client):
    for s, e in [("05:45", "06:30"), ("21:45", "22:15"), ("22:00", "22:15"), ("08:00", "12:15"),
                 ("00:00", "01:00")]:
        err(avail(client, start=s, end=e), 422, "outside_opening_hours")
    assert avail(client, start="08:00", end="12:00").status_code == 200
    assert avail(client, start="19:45", end="20:00").status_code == 200
    assert avail(client, start="21:45", end="22:00").status_code == 200
    assert avail(client, start="06:00", end="06:15").status_code == 200


def test_free_intervals(client):
    r = client.get("/api/rooms/andes/free-intervals", params={"date": D})
    assert r.json() == {"room_id": "andes", "date": D, "intervals": [
        {"start": "08:00", "end": "09:00"}, {"start": "10:00", "end": "10:30"},
        {"start": "11:30", "end": "20:00"}]}
    r = client.get("/api/rooms/huascaran/free-intervals", params={"date": D})
    assert r.json()["intervals"] == []
    r = client.get("/api/rooms/andes/free-intervals", params={"date": "2027-05-05"})
    assert r.json()["intervals"] == [{"start": "08:00", "end": "20:00"}]
    err(client.get("/api/rooms/zzz/free-intervals", params={"date": D}), 404, "room_not_found", None)
    err(client.get("/api/rooms/andes/free-intervals"), 422, "invalid_request", "date")
    err(client.get("/api/rooms/andes/free-intervals", params={"date": "x"}), 422,
        "invalid_request", "date")


def test_free_intervals_merge_adjacent(client):
    book(client, date="2027-06-01", start="08:00", end="09:00")
    book(client, date="2027-06-01", start="09:00", end="10:00")
    book(client, date="2027-06-01", start="18:00", end="20:00")
    r = client.get("/api/rooms/andes/free-intervals", params={"date": "2027-06-01"})
    assert r.json()["intervals"] == [{"start": "10:00", "end": "18:00"}]


# ---- reservations ----------------------------------------------------------
def test_list_reservations(client):
    r = client.get("/api/reservations", params={"date": D})
    rows = r.json()["reservations"]
    assert [x["id"] for x in rows] == ["r-001", "r-002", "r-005", "r-003", "r-006", "r-007",
                                       "r-008", "r-004"]
    r = client.get("/api/reservations", params={"date": D, "room_id": "atacama"})
    assert [x["id"] for x in r.json()["reservations"]] == ["r-003"]
    assert client.get("/api/reservations", params={"date": "2030-01-01"}).json() == {
        "reservations": []}
    err(client.get("/api/reservations"), 422, "invalid_request", "date")
    err(client.get("/api/reservations", params={"date": D, "room_id": ""}), 422,
        "invalid_request", "room_id")
    err(client.get("/api/reservations", params={"date": D, "room_id": "zz"}), 404,
        "room_not_found", "room_id")


def test_get_reservation(client):
    r = client.get("/api/reservations/r-001")
    assert r.json() == {"id": "r-001", "room_id": "andes", "date": D, "start": "09:00",
                        "end": "10:00", "title": "Weekly sync", "attendees": 6, "status": "active"}
    err(client.get("/api/reservations/nope"), 404, "reservation_not_found", None)


def test_create_reservation(client):
    r = book(client, title="  Hello  ")
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "active" and body["title"] == "Hello"
    assert client.get(f"/api/reservations/{body['id']}").json() == body
    assert body["id"] not in {f"r-00{i}" for i in range(1, 10)}


def test_create_conflicts(client):
    assert book(client).status_code == 201
    err(book(client, start="09:30", end="10:30"), 409, "reservation_conflict", None)
    err(book(client, start="08:00", end="11:00"), 409, "reservation_conflict", None)
    assert book(client, start="10:00", end="11:00").status_code == 201  # adjacent
    assert book(client, start="08:00", end="09:00").status_code == 201
    assert book(client, room_id="atacama").status_code == 201  # other room


def test_cancelled_does_not_block_and_ids_not_reused(client):
    first = book(client).json()
    assert client.post(f"/api/reservations/{first['id']}/cancel").status_code == 200
    second = book(client).json()
    assert second["id"] != first["id"]
    third = book(client, start="12:00", end="13:00").json()
    client.post(f"/api/reservations/{third['id']}/cancel")
    fourth = book(client, start="14:00", end="15:00").json()
    assert fourth["id"] not in {first["id"], second["id"], third["id"]}


def test_create_validation(client):
    cases = [
        ({"room_id": ""}, "room_id"), ({"room_id": 3}, "room_id"),
        ({"date": "2027-13-01"}, "date"), ({"date": 5}, "date"),
        ({"start": "09:07"}, "start"), ({"end": "9"}, "end"),
        ({"start": "10:00", "end": "09:00"}, "end"),
        ({"title": "  "}, "title"), ({"title": "x" * 121}, "title"), ({"title": None}, "title"),
        ({"attendees": 0}, "attendees"), ({"attendees": "2"}, "attendees"),
        ({"attendees": 1.0}, "attendees"), ({"attendees": True}, "attendees"),
        ({"bogus": 1}, "bogus"),
    ]
    for over, field in cases:
        err(book(client, **over), 422, "invalid_request", field)
    for f in ["room_id", "date", "start", "end", "title", "attendees"]:
        body = {"room_id": "andes", "date": D, "start": "09:00", "end": "10:00", "title": "t",
                "attendees": 1}
        del body[f]
        err(client.post("/api/reservations", json=body), 422, "invalid_request", f)
    assert book(client, title="x" * 120).status_code == 201


def test_create_domain_errors(client):
    err(book(client, room_id="nope"), 404, "room_not_found", "room_id")
    err(book(client, start="07:45", end="08:30"), 422, "outside_opening_hours")
    err(book(client, start="19:00", end="20:15"), 422, "outside_opening_hours")
    err(book(client, start="08:00", end="12:15"), 422, "outside_opening_hours")
    err(book(client, attendees=9), 422, "capacity_exceeded", "attendees")
    assert book(client, attendees=8).status_code == 201
    err(book(client, date="2027-04-01", start="09:00", end="10:00", attendees=1), 409,
        "reservation_conflict", None)
    # validation precedes domain errors
    err(book(client, room_id="nope", attendees=0), 422, "invalid_request", "attendees")
    # nothing changed by rejected requests
    rows = client.get("/api/reservations", params={"date": "2027-04-01"}).json()["reservations"]
    assert len(rows) == 1


def test_cancel(client):
    r = client.post("/api/reservations/r-001/cancel")
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert client.post("/api/reservations/r-001/cancel", json={}).json()["status"] == "cancelled"
    assert client.post("/api/reservations/r-005/cancel").json()["status"] == "cancelled"
    err(client.post("/api/reservations/zzz/cancel"), 404, "reservation_not_found", None)
    err(client.post("/api/reservations/r-002/cancel", json={"a": 1}), 422, "invalid_request", "a")
    assert client.get("/api/reservations/r-002").json()["status"] == "active"
    # freed slot can be re-booked
    assert book(client, date=D, start="09:00", end="10:00").status_code == 201


def test_unknown_routes(client):
    err(client.get("/api/nothing"), 404, "not_found", None)
    err(client.delete("/api/rooms/andes"), 405, "method_not_allowed", None)


# ---- persistence & ui ----------------------------------------------------------
def test_persistence_and_reset(tmp_path):
    data = tmp_path / "d"
    with TestClient(create_app(data)) as c:
        assert book(c).status_code == 201
        c.post("/api/rooms", json={"id": "new-room", "name": "N", "capacity": 3})
    with TestClient(create_app(data)) as c:
        assert len(c.get("/api/reservations", params={"date": "2027-04-01"}).json()["reservations"]) == 1
        assert c.get("/api/rooms/new-room").status_code == 200
        second = book(c, start="11:00", end="12:00").json()
        assert second["id"] == "r-011"
    import shutil
    shutil.rmtree(data)
    with TestClient(create_app(data)) as c:
        assert len(c.get("/api/rooms").json()["rooms"]) == 4
        assert c.get("/api/reservations", params={"date": "2027-04-01"}).json() == {
            "reservations": []}


def test_reads_do_not_modify_db(client):
    db_path = Path(client.app.state.db.path)
    before = db_path.read_bytes()
    client.get("/api/rooms")
    client.get("/api/reservations", params={"date": D})
    avail(client)
    client.get("/api/rooms/andes/free-intervals", params={"date": D})
    assert db_path.read_bytes() == before


def test_seed_file_loaded_exactly(client):
    seed = json.loads((Path(__file__).resolve().parents[2] / "fixtures" / "seed.json").read_text())
    assert client.get("/api/rooms").json()["rooms"] == sorted(seed["rooms"], key=lambda r: r["id"])
    for r in seed["reservations"]:
        assert client.get(f"/api/reservations/{r['id']}").json() == r


def test_concurrent_bookings_single_winner(client):
    results = []

    def go():
        results.append(book(client, date="2027-07-07").status_code)

    threads = [threading.Thread(target=go) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results) == [201] + [409] * 7


def test_adjacent_booking_on_seed_is_allowed(client):
    """Regression: half-open intervals; 10:00-10:30 sits between seeded 09:00-10:00 and 10:30-11:30."""
    r = book(client, date=D, start="10:00", end="10:30", title="Client call", attendees=4)
    assert r.status_code == 201, r.text
    # Touching on either side only; any real overlap is still rejected.
    err(book(client, date=D, start="09:45", end="10:15"), 409, "reservation_conflict", None)
    err(book(client, date=D, start="10:15", end="10:45"), 409, "reservation_conflict", None)
    # Zero-gap bookings after the new one and before the next remain fine on other dates/rooms.
    assert book(client, date=D, start="11:30", end="12:00").status_code == 201
