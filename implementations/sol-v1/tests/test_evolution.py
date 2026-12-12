"""Evolution contracts: effective hours, atomic configuration changes and rescheduling."""
import copy
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from backend.app import DEFAULT_WEEKLY, ROOT, WEEKDAYS, create_app
from test_api import BOOKING, DAY, SEARCH, error


def span(start, end):
    return {"start": start, "end": end}


def weekly(intervals):
    return {day: copy.deepcopy(intervals) for day in WEEKDAYS}


def free(client, room, day):
    return client.get(f"/api/rooms/{room}/free-intervals", params={"date": day}).json()["intervals"]


def available(client, day, start, end):
    return [r["id"] for r in client.get('/api/availability', params={**SEARCH, "date": day, "start": start, "end": end}).json()["rooms"]]


def test_seed_schedules_exceptions_and_defaults(client):
    seed = json.loads((ROOT / 'fixtures/seed.json').read_text())
    for room in seed['rooms']:
        name = room['id']
        assert client.get(f'/api/rooms/{name}/schedule').json() == {"room_id": name, "weekly": seed['schedules'].get(name, DEFAULT_WEEKLY)}
        assert client.get(f'/api/rooms/{name}/exceptions').json() == {"room_id": name, "exceptions": seed['exceptions'].get(name, [])}
    client.post('/api/rooms', json={"id": "new", "name": "New", "capacity": 9})
    assert client.get('/api/rooms/new/schedule').json()['weekly'] == DEFAULT_WEEKLY
    assert free(client, 'andes', '2027-03-17') == []
    assert free(client, 'atacama', '2027-03-20') == []
    assert free(client, 'titicaca', '2027-03-20') == [span('09:00', '13:00')]
    assert free(client, 'titicaca', '2027-03-19') == [span('10:00', '15:00')]
    assert free(client, 'titicaca', DAY) == [span('07:00', '12:00'), span('13:00', '14:00'), span('16:00', '19:00')]
    assert available(client, DAY, '07:00', '08:00') == ['titicaca']
    assert 'titicaca' not in available(client, DAY, '11:00', '13:15')
    assert 'atacama' not in available(client, '2027-03-20', '10:00', '10:30')
    assert 'andes' not in available(client, '2027-03-17', '10:00', '10:30')


def test_touching_hours_and_gaps(client):
    path = '/api/rooms/andes/exceptions/2027-03-18'
    hours = [span('06:00', '08:00'), span('08:00', '10:00'), span('12:00', '22:00')]
    response = client.put(path, json={"intervals": hours})
    assert response.status_code == 200 and response.json() == {"date": '2027-03-18', "intervals": hours}
    assert free(client, 'andes', '2027-03-18') == [span('06:00', '10:00'), span('12:00', '22:00')]
    booking = {**BOOKING, "date": '2027-03-18', "start": '06:00', "end": '10:00'}
    assert client.post('/api/reservations', json=booking).status_code == 201
    assert free(client, 'andes', '2027-03-18') == [span('12:00', '22:00')]
    for start, end in [('09:45', '12:15'), ('05:45', '06:00'), ('21:45', '22:15'), ('12:00', '16:15')]:
        error(client.post('/api/reservations', json={**booking, 'start': start, 'end': end}), 422, 'outside_opening_hours', 'end')
    assert client.post('/api/reservations', json={**booking, 'start': '21:45', 'end': '22:00'}).status_code == 201


@pytest.mark.parametrize('value', [None, {}, 'hours', [None], [span('08:00', '08:00')], [span('08:00', '07:00')], [span('05:45', '08:00')], [span('21:00', '22:15')], [span('08:05', '09:00')], [span('8:00', '09:00')], [span('09:00', '10:00'), span('08:00', '09:00')], [span('08:00', '10:00'), span('09:00', '11:00')], [{'start': '08:00'}], [{**span('08:00', '09:00'), 'extra': 0}]])
def test_invalid_openings(client, value):
    error(client.put('/api/rooms/andes/exceptions/2027-03-18', json={'intervals': value}), 422, 'invalid_request', 'intervals')
    error(client.put('/api/rooms/andes/schedule', json={'weekly': {**DEFAULT_WEEKLY, 'monday': value}}), 422, 'invalid_request', 'weekly')


