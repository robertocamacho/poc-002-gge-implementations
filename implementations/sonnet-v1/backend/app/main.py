"""FastAPI application: JSON API under /api and the built React UI at /."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import rules
from .db import Database
from .rules import ApiError, invalid

ROOT = Path(__file__).resolve().parents[2]
SEED_PATH = ROOT / "fixtures" / "seed.json"
DIST = Path(os.environ.get("FRONTEND_DIST", ROOT / "frontend" / "dist"))


def error_response(err: ApiError) -> JSONResponse:
    return JSONResponse(
        status_code=err.status,
        content={"error": {"code": err.code, "message": err.message, "field": err.field}},
    )


def room_not_found(field: str | None) -> ApiError:
    return ApiError(404, "room_not_found", "The room does not exist.", field)


def reservation_not_found() -> ApiError:
    return ApiError(404, "reservation_not_found", "The reservation does not exist.", None)


def query_params(request: Request, required: list[str], optional: list[str] = ()) -> dict[str, str]:
    """Strict query parsing: no unknown, repeated, missing or empty parameters."""
    out: dict[str, str] = {}
    allowed = set(required) | set(optional)
    for key in dict.fromkeys(request.query_params.keys()):
        if key not in allowed:
            raise invalid(f"Unknown query parameter '{key}'.", key)
        values = request.query_params.getlist(key)
        if len(values) > 1:
            raise invalid(f"Query parameter '{key}' must not be repeated.", key)
        if values[0] == "":
            raise invalid(f"Query parameter '{key}' must not be empty.", key)
        out[key] = values[0]
    for key in required:
        if key not in out:
            raise invalid(f"Query parameter '{key}' is required.", key)
    return out


async def json_body(request: Request, allowed: list[str], required: list[str]) -> dict[str, Any]:
    raw = await request.body()
    try:
        body = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise invalid("The request body must be valid JSON.", None) from None
    return check_body(body, allowed, required)


def check_body(body: Any, allowed: list[str], required: list[str]) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise invalid("The request body must be a JSON object.", None)
    for key in body:
        if key not in allowed:
            raise invalid(f"Unknown field '{key}'.", key)
    for key in required:
        if key not in body:
            raise invalid(f"Field '{key}' is required.", key)
    return body


def create_app(data_dir: str | os.PathLike | None = None) -> FastAPI:
    data_path = Path(data_dir or os.environ.get("DATA_DIR") or "data")
    db = Database(data_path, SEED_PATH)
    app = FastAPI(title="Meeting-room reservations", docs_url=None, redoc_url=None,
                  openapi_url=None)
    app.state.db = db

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, err: ApiError):
        return error_response(err)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException):
        if exc.status_code == 405:
            code, msg = "method_not_allowed", "This method is not allowed for the resource."
        else:
            code, msg = "not_found", "The requested resource does not exist."
        return error_response(ApiError(exc.status_code, code, msg, None))

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception):
        return error_response(ApiError(500, "internal_error", "An unexpected error occurred.", None))

    def get_room(room_id: str) -> dict[str, Any] | None:
        return db.one("SELECT id, name, capacity FROM rooms WHERE id = ?", (room_id,))

    RES_COLS = "id, room_id, date, start, end, title, attendees, status"

    def tx_query(conn):
        return lambda sql, params=(): [dict(r) for r in conn.execute(sql, params).fetchall()]

    def weekly_for(q, room_id: str) -> dict[str, list[dict[str, str]]]:
        rows = q("SELECT weekly FROM schedules WHERE room_id = ?", (room_id,))
        return json.loads(rows[0]["weekly"]) if rows else rules.default_weekly()

    def exceptions_for(q, room_id: str) -> dict[str, list[dict[str, str]]]:
        rows = q("SELECT date, intervals FROM exceptions WHERE room_id = ? ORDER BY date",
                 (room_id,))
        return {r["date"]: json.loads(r["intervals"]) for r in rows}

    def opening_on(date: str, weekly, exceptions) -> list[dict[str, str]]:
        if date in exceptions:
            return exceptions[date]
        return weekly[rules.weekday_name(date)]

    def effective_opening(q, room_id: str, date: str) -> list[dict[str, str]]:
        rows = q("SELECT intervals FROM exceptions WHERE room_id = ? AND date = ?",
                 (room_id, date))
        if rows:
            return json.loads(rows[0]["intervals"])
        return weekly_for(q, room_id)[rules.weekday_name(date)]

    def ensure_no_opening_conflict(q, room_id: str, weekly, exceptions) -> None:
        for r in q("SELECT date, start, end FROM reservations WHERE room_id = ?"
                   " AND status = 'active'", (room_id,)):
            if not rules.contained(r["start"], r["end"], opening_on(r["date"], weekly, exceptions)):
                raise ApiError(409, "opening_conflict",
                               "An active reservation would fall outside the new opening hours.",
                               None)

    # ---- rooms -------------------------------------------------------
    @app.get("/api/rooms")
    def list_rooms():
        return {"rooms": db.query("SELECT id, name, capacity FROM rooms ORDER BY id")}

    @app.get("/api/rooms/{room_id}")
    def read_room(room_id: str):
        room = get_room(room_id)
        if room is None:
            raise room_not_found(None)
        return room

    @app.post("/api/rooms", status_code=201)
    async def create_room(request: Request):
        body = await json_body(request, ["id", "name", "capacity"], ["id", "name", "capacity"])
        rid = rules.parse_room_id(body["id"], "id")
        name = rules.parse_text(body["name"], "name", 80)
        capacity = rules.parse_int_json(body["capacity"], "capacity", 1, 200)
        with db.transaction() as conn:
            if conn.execute("SELECT 1 FROM rooms WHERE id = ?", (rid,)).fetchone():
                raise ApiError(409, "room_exists", "A room with this id is already registered.", "id")
            conn.execute("INSERT INTO rooms VALUES (?,?,?)", (rid, name, capacity))
        return {"id": rid, "name": name, "capacity": capacity}

    # ---- availability ------------------------------------------------
    @app.get("/api/availability")
    def availability(request: Request):
        p = query_params(request, ["date", "start", "end", "attendees"])
        date = rules.parse_date(p["date"], "date")
        start, end = rules.parse_interval(p["start"], p["end"])
        attendees = rules.parse_int_text(p["attendees"], "attendees", 1)
        rules.check_query_interval(start, end)
        candidates = db.query(
            "SELECT id, name, capacity FROM rooms r WHERE capacity >= ? AND NOT EXISTS ("
            " SELECT 1 FROM reservations x WHERE x.room_id = r.id AND x.date = ?"
            " AND x.status = 'active' AND x.start < ? AND x.end > ?) ORDER BY id",
            (attendees, date, end, start),
        )
        rooms = [r for r in candidates
                 if rules.contained(start, end, effective_opening(db.query, r["id"], date))]
        return {"date": date, "start": start, "end": end, "attendees": attendees, "rooms": rooms}

    @app.get("/api/rooms/{room_id}/free-intervals")
    def free_intervals(room_id: str, request: Request):
        p = query_params(request, ["date"])
        date = rules.parse_date(p["date"], "date")
        if get_room(room_id) is None:
            raise room_not_found(None)
        busy = db.query(
            "SELECT start, end FROM reservations WHERE room_id = ? AND date = ?"
            " AND status = 'active'", (room_id, date))
        opening = effective_opening(db.query, room_id, date)
        return {"room_id": room_id, "date": date,
                "intervals": rules.free_intervals(opening, [(b["start"], b["end"]) for b in busy])}

    # ---- schedules and exceptions -------------------------------------
    @app.get("/api/rooms/{room_id}/schedule")
    def read_schedule(room_id: str):
        if get_room(room_id) is None:
            raise room_not_found(None)
        return {"room_id": room_id, "weekly": weekly_for(db.query, room_id)}

    @app.put("/api/rooms/{room_id}/schedule")
    async def put_schedule(room_id: str, request: Request):
        body = await json_body(request, ["weekly"], ["weekly"])
        weekly = rules.parse_weekly(body["weekly"])
        with db.transaction() as conn:
            q = tx_query(conn)
            if conn.execute("SELECT 1 FROM rooms WHERE id = ?", (room_id,)).fetchone() is None:
                raise room_not_found(None)
            ensure_no_opening_conflict(q, room_id, weekly, exceptions_for(q, room_id))
            conn.execute("INSERT OR REPLACE INTO schedules VALUES (?,?)",
                         (room_id, json.dumps(weekly)))
        return {"room_id": room_id, "weekly": weekly}

    @app.get("/api/rooms/{room_id}/exceptions")
    def list_exceptions(room_id: str):
        if get_room(room_id) is None:
            raise room_not_found(None)
        ex = exceptions_for(db.query, room_id)
        return {"room_id": room_id,
                "exceptions": [{"date": d, "intervals": ex[d]} for d in sorted(ex)]}

    @app.put("/api/rooms/{room_id}/exceptions/{date}")
    async def put_exception(room_id: str, date: str, request: Request):
        date = rules.parse_date(date, "date")
        body = await json_body(request, ["intervals"], ["intervals"])
        intervals = rules.parse_opening_intervals(body["intervals"], "intervals")
        with db.transaction() as conn:
            q = tx_query(conn)
            if conn.execute("SELECT 1 FROM rooms WHERE id = ?", (room_id,)).fetchone() is None:
                raise room_not_found(None)
            ex = exceptions_for(q, room_id)
            ex[date] = intervals
            ensure_no_opening_conflict(q, room_id, weekly_for(q, room_id), ex)
            conn.execute("INSERT OR REPLACE INTO exceptions VALUES (?,?,?)",
                         (room_id, date, json.dumps(intervals)))
        return {"date": date, "intervals": intervals}

    @app.delete("/api/rooms/{room_id}/exceptions/{date}", status_code=204)
    def delete_exception(room_id: str, date: str):
        date = rules.parse_date(date, "date")
        with db.transaction() as conn:
            q = tx_query(conn)
            if conn.execute("SELECT 1 FROM rooms WHERE id = ?", (room_id,)).fetchone() is None:
                raise room_not_found(None)
            ex = exceptions_for(q, room_id)
            if date not in ex:
                raise ApiError(404, "exception_not_found",
                               "No exception exists for that date.", None)
            del ex[date]
            ensure_no_opening_conflict(q, room_id, weekly_for(q, room_id), ex)
            conn.execute("DELETE FROM exceptions WHERE room_id = ? AND date = ?", (room_id, date))
        return Response(status_code=204)

    # ---- reservations ------------------------------------------------
    @app.get("/api/reservations")
    def list_reservations(request: Request):
        p = query_params(request, ["date"], ["room_id"])
        date = rules.parse_date(p["date"], "date")
        sql = f"SELECT {RES_COLS} FROM reservations WHERE date = ?"
        args: tuple = (date,)
        if "room_id" in p:
            if get_room(p["room_id"]) is None:
                raise room_not_found("room_id")
            sql += " AND room_id = ?"
            args += (p["room_id"],)
        rows = db.query(sql + " ORDER BY room_id, start, id", args)
        return {"reservations": rows}

    @app.get("/api/reservations/{reservation_id}")
    def read_reservation(reservation_id: str):
        row = db.one(f"SELECT {RES_COLS} FROM reservations WHERE id = ?", (reservation_id,))
        if row is None:
            raise reservation_not_found()
        return row

    @app.post("/api/reservations", status_code=201)
    async def create_reservation(request: Request):
        fields = ["room_id", "date", "start", "end", "title", "attendees"]
        body = await json_body(request, fields, fields)
        room_id = body["room_id"]
        if not isinstance(room_id, str) or room_id == "":
            raise invalid("'room_id' must be a non-empty string.", "room_id")
        date = rules.parse_date(body["date"], "date")
        start, end = rules.parse_interval(body["start"], body["end"])
        title = rules.parse_text(body["title"], "title", 120)
        attendees = rules.parse_int_json(body["attendees"], "attendees", 1)
        with db.transaction() as conn:
            room = conn.execute("SELECT capacity FROM rooms WHERE id = ?", (room_id,)).fetchone()
            if room is None:
                raise room_not_found("room_id")
            rules.check_interval_rules(start, end, effective_opening(tx_query(conn), room_id, date))
            if attendees > room["capacity"]:
                raise ApiError(422, "capacity_exceeded",
                               f"The room holds at most {room['capacity']} attendees.", "attendees")
            clash = conn.execute(
                "SELECT 1 FROM reservations WHERE room_id = ? AND date = ? AND status = 'active'"
                " AND start < ? AND end > ?", (room_id, date, end, start)).fetchone()
            if clash:
                raise ApiError(409, "reservation_conflict",
                               "The room is already booked during part of that time.", None)
            cur = conn.execute(
                "INSERT INTO reservations (id, room_id, date, start, end, title, attendees, status)"
                " VALUES ('pending', ?,?,?,?,?,?, 'active')",
                (room_id, date, start, end, title, attendees))
            rid = f"r-{cur.lastrowid:03d}"
            conn.execute("UPDATE reservations SET id = ? WHERE seq = ?", (rid, cur.lastrowid))
        return {"id": rid, "room_id": room_id, "date": date, "start": start, "end": end,
                "title": title, "attendees": attendees, "status": "active"}

    @app.patch("/api/reservations/{reservation_id}")
    async def reschedule_reservation(reservation_id: str, request: Request):
        fields = ["room_id", "date", "start", "end", "attendees"]
        body = await json_body(request, fields, [])
        if not body:
            raise invalid("At least one field must be provided.", None)
        new: dict[str, Any] = {}
        if "room_id" in body:
            if not isinstance(body["room_id"], str) or body["room_id"] == "":
                raise invalid("'room_id' must be a non-empty string.", "room_id")
            new["room_id"] = body["room_id"]
        if "date" in body:
            new["date"] = rules.parse_date(body["date"], "date")
        if "start" in body:
            new["start"] = rules.parse_time(body["start"], "start")
        if "end" in body:
            new["end"] = rules.parse_time(body["end"], "end")
        if "attendees" in body:
            new["attendees"] = rules.parse_int_json(body["attendees"], "attendees", 1)
        with db.transaction() as conn:
            q = tx_query(conn)
            row = conn.execute(f"SELECT {RES_COLS} FROM reservations WHERE id = ?",
                               (reservation_id,)).fetchone()
            if row is None:
                raise reservation_not_found()
            res = {**dict(row), **new}
            rules.parse_interval(res["start"], res["end"])
            if row["status"] != "active":
                raise ApiError(409, "reservation_cancelled",
                               "A cancelled reservation cannot be rescheduled.", None)
            room = conn.execute("SELECT capacity FROM rooms WHERE id = ?",
                                (res["room_id"],)).fetchone()
            if room is None:
                raise room_not_found("room_id")
            rules.check_interval_rules(res["start"], res["end"],
                                       effective_opening(q, res["room_id"], res["date"]))
            if res["attendees"] > room["capacity"]:
                raise ApiError(422, "capacity_exceeded",
                               f"The room holds at most {room['capacity']} attendees.",
                               "attendees")
            clash = conn.execute(
                "SELECT 1 FROM reservations WHERE room_id = ? AND date = ? AND status = 'active'"
                " AND id != ? AND start < ? AND end > ?",
                (res["room_id"], res["date"], reservation_id, res["end"], res["start"])).fetchone()
            if clash:
                raise ApiError(409, "reservation_conflict",
                               "The room is already booked during part of that time.", None)
            conn.execute(
                "UPDATE reservations SET room_id = ?, date = ?, start = ?, end = ?, attendees = ?"
                " WHERE id = ?",
                (res["room_id"], res["date"], res["start"], res["end"], res["attendees"],
                 reservation_id))
        return res

    @app.post("/api/reservations/{reservation_id}/cancel")
    async def cancel_reservation(reservation_id: str, request: Request):
        raw = await request.body()
        if raw.strip():
            try:
                body = json.loads(raw.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                raise invalid("The request body must be valid JSON.", None) from None
            check_body(body, [], [])
        with db.transaction() as conn:
            row = conn.execute(f"SELECT {RES_COLS} FROM reservations WHERE id = ?",
                               (reservation_id,)).fetchone()
            if row is None:
                raise reservation_not_found()
            conn.execute("UPDATE reservations SET status = 'cancelled' WHERE id = ?",
                         (reservation_id,))
        result = dict(row)
        result["status"] = "cancelled"
        return result

    # ---- frontend ----------------------------------------------------
    if (DIST / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    def index():
        page = DIST / "index.html"
        if not page.is_file():
            return JSONResponse({"error": {"code": "frontend_not_built",
                                           "message": "The UI has not been built; run setup.sh.",
                                           "field": None}}, status_code=503)
        return FileResponse(page, headers={"Cache-Control": "no-cache"})

    return app


def app_factory() -> FastAPI:
    return create_app()
