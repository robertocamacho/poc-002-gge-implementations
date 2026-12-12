"""Same-origin local application and its exact JSON API."""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from backend import validation as v
from backend.store import ROOT, Store


def create_app(data_dir: Path | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.store = Store(data_dir or Path(os.environ.get("DATA_DIR", "./data")))
        yield

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.exception_handler(v.Problem)
    async def problem_handler(request: Request, exc: v.Problem) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status,
            content={"error": {"code": exc.code, "message": exc.message, "field": exc.field}},
        )

    @app.exception_handler(HTTPException)
    async def http_handler(request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": "not_found" if exc.status_code == 404 else "method_not_allowed",
                    "message": "The requested endpoint is unavailable.",
                    "field": None,
                }
            },
        )

    @app.get("/api/rooms")
    def rooms(request: Request) -> dict[str, Any]:
        v.query(request, set())
        return {"rooms": request.app.state.store.rooms()}

    @app.post("/api/rooms", status_code=201)
    async def register(request: Request) -> dict[str, Any]:
        v.query(request, set())
        data = await v.body(request, {"id", "name", "capacity"})
        result = {
            "id": v.room_id(data["id"], "id"),
            "name": v.text_value(data["name"], "name", 80),
            "capacity": v.integer(data["capacity"], "capacity", 200),
        }
        return request.app.state.store.register(result)

    @app.get("/api/rooms/{room_id}")
    def get_room(room_id: str, request: Request) -> dict[str, Any]:
        v.query(request, set())
        with request.app.state.store.connect() as db:
            return Store.room(db, room_id)

    @app.get("/api/availability")
    def availability(request: Request) -> dict[str, Any]:
        data = v.interval(v.query(request, {"date", "start", "end", "attendees"}), from_query=True)
        v.validate_interval(data)
        v.opening_hours(data)
        return {**data, "rooms": request.app.state.store.available(data)}

    @app.get("/api/rooms/{room_id}/schedule")
    def schedule(room_id: str, request: Request) -> dict[str, Any]:
        v.query(request, set())
        return request.app.state.store.schedule(room_id)

    @app.put("/api/rooms/{room_id}/schedule")
    async def save_schedule(room_id: str, request: Request) -> dict[str, Any]:
        v.query(request, set())
        raw = await v.body(request, {"weekly"})
        weekly = v.weekly(raw["weekly"])
        return request.app.state.store.save_schedule(room_id, weekly)

    @app.get("/api/rooms/{room_id}/exceptions")
    def exceptions(room_id: str, request: Request) -> dict[str, Any]:
        v.query(request, set())
        return request.app.state.store.exceptions(room_id)

    @app.put("/api/rooms/{room_id}/exceptions/{date}")
    async def save_exception(room_id: str, date: str, request: Request) -> dict[str, Any]:
        v.query(request, set())
        date = v.office_date(date)
        raw = await v.body(request, {"intervals"})
        intervals = v.opening_intervals(raw["intervals"])
        return request.app.state.store.save_exception(room_id, date, intervals)

    @app.delete("/api/rooms/{room_id}/exceptions/{date}", status_code=204)
    async def delete_exception(room_id: str, date: str, request: Request) -> Response:
        v.query(request, set())
        date = v.office_date(date)
        await v.body(request, set(), allow_empty=True)
        request.app.state.store.delete_exception(room_id, date)
        return Response(status_code=204)

    @app.get("/api/rooms/{room_id}/free-intervals")
    def free(room_id: str, request: Request) -> dict[str, Any]:
        date = v.office_date(v.query(request, {"date"})["date"])
        return {
            "room_id": room_id,
            "date": date,
            "intervals": request.app.state.store.free(room_id, date),
        }

    @app.get("/api/reservations")
    def reservations(request: Request) -> dict[str, Any]:
        data = v.query(request, {"date"}, {"room_id"})
        date = v.office_date(data["date"])
        room_id = v.room_id(data["room_id"]) if "room_id" in data else None
        return {"reservations": request.app.state.store.reservations(date, room_id)}

    @app.get("/api/reservations/{reservation_id}")
    def get_reservation(reservation_id: str, request: Request) -> dict[str, Any]:
        v.query(request, set())
        with request.app.state.store.connect() as db:
            return Store.reservation(db, reservation_id)

    @app.post("/api/reservations", status_code=201)
    async def book(request: Request) -> dict[str, Any]:
        v.query(request, set())
        raw = await v.body(request, {"room_id", "date", "start", "end", "title", "attendees"})
        data = {
            **v.interval(raw),
            "room_id": v.room_id(raw["room_id"]),
            "title": v.text_value(raw["title"], "title", 120),
        }
        v.validate_interval(data)
        v.opening_hours(data)
        return request.app.state.store.book(data)

    @app.patch("/api/reservations/{reservation_id}")
    async def reschedule(reservation_id: str, request: Request) -> dict[str, Any]:
        v.query(request, set())
        raw = await v.body(request, {"room_id", "date", "start", "end", "attendees"}, partial=True)
        changes = v.reservation_changes(raw)
        return request.app.state.store.reschedule(reservation_id, changes)

    @app.post("/api/reservations/{reservation_id}/cancel")
    async def cancel(reservation_id: str, request: Request) -> dict[str, Any]:
        v.query(request, set())
        await v.body(request, set(), allow_empty=True)
        return request.app.state.store.cancel(reservation_id)

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(ROOT / "frontend/dist/index.html")

    dist = ROOT / "frontend/dist/assets"
    if dist.is_dir():
        app.mount("/assets", StaticFiles(directory=dist), name="assets")
    return app


app = create_app()
