"""Room schedules, calendar exceptions, rescheduling and effective-opening behaviour."""
from test_api import D, book, err

# 2027-03-15 is a Monday.
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def weekly(**over):
    w = {d: [{"start": "08:00", "end": "20:00"}] for d in DAYS}
    w.update(over)
    return w


def put_sched(client, room, w):
    return client.put(f"/api/rooms/{room}/schedule", json={"weekly": w})


def avail(client, room_date, start, end, n=1):
    r = client.get("/api/availability",
                   params={"date": room_date, "start": start, "end": end, "attendees": n})
    return r


def ids(resp):
    return [x["id"] for x in resp.json()["rooms"]]


# ---- schedule read / write ------------------------------------------------
def test_seed_schedules(client):
    r = client.get("/api/rooms/andes/schedule")
    assert r.status_code == 200
    assert r.json() == {"room_id": "andes", "weekly": weekly()}
    w = client.get("/api/rooms/titicaca/schedule").json()["weekly"]
    assert w["monday"] == [{"start": "07:00", "end": "12:00"}, {"start": "13:00", "end": "19:00"}]
    assert w["sunday"] == []
    assert list(w) and set(w) == set(DAYS)
    err(client.get("/api/rooms/nope/schedule"), 404, "room_not_found", None)


def test_new_room_has_default_schedule(client):
    client.post("/api/rooms", json={"id": "new-1", "name": "N", "capacity": 3})
    assert client.get("/api/rooms/new-1/schedule").json()["weekly"] == weekly()


def test_put_schedule_roundtrip_and_touching(client):
    w = weekly(tuesday=[{"start": "08:00", "end": "12:00"}, {"start": "12:00", "end": "14:00"}],
               sunday=[])
    r = put_sched(client, "andes", w)
    assert r.status_code == 200
    assert r.json() == {"room_id": "andes", "weekly": w}
    assert client.get("/api/rooms/andes/schedule").json()["weekly"] == w


def test_put_schedule_validation(client):
    ok = weekly()
    bad = []
    bad.append({k: v for k, v in ok.items() if k != "monday"})
    bad.append({**ok, "funday": []})
    bad.append(weekly(monday=[{"start": "08:00", "end": "08:00"}]))
    bad.append(weekly(monday=[{"start": "09:00", "end": "08:00"}]))
    bad.append(weekly(monday=[{"start": "10:00", "end": "12:00"}, {"start": "08:00", "end": "09:00"}]))
    bad.append(weekly(monday=[{"start": "08:00", "end": "12:00"}, {"start": "11:45", "end": "13:00"}]))
    bad.append(weekly(monday=[{"start": "05:45", "end": "12:00"}]))
    bad.append(weekly(monday=[{"start": "08:00", "end": "22:15"}]))
    bad.append(weekly(monday=[{"start": "8:00", "end": "12:00"}]))
    bad.append(weekly(monday=[{"start": "08:10", "end": "12:00"}]))
    bad.append(weekly(monday=[{"start": "08:00"}]))
    bad.append(weekly(monday=[{"start": "08:00", "end": "09:00", "x": 1}]))
    bad.append(weekly(monday="x"))
    bad.append("x")
    for w in bad:
        err(put_sched(client, "andes", w), 422, "invalid_request", "weekly")
    # edge of the window is fine
    assert put_sched(client, "andes", weekly(monday=[{"start": "06:00", "end": "22:00"}])).status_code == 200
    err(client.put("/api/rooms/andes/schedule", json={}), 422, "invalid_request", "weekly")
    err(client.put("/api/rooms/andes/schedule", json={"weekly": ok, "x": 1}), 422, "invalid_request", "x")
    err(put_sched(client, "nope", ok), 404, "room_not_found", None)


def test_schedule_governs_booking(client):
    # atacama: Mon-Fri 08-18, closed weekends. 2027-03-20 is a Saturday.
    err(book(client, room_id="atacama", date="2027-03-20"), 422, "outside_opening_hours")
    err(book(client, room_id="atacama", date="2027-03-15", start="17:00", end="18:30"),
        422, "outside_opening_hours")
    assert book(client, room_id="atacama", date="2027-03-15", start="17:00", end="18:00").status_code == 201


def test_booking_spans_touching_intervals_but_not_gap(client):
    # titicaca Monday 07-12 and 13-19: gap at 12-13.
    err(book(client, room_id="titicaca", date="2027-03-22", start="11:00", end="13:30"),
        422, "outside_opening_hours")
    put_sched(client, "titicaca", weekly(monday=[{"start": "08:00", "end": "12:00"},
                                                 {"start": "12:00", "end": "16:00"}]))
    assert book(client, room_id="titicaca", date="2027-03-22", start="11:00", end="13:00").status_code == 201


