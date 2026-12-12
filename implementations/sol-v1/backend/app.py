"""Local office reservations. All domain times are plain America/Lima wall times."""

import json
import os
import re
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from datetime import date as calendar_date
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

ROOT = Path(__file__).resolve().parent.parent
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
DEFAULT_WEEKLY = {day: [{"start": "08:00", "end": "20:00"}] for day in WEEKDAYS}


class ApiError(Exception):
    def __init__(self, status, code, message, field=None):
        self.status, self.code, self.message, self.field = status, code, message, field


def invalid(field=None, message="The request body must be a valid JSON object."):
    raise ApiError(422, "invalid_request", message, field)


def initialize(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path, timeout=30) as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS rooms (id TEXT PRIMARY KEY, name TEXT NOT NULL, capacity INTEGER NOT NULL)")
        db.execute("""CREATE TABLE IF NOT EXISTS reservations (
            id TEXT PRIMARY KEY, room_id TEXT NOT NULL REFERENCES rooms(id),
            date TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL,
            title TEXT NOT NULL, attendees INTEGER NOT NULL, status TEXT NOT NULL)""")
        db.execute("CREATE INDEX IF NOT EXISTS schedule ON reservations(room_id, date, status, start, end)")
        db.execute("CREATE TABLE IF NOT EXISTS schedules (room_id TEXT PRIMARY KEY REFERENCES rooms(id), weekly TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS exceptions (room_id TEXT REFERENCES rooms(id), date TEXT, intervals TEXT NOT NULL, PRIMARY KEY(room_id,date))")
        db.execute("CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY)")
        if not db.execute("SELECT 1 FROM metadata WHERE key='seeded'").fetchone():
            seed = json.loads((ROOT / "fixtures/seed.json").read_text())
            db.executemany("INSERT INTO rooms VALUES (:id,:name,:capacity)", seed["rooms"])
            db.executemany("INSERT INTO reservations VALUES (:id,:room_id,:date,:start,:end,:title,:attendees,:status)", seed["reservations"])
            db.executemany("INSERT INTO schedules VALUES (?,?)", [(room, json.dumps(weekly)) for room, weekly in seed.get("schedules", {}).items()])
            db.executemany("INSERT INTO exceptions VALUES (?,?,?)", [(room, item["date"], json.dumps(item["intervals"])) for room, items in seed.get("exceptions", {}).items() for item in items])
            db.execute("INSERT INTO metadata VALUES ('seeded')")


@contextmanager
def connection(request, write=False):
    db = sqlite3.connect(request.app.state.db_path, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        if write:
            db.execute("BEGIN IMMEDIATE")
        yield db
        if write:
            db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def query(request, required=(), optional=()):
    values = {}
    for key, value in request.query_params.multi_items():
        if key in values or key not in (*required, *optional) or value == "":
            invalid(key, f"The {key} parameter is unknown, repeated or empty.")
        values[key] = value
    for key in required:
        if key not in values:
            invalid(key, f"The {key} parameter is required.")
    return values


class DuplicateField(Exception):
    def __init__(self, field):
        self.field = field


def json_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateField(key)
        result[key] = value
    return result


async def body(request, fields, allow_empty=False, partial=False):
    raw = await request.body()
    if not raw and allow_empty:
        return {}
    try:
        value = json.loads(raw, object_pairs_hook=json_pairs,
                           parse_constant=lambda _: invalid())
    except DuplicateField as error:
        field = fields[0] if fields in (("weekly",), ("intervals",)) else error.field
        invalid(field, "Each field must occur only once.")
    except (ValueError, UnicodeError):
        invalid()
    if not isinstance(value, dict):
        invalid()
    for key in value:
        if key not in fields:
            invalid(key, f"The {key} field is not allowed.")
    if partial and not value:
        invalid(None, "At least one field is required.")
    for key in (() if partial else fields):
        if key not in value:
            invalid(key, f"The {key} field is required.")
    return value


def text(value, field, maximum):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= maximum:
        invalid(field, f"The {field} field must contain 1 to {maximum} characters after trimming.")
    return value.strip()


def room_identifier(value, field="id"):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9](?:[a-z0-9]|-(?=[a-z0-9])){0,30}[a-z0-9]", value):
        invalid(field, f"The {field} field must be a 2–32 character lowercase room identifier with single hyphens.")
    return value


def integer(value, field, maximum=None, from_query=False):
    if from_query:
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]+", value) or len(value) > 100:
            invalid(field, f"The {field} parameter must be a positive integer.")
        value = int(value)
    if type(value) is not int or value < 1 or (maximum is not None and value > maximum):
        invalid(field, f"The {field} field must be an integer from 1 to {maximum or 'the room capacity'}.")
    return value


