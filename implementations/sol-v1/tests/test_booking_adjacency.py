"""Half-open booking boundaries must agree across reads and reservation writes."""

import pytest

from test_api import DAY, error


@pytest.mark.parametrize("method", ["POST", "PATCH"])
@pytest.mark.parametrize("start,end,status", [
    ("08:30", "09:00", 201),  # Ends at Weekly sync's start.
    ("10:00", "10:30", 201),  # Reported gap: touches both seed reservations.
    ("11:30", "12:00", 201),  # Starts at Design review's end.
    ("09:45", "10:15", 409),  # Actually overlaps Weekly sync.
    ("10:15", "10:45", 409),  # Actually overlaps Design review.
])
def test_half_open_booking_and_reschedule(client, method, start, end, status):
    payload = {"room_id": "andes", "date": DAY, "start": start, "end": end,
               "title": "Client call", "attendees": 4}
    path = "/api/reservations"
    if method == "PATCH":
        # A separate date gives rescheduling an independent source reservation.
        source = client.post(path, json={**payload, "date": "2027-03-16"})
        assert source.status_code == 201, source.text
        original = source.json()
        path += f'/{original["id"]}'

    listing = f"/api/reservations?date={DAY}&room_id=andes"
    before = client.get(listing).json()["reservations"]
    search = {key: payload[key] for key in ("date", "start", "end", "attendees")}
    availability = client.get("/api/availability", params=search)
    assert availability.status_code == 200
    assert ("andes" in [room["id"] for room in availability.json()["rooms"]]) == (status == 201)

    response = client.request(method, path, json=payload if method == "POST" else {"date": DAY})
    if status == 409:
        error(response, 409, "reservation_conflict", None)
        assert client.get(listing).json()["reservations"] == before
        if method == "PATCH":
            assert client.get(path).json() == original
        return

    assert response.status_code == (201 if method == "POST" else 200), response.text
    reservation = response.json()
    assert reservation == {**payload, "id": reservation["id"], "status": "active"}
    if method == "PATCH":
        assert reservation["id"] == original["id"]
    assert client.get(f'/api/reservations/{reservation["id"]}').json() == reservation
    after = client.get(listing).json()["reservations"]
    assert reservation in after
    assert [row for row in after if row["id"] != reservation["id"]] == before
    assert "andes" not in [room["id"] for room in client.get("/api/availability", params=search).json()["rooms"]]
    if (start, end) == ("10:00", "10:30"):
        assert client.get(f"/api/rooms/andes/free-intervals?date={DAY}").json()["intervals"] == [
            {"start": "08:00", "end": "09:00"}, {"start": "11:30", "end": "20:00"}]