def test_availability_uses_effective_opening(client):
    # 2027-03-15 Monday: atacama open 08-18, titicaca 07-12 + 13-19.
    r = avail(client, D, "17:00", "18:00")
    assert ids(r) == ["andes", "atacama", "titicaca"]  # huascaran is booked until 20:00
    assert ids(avail(client, D, "17:30", "18:30")) == ["andes", "titicaca"]
    r = avail(client, "2027-03-20", "09:00", "10:00")  # Saturday
    assert ids(r) == ["andes", "huascaran", "titicaca"]
    r = avail(client, "2027-03-20", "12:00", "13:30")
    assert "titicaca" not in ids(r) and "atacama" not in ids(r)
    r = avail(client, "2027-03-21", "09:00", "10:00")  # Sunday: atacama, titicaca closed
    assert ids(r) == ["andes", "huascaran"]
    r = avail(client, "2027-03-22", "11:30", "13:30")  # spans titicaca gap
    assert "titicaca" not in ids(r)
    r = avail(client, "2027-03-22", "06:00", "07:00")  # before default opening
    assert ids(r) == []


def test_free_intervals_use_effective_opening(client):
    g = lambda room, d: client.get(f"/api/rooms/{room}/free-intervals", params={"date": d}).json()["intervals"]
    assert g("titicaca", D) == [{"start": "07:00", "end": "12:00"}, {"start": "13:00", "end": "14:00"},
                                {"start": "16:00", "end": "19:00"}]
    assert g("atacama", "2027-03-20") == []
    assert g("atacama", D) == [{"start": "08:00", "end": "09:00"}, {"start": "09:30", "end": "18:00"}]
    assert g("titicaca", "2027-03-20") == [{"start": "09:00", "end": "13:00"}]


# ---- exceptions ----------------------------------------------------------------
def test_seed_exceptions(client):
    r = client.get("/api/rooms/titicaca/exceptions")
    assert r.json() == {"room_id": "titicaca", "exceptions": [
        {"date": "2027-03-19", "intervals": [{"start": "10:00", "end": "12:00"},
                                             {"start": "12:00", "end": "15:00"}]}]}
    assert client.get("/api/rooms/atacama/exceptions").json()["exceptions"] == []
    # andes closed 2027-03-17
    err(book(client, date="2027-03-17"), 422, "outside_opening_hours")
    assert "andes" not in ids(avail(client, "2027-03-17", "09:00", "10:00"))
    assert client.get("/api/rooms/andes/free-intervals", params={"date": "2027-03-17"}).json()["intervals"] == []
    # touching intervals form one continuous opening and free time merges
    assert book(client, room_id="titicaca", date="2027-03-19", start="11:00", end="13:00").status_code == 201
    r = client.get("/api/rooms/titicaca/free-intervals", params={"date": "2027-03-19"})
    assert r.json()["intervals"] == [{"start": "10:00", "end": "11:00"}, {"start": "13:00", "end": "15:00"}]
    err(client.get("/api/rooms/nope/exceptions"), 404, "room_not_found", None)


def test_exception_crud(client):
    r = client.put("/api/rooms/andes/exceptions/2027-05-01",
                   json={"intervals": [{"start": "09:00", "end": "11:00"}]})
    assert r.status_code == 200
    assert r.json() == {"date": "2027-05-01", "intervals": [{"start": "09:00", "end": "11:00"}]}
    client.put("/api/rooms/andes/exceptions/2027-04-01", json={"intervals": []})
    r = client.put("/api/rooms/andes/exceptions/2027-05-01",
                   json={"intervals": [{"start": "10:00", "end": "11:00"}]})
    assert r.json()["intervals"] == [{"start": "10:00", "end": "11:00"}]
    ex = client.get("/api/rooms/andes/exceptions").json()["exceptions"]
    assert [e["date"] for e in ex] == ["2027-03-17", "2027-04-01", "2027-05-01"]
    d = client.delete("/api/rooms/andes/exceptions/2027-05-01")
    assert d.status_code == 204 and d.content == b""
    err(client.delete("/api/rooms/andes/exceptions/2027-05-01"), 404, "exception_not_found")
    err(client.delete("/api/rooms/nope/exceptions/2027-05-01"), 404, "room_not_found", None)
    # weekly applies again
    assert book(client, date="2027-05-01").status_code == 201


def test_exception_validation(client):
    u = "/api/rooms/andes/exceptions/"
    err(client.put(u + "2027-13-01", json={"intervals": []}), 422, "invalid_request", "date")
    err(client.put(u + "abc", json={"intervals": []}), 422, "invalid_request", "date")
    err(client.put(u + "2100-01-01", json={"intervals": []}), 422, "invalid_request", "date")
    err(client.delete(u + "2027-02-30"), 422, "invalid_request", "date")
    for iv in ([{"start": "05:00", "end": "08:00"}], [{"start": "09:00", "end": "08:00"}],
               [{"start": "08:00", "end": "10:00"}, {"start": "09:00", "end": "11:00"}],
               [{"start": "10:00", "end": "11:00"}, {"start": "08:00", "end": "09:00"}],
               [{"start": "x", "end": "09:00"}], "no", None):
        err(client.put(u + "2027-05-02", json={"intervals": iv}), 422, "invalid_request", "intervals")
    err(client.put(u + "2027-05-02", json={}), 422, "invalid_request", "intervals")
    err(client.put("/api/rooms/nope/exceptions/2027-05-02", json={"intervals": []}), 404,
        "room_not_found", None)