def date(value):
    if not isinstance(value, str) or not re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}", value):
        invalid("date", "The date must use YYYY-MM-DD within the years 2000–2099.")
    try:
        calendar_date.fromisoformat(value)
    except ValueError:
        invalid("date", "The date must be a valid calendar date.")
    return value


def time(value, field):
    if not isinstance(value, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):(?:00|15|30|45)", value):
        invalid(field, f"The {field} time must use HH:MM in 15-minute increments.")


def interval(values):
    # Syntax checks precede all opening-hours and duration checks.
    for field in ("start", "end"):
        time(values[field], field)
    if values["start"] >= values["end"]:
        invalid("end", "The end time must be after the start time.")


def opening_hours(values, openings=None):
    minutes = lambda t: int(t[:2]) * 60 + int(t[3:])
    if values["start"] < "06:00" or values["end"] > "22:00" or not 15 <= minutes(values["end"]) - minutes(values["start"]) <= 240:
        raise ApiError(422, "outside_opening_hours", "The interval must be within 06:00–22:00 and last between 15 minutes and 4 hours.", "end")
    if openings is not None and not contains(openings, values):
        raise ApiError(422, "outside_opening_hours", "The reservation must fit within this room's opening hours on the selected date.", "end")


def validate_intervals(value, field):
    if not isinstance(value, list):
        invalid(field, "Opening intervals must be a list.")
    previous_end = "06:00"
    for item in value:
        if not isinstance(item, dict) or set(item) != {"start", "end"}:
            invalid(field, "Each opening interval must contain start and end only.")
        try:
            interval(item)
        except ApiError:
            invalid(field, "Opening times must use ordered 15-minute intervals.")
        if item["start"] < previous_end or item["end"] > "22:00":
            invalid(field, "Opening intervals must be sorted, non-overlapping and within 06:00–22:00.")
        previous_end = item["end"]
    return value


def validate_weekly(value):
    if not isinstance(value, dict) or set(value) != set(WEEKDAYS):
        invalid("weekly", "The weekly schedule must contain all seven weekdays and nothing else.")
    return {day: validate_intervals(value[day], "weekly") for day in WEEKDAYS}


def merge_intervals(intervals):
    result = []
    for item in intervals:
        if result and result[-1]["end"] == item["start"]:
            result[-1]["end"] = item["end"]
        else:
            result.append(dict(item))
    return result


def contains(openings, values):
    return any(item["start"] <= values["start"] and values["end"] <= item["end"] for item in merge_intervals(openings))


def weekly_schedule(db, room_id):
    row = db.execute("SELECT weekly FROM schedules WHERE room_id=?", (room_id,)).fetchone()
    return json.loads(row["weekly"]) if row else DEFAULT_WEEKLY


def effective_opening(db, room_id, day):
    row = db.execute("SELECT intervals FROM exceptions WHERE room_id=? AND date=?", (room_id, day)).fetchone()
    if row:
        return json.loads(row["intervals"])
    return weekly_schedule(db, room_id)[WEEKDAYS[calendar_date.fromisoformat(day).weekday()]]


def protect_reservations(db, room_id):
    for row in db.execute("SELECT * FROM reservations WHERE room_id=? AND status='active'", (room_id,)):
        if not contains(effective_opening(db, room_id, row["date"]), row):
            raise ApiError(409, "opening_conflict", "The change would place an active reservation outside opening hours.")


def validate_reservation(values):
    if "room_id" in values:
        room_identifier(values["room_id"], "room_id")
    if "date" in values:
        date(values["date"])
    for field in ("start", "end"):
        if field in values:
            time(values[field], field)
    if "start" in values and "end" in values:
        interval(values)
    if "title" in values:
        values["title"] = text(values["title"], "title", 120)
    if "attendees" in values:
        integer(values["attendees"], "attendees")


def check_booking(db, values, exclude_id=""):
    room = get_room(db, values["room_id"], "room_id")
    opening_hours(values, effective_opening(db, values["room_id"], values["date"]))
    if values["attendees"] > room["capacity"]:
        raise ApiError(422, "capacity_exceeded", "The attendee count exceeds this room's capacity.", "attendees")
    # Half-open intervals overlap only when both boundaries cross strictly.
    if db.execute("""SELECT 1 FROM reservations WHERE room_id=:room_id AND date=:date
        AND status='active' AND start < :end AND end > :start AND id != :exclude_id""", {**values, "exclude_id": exclude_id}).fetchone():
        raise ApiError(409, "reservation_conflict", "This room is already booked during the requested interval.")