@pytest.mark.parametrize('value', [None, [], {}, {day: [] for day in WEEKDAYS[:-1]}, {**DEFAULT_WEEKLY, 'holiday': []}])
def test_invalid_weekly(client, value):
    error(client.put('/api/rooms/andes/schedule', json={'weekly': value}), 422, 'invalid_request', 'weekly')


def test_evolution_validation_and_unknowns(client):
    error(client.put('/api/rooms/andes/schedule', json={}), 422, 'invalid_request', 'weekly')
    error(client.put('/api/rooms/andes/schedule', content='{"weekly":{"monday":[],"monday":[]}}'), 422, 'invalid_request', 'weekly')
    error(client.put('/api/rooms/andes/exceptions/2027-03-18', content='{"intervals":[{"start":"08:00","start":"09:00","end":"10:00"}]}'), 422, 'invalid_request', 'intervals')
    for method in (client.put, client.delete):
        error(method('/api/rooms/andes/exceptions/2027-02-29', **({'json': {'intervals': []}} if method == client.put else {})), 422, 'invalid_request', 'date')
    for path in ('schedule', 'exceptions'):
        error(client.get(f'/api/rooms/unknown/{path}'), 404, 'room_not_found', None)
        error(client.get(f'/api/rooms/andes/{path}?date=2027-03-15'), 422, 'invalid_request', 'date')
    error(client.put('/api/rooms/unknown/schedule', json={'weekly': DEFAULT_WEEKLY}), 404, 'room_not_found', None)
    error(client.put('/api/rooms/unknown/exceptions/2027-03-18', json={'intervals': []}), 404, 'room_not_found', None)
    error(client.delete('/api/rooms/unknown/exceptions/2027-03-18'), 404, 'room_not_found', None)
    error(client.delete('/api/rooms/andes/exceptions/2027-03-18'), 404, 'exception_not_found', None)


def test_atomic_opening_changes_and_cancelled_ignored(client):
    path = '/api/rooms/andes/schedule'
    original = client.get(path).json()
    error(client.put(path, json={'weekly': weekly([])}), 409, 'opening_conflict', None)
    assert client.get(path).json() == original
    error(client.put('/api/rooms/andes/exceptions/' + DAY, json={'intervals': []}), 409, 'opening_conflict', None)
    assert client.get('/api/rooms/andes/exceptions').json()['exceptions'] == [{'date': '2027-03-17', 'intervals': []}]
    # Active reservations fit the exception even if the weekly schedule is closed.
    hours = [span('09:00', '12:00')]
    assert client.put('/api/rooms/andes/exceptions/' + DAY, json={'intervals': hours}).status_code == 200
    assert client.put(path, json={'weekly': weekly([])}).status_code == 200
    error(client.delete('/api/rooms/andes/exceptions/' + DAY), 409, 'opening_conflict', None)
    assert free(client, 'andes', DAY) == [span('10:00', '10:30'), span('11:30', '12:00')]
    for reservation in ('r-001', 'r-002'):
        client.post(f'/api/reservations/{reservation}/cancel')
    # The cancelled 13:00 reservation does not prevent closing the date.
    assert client.put('/api/rooms/andes/exceptions/' + DAY, json={'intervals': []}).status_code == 200
    deleted = client.delete('/api/rooms/andes/exceptions/' + DAY)
    assert deleted.status_code == 204 and deleted.content == b''
    assert free(client, 'andes', DAY) == []


def test_reschedule_all_fields_and_self_overlap(client):
    path = '/api/reservations/r-001'
    original = client.get(path).json()
    assert client.patch(path, json={'start': '09:15'}).json() == {**original, 'start': '09:15'}
    assert client.patch(path, json={'attendees': 6}).status_code == 200
    changes = {'room_id': 'titicaca', 'date': '2027-03-18', 'start': '07:00', 'end': '08:00', 'attendees': 12}
    changed = client.patch(path, json=changes)
    assert changed.status_code == 200 and changed.json() == {**original, **changes}
    assert client.get(path).json() == changed.json()
    assert available(client, DAY, '09:00', '10:00') == ['andes', 'titicaca']
    assert client.post('/api/reservations', json={**BOOKING, 'start': '09:00', 'end': '10:00'}).status_code == 201