# ---- opening conflicts ---------------------------------------------------------------
def test_opening_conflicts(client):
    # r-001 andes Monday 09:00-10:00 active; r-005 cancelled 13-14 is ignored.
    err(put_sched(client, "andes", weekly(monday=[{"start": "10:00", "end": "20:00"}])),
        409, "opening_conflict", None)
    err(put_sched(client, "andes", weekly(monday=[])), 409, "opening_conflict", None)
    assert client.get("/api/rooms/andes/schedule").json()["weekly"] == weekly()
    # a split that leaves a gap inside the reservation conflicts; touching does not
    assert put_sched(client, "andes", weekly(
        monday=[{"start": "08:00", "end": "09:30"}, {"start": "09:30", "end": "20:00"}])).status_code == 200
    err(put_sched(client, "andes", weekly(
        monday=[{"start": "08:00", "end": "09:30"}, {"start": "09:45", "end": "20:00"}])),
        409, "opening_conflict", None)
    # cancelled reservation does not block: close 13-14 on Monday
    assert put_sched(client, "andes", weekly(
        monday=[{"start": "08:00", "end": "13:00"}, {"start": "14:00", "end": "20:00"}])).status_code == 200
    # exceptions
    err(client.put("/api/rooms/andes/exceptions/2027-03-15", json={"intervals": []}),
        409, "opening_conflict", None)
    assert client.get("/api/rooms/andes/exceptions").json()["exceptions"][0]["date"] == "2027-03-17"
    assert client.put("/api/rooms/andes/exceptions/2027-03-15",
                      json={"intervals": [{"start": "09:00", "end": "11:30"}]}).status_code == 200


def test_delete_exception_conflict(client):
    client.post("/api/rooms", json={"id": "extra", "name": "Extra", "capacity": 5})
    client.put("/api/rooms/extra/exceptions/2027-07-05", json={"intervals": [{"start": "06:00", "end": "22:00"}]})
    # 2027-07-05 is a Monday; book in the exception, then removing it would leave it outside
    assert book(client, room_id="extra", date="2027-07-05", start="06:00", end="07:00").status_code == 201
    err(client.delete("/api/rooms/extra/exceptions/2027-07-05"), 409, "opening_conflict", None)
    assert len(client.get("/api/rooms/extra/exceptions").json()["exceptions"]) == 1


# ---- reschedule ------------------------------------------------------------------------
def patch(client, rid, **body):
    return client.patch(f"/api/reservations/{rid}", json=body)


def test_reschedule_basic(client):
    r = patch(client, "r-001", start="09:30", end="10:15")  # overlaps its own old time
    assert r.status_code == 200
    assert r.json() == {"id": "r-001", "room_id": "andes", "date": D, "start": "09:30",
                        "end": "10:15", "title": "Weekly sync", "attendees": 6, "status": "active"}
    assert client.get("/api/reservations/r-001").json()["start"] == "09:30"
    r = patch(client, "r-001", room_id="titicaca", date="2027-03-16", attendees=10)
    assert r.json()["room_id"] == "titicaca" and r.json()["date"] == "2027-03-16"
    assert r.json()["title"] == "Weekly sync" and r.json()["id"] == "r-001"


def test_reschedule_rejections_leave_unchanged(client):
    before = client.get("/api/reservations/r-001").json()
    err(patch(client, "r-001", start="10:30", end="11:00"), 409, "reservation_conflict", None)
    err(patch(client, "r-001", room_id="atacama", date="2027-03-20"), 422, "outside_opening_hours")
    err(patch(client, "r-001", room_id="atacama", attendees=5), 422, "capacity_exceeded", "attendees")
    err(patch(client, "r-001", attendees=9), 422, "capacity_exceeded", "attendees")
    err(patch(client, "r-001", start="08:00", end="13:00"), 422, "outside_opening_hours")
    err(patch(client, "r-001", room_id="nope"), 404, "room_not_found", "room_id")
    err(patch(client, "r-001", start="11:00"), 422, "invalid_request", "end")
    err(patch(client, "r-001", date="2027-03-17"), 422, "outside_opening_hours")  # andes closed
    err(patch(client, "r-001", title="x"), 422, "invalid_request", "title")
    err(patch(client, "r-001"), 422, "invalid_request", None)
    err(patch(client, "r-001", start="09:10"), 422, "invalid_request", "start")
    err(patch(client, "r-001", attendees=0), 422, "invalid_request", "attendees")
    err(patch(client, "r-001", attendees="3"), 422, "invalid_request", "attendees")
    err(patch(client, "r-999", start="09:00"), 404, "reservation_not_found", None)
    assert client.patch("/api/reservations/r-001", content=b"nope").status_code == 422
    assert client.get("/api/reservations/r-001").json() == before


def test_reschedule_cancelled_and_conflict_ignores_cancelled(client):
    err(patch(client, "r-005", start="14:00", end="15:00"), 409, "reservation_cancelled", None)
    # r-005 cancelled at 13:00-14:00 does not block
    assert patch(client, "r-001", start="13:00", end="14:00").status_code == 200
    # touching other reservation is fine
    assert patch(client, "r-002", start="10:00", end="11:00").status_code == 200