def get_room(db, identifier, field=None):
    row = db.execute("SELECT * FROM rooms WHERE id=?", (identifier,)).fetchone()
    if row is None:
        raise ApiError(404, "room_not_found", "The requested room does not exist.", field)
    return dict(row)


def get_reservation(db, identifier):
    row = db.execute("SELECT * FROM reservations WHERE id=?", (identifier,)).fetchone()
    if row is None:
        raise ApiError(404, "reservation_not_found", "The requested reservation does not exist.")
    return dict(row)


def create_app(data_dir=None):
    @asynccontextmanager
    async def lifespan(app):
        app.state.db_path = Path(data_dir or os.environ.get("DATA_DIR", "./data")) / "rooms.sqlite3"
        initialize(app.state.db_path)
        yield

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.exception_handler(ApiError)
    async def api_error(request, error):
        return JSONResponse(status_code=error.status, content={"error": {
            "code": error.code, "message": error.message, "field": error.field}})

    @app.exception_handler(HTTPException)
    async def http_error(request, error):
        return JSONResponse(status_code=error.status_code, content={"error": {
            "code": "invalid_request", "message": "The requested route or method is not available.", "field": None}})

    @app.get("/api/rooms")
    async def rooms(request: Request):
        query(request)
        with connection(request) as db:
            return {"rooms": [dict(r) for r in db.execute("SELECT * FROM rooms ORDER BY id")]}

    @app.post("/api/rooms", status_code=201)
    async def register(request: Request):
        query(request)
        values = await body(request, ("id", "name", "capacity"))
        room_identifier(values["id"])
        values["name"] = text(values["name"], "name", 80)
        integer(values["capacity"], "capacity", 200)
        with connection(request, True) as db:
            if db.execute("SELECT 1 FROM rooms WHERE id=?", (values["id"],)).fetchone():
                raise ApiError(409, "room_exists", "A room with this ID is already registered.", "id")
            db.execute("INSERT INTO rooms VALUES (:id,:name,:capacity)", values)
        return values

    @app.get("/api/rooms/{room_id}")
    async def room(room_id: str, request: Request):
        query(request)
        with connection(request) as db:
            return get_room(db, room_id)

    @app.get("/api/rooms/{room_id}/schedule")
    async def schedule(room_id: str, request: Request):
        query(request)
        with connection(request) as db:
            get_room(db, room_id)
            return {"room_id": room_id, "weekly": weekly_schedule(db, room_id)}

    @app.put("/api/rooms/{room_id}/schedule")
    async def save_schedule(room_id: str, request: Request):
        query(request)
        values = await body(request, ("weekly",))
        weekly = validate_weekly(values["weekly"])
        with connection(request, True) as db:
            get_room(db, room_id)
            db.execute("INSERT INTO schedules VALUES (?,?) ON CONFLICT(room_id) DO UPDATE SET weekly=excluded.weekly", (room_id, json.dumps(weekly)))
            protect_reservations(db, room_id)
            return {"room_id": room_id, "weekly": weekly}

    @app.get("/api/rooms/{room_id}/exceptions")
    async def exceptions(room_id: str, request: Request):
        query(request)
        with connection(request) as db:
            get_room(db, room_id)
            rows = db.execute("SELECT date,intervals FROM exceptions WHERE room_id=? ORDER BY date", (room_id,))
            return {"room_id": room_id, "exceptions": [{"date": row["date"], "intervals": json.loads(row["intervals"])} for row in rows]}

    @app.put("/api/rooms/{room_id}/exceptions/{day}")
    async def save_exception(room_id: str, day: str, request: Request):
        query(request)
        date(day)
        values = await body(request, ("intervals",))
        validate_intervals(values["intervals"], "intervals")
        with connection(request, True) as db:
            get_room(db, room_id)
            db.execute("INSERT INTO exceptions VALUES (?,?,?) ON CONFLICT(room_id,date) DO UPDATE SET intervals=excluded.intervals", (room_id, day, json.dumps(values["intervals"])))
            protect_reservations(db, room_id)
            return {"date": day, **values}

    @app.delete("/api/rooms/{room_id}/exceptions/{day}", status_code=204)
    async def delete_exception(room_id: str, day: str, request: Request):
        query(request)
        date(day)
        with connection(request, True) as db:
            get_room(db, room_id)
            if db.execute("DELETE FROM exceptions WHERE room_id=? AND date=?", (room_id, day)).rowcount == 0:
                raise ApiError(404, "exception_not_found", "The requested exception does not exist.")
            protect_reservations(db, room_id)
        return Response(status_code=204)

    @app.get("/api/availability")
    async def availability(request: Request):
        values = query(request, ("date", "start", "end", "attendees"))
        date(values["date"])
        interval(values)
        values["attendees"] = integer(values["attendees"], "attendees", from_query=True)
        opening_hours(values)
        with connection(request) as db:
            result = db.execute("""SELECT * FROM rooms r WHERE capacity >= :attendees
                AND NOT EXISTS (SELECT 1 FROM reservations b WHERE b.room_id=r.id
                AND b.date=:date AND b.status='active' AND b.start < :end AND b.end > :start)
                ORDER BY r.id""", {**values, "attendees": min(values["attendees"], 201)})
            return {**values, "rooms": [dict(r) for r in result if contains(effective_opening(db, r["id"], values["date"]), values)]}

    @app.get("/api/rooms/{room_id}/free-intervals")
    async def free_intervals(room_id: str, request: Request):
        values = query(request, ("date",))
        date(values["date"])
        with connection(request) as db:
            get_room(db, room_id)
            busy = list(db.execute("SELECT start,end FROM reservations WHERE room_id=? AND date=? AND status='active' ORDER BY start", (room_id, values["date"])))
            intervals = []
            for opening in merge_intervals(effective_opening(db, room_id, values["date"])):
                cursor = opening["start"]
                for row in busy:
                    if row["end"] <= cursor or row["start"] >= opening["end"]:
                        continue
                    if cursor < row["start"]:
                        intervals.append({"start": cursor, "end": row["start"]})
                    cursor = max(cursor, row["end"])
                if cursor < opening["end"]:
                    intervals.append({"start": cursor, "end": opening["end"]})
            return {"room_id": room_id, **values, "intervals": intervals}

    @app.get("/api/reservations")
    async def reservations(request: Request):
        values = query(request, ("date",), ("room_id",))
        date(values["date"])
        with connection(request) as db:
            if "room_id" in values:
                get_room(db, values["room_id"], "room_id")
            rows = db.execute("""SELECT * FROM reservations WHERE date=:date
                AND (:room_id IS NULL OR room_id=:room_id) ORDER BY room_id,start,id""", {"room_id": None, **values})
            return {"reservations": [dict(r) for r in rows]}

    @app.get("/api/reservations/{reservation_id}")
    async def reservation(reservation_id: str, request: Request):
        query(request)
        with connection(request) as db:
            return get_reservation(db, reservation_id)

    @app.post("/api/reservations", status_code=201)
    async def book(request: Request):
        query(request)
        values = await body(request, ("room_id", "date", "start", "end", "title", "attendees"))
        validate_reservation(values)
        with connection(request, True) as db:
            check_booking(db, values)
            identifier = "r-" + uuid4().hex
            while db.execute("SELECT 1 FROM reservations WHERE id=?", (identifier,)).fetchone():
                identifier = "r-" + uuid4().hex
            result = {"id": identifier, **values, "status": "active"}
            db.execute("INSERT INTO reservations VALUES (:id,:room_id,:date,:start,:end,:title,:attendees,:status)", result)
        return result

    @app.patch("/api/reservations/{reservation_id}")
    async def reschedule(reservation_id: str, request: Request):
        query(request)
        changes = await body(request, ("room_id", "date", "start", "end", "attendees"), partial=True)
        validate_reservation(changes)
        with connection(request, True) as db:
            result = {**get_reservation(db, reservation_id), **changes}
            validate_reservation(result)
            if result["status"] == "cancelled":
                raise ApiError(409, "reservation_cancelled", "A cancelled reservation cannot be rescheduled.")
            check_booking(db, result, reservation_id)
            db.execute("""UPDATE reservations SET room_id=:room_id,date=:date,start=:start,
                end=:end,attendees=:attendees WHERE id=:id""", result)
            return result

    @app.post("/api/reservations/{reservation_id}/cancel")
    async def cancel(reservation_id: str, request: Request):
        query(request)
        await body(request, (), allow_empty=True)
        with connection(request, True) as db:
            result = get_reservation(db, reservation_id)
            if result["status"] == "active":
                db.execute("UPDATE reservations SET status='cancelled' WHERE id=?", (reservation_id,))
                result["status"] = "cancelled"
            return result

    @app.get("/")
    async def index():
        return FileResponse(ROOT / "dist/index.html")

    app.mount("/assets", StaticFiles(directory=ROOT / "dist/assets", check_dir=False))
    return app


app = create_app()