@pytest.mark.parametrize('changes,status,code,field', [
    ({}, 422, 'invalid_request', None), ({'title': 'changed'}, 422, 'invalid_request', 'title'),
    ({'status': 'cancelled'}, 422, 'invalid_request', 'status'), ({'attendees': True}, 422, 'invalid_request', 'attendees'),
    ({'date': '2027-02-29'}, 422, 'invalid_request', 'date'), ({'start': '09:05'}, 422, 'invalid_request', 'start'),
    ({'start': '10:00'}, 422, 'invalid_request', 'end'), ({'attendees': 9}, 422, 'capacity_exceeded', 'attendees'),
    ({'room_id': 'unknown'}, 404, 'room_not_found', 'room_id'), ({'room_id': 'atacama'}, 422, 'capacity_exceeded', 'attendees'),
    ({'date': '2027-03-17'}, 422, 'outside_opening_hours', 'end'), ({'start': '08:00', 'end': '12:15'}, 422, 'outside_opening_hours', 'end'),
    ({'start': '10:30', 'end': '11:30'}, 409, 'reservation_conflict', None),
])
def test_rejected_reschedule_preserves_record(client, changes, status, code, field):
    path = '/api/reservations/r-001'
    original = client.get(path).json()
    error(client.patch(path, json=changes), status, code, field)
    assert client.get(path).json() == original


def test_cancelled_and_unknown_reschedule(client):
    original = client.get('/api/reservations/r-005').json()
    error(client.patch('/api/reservations/r-005', json={'date': '2027-03-18'}), 409, 'reservation_cancelled', None)
    assert client.get('/api/reservations/r-005').json() == original
    error(client.patch('/api/reservations/missing', json={'date': DAY}), 404, 'reservation_not_found', None)
    error(client.patch('/api/reservations/r-005', json={'attendees': 0}), 422, 'invalid_request', 'attendees')


def test_evolution_persistence_and_read_only(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        assert client.put('/api/rooms/atacama/schedule', json={'weekly': weekly([span('06:00', '22:00')])}).status_code == 200
        assert client.put('/api/rooms/andes/exceptions/2027-03-18', json={'intervals': []}).status_code == 200
        assert client.patch('/api/reservations/r-001', json={'date': '2027-03-16'}).status_code == 200
        database = tmp_path / 'rooms.sqlite3'
        digest = hashlib.sha256(database.read_bytes()).digest()
        for endpoint in ('rooms/atacama/schedule', 'rooms/andes/exceptions', 'rooms/andes/free-intervals?date=2027-03-18'):
            assert client.get('/api/' + endpoint).status_code == 200
        error(client.put('/api/rooms/atacama/schedule', json={'weekly': weekly([])}), 409, 'opening_conflict', None)
        error(client.patch('/api/reservations/r-001', json={'attendees': 100}), 422, 'capacity_exceeded', 'attendees')
        assert hashlib.sha256(database.read_bytes()).digest() == digest
    with TestClient(create_app(tmp_path)) as client:
        assert client.get('/api/rooms/atacama/schedule').json()['weekly'] == weekly([span('06:00', '22:00')])
        assert free(client, 'andes', '2027-03-18') == []
        assert client.get('/api/reservations/r-001').json()['date'] == '2027-03-16'


def test_concurrent_closure_and_booking(tmp_path):
    with TestClient(create_app(tmp_path)) as a, TestClient(create_app(tmp_path)) as b:
        with ThreadPoolExecutor(max_workers=2) as pool:
            close = pool.submit(a.put, '/api/rooms/andes/exceptions/2027-03-18', json={'intervals': []})
            book = pool.submit(b.post, '/api/reservations', json={**BOOKING, 'date': '2027-03-18'})
            assert (close.result().status_code, book.result().status_code) in ((200, 422), (409, 201))
