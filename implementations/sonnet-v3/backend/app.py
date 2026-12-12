"""Application assembly: configuration, cross-origin protection, error shape and static UI."""

import logging
import os
from collections.abc import Awaitable, Callable
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.staticfiles import StaticFiles

from backend.api import STATUS_BY_CODE, build_router
from backend.errors import AppError, ErrorCode
from backend.schedule_api import build_schedule_router
from backend.schedule_service import ScheduleService
from backend.service import ReservationService
from backend.store import Store

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SEED_FILE = PROJECT_ROOT / "fixtures" / "seed.json"
DEFAULT_STATIC_DIR = PROJECT_ROOT / "frontend" / "dist"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

logger = logging.getLogger("meeting_rooms")


def error_response(code: ErrorCode, message: str, field: str | None = None) -> JSONResponse:
    """Build the single error body shape: `{"error": {"code", "message", "field"}}`."""
    return JSONResponse(
        status_code=STATUS_BY_CODE[code],
        content={"error": {"code": code.value, "message": message, "field": field}},
    )


def _is_foreign_origin(request: Request) -> bool:
    """Return True when a browser says the request comes from another origin than the served one."""
    if request.headers.get("sec-fetch-site") == "cross-site":
        return True
    origin = request.headers.get("origin")
    if origin is None:
        return False
    return urlsplit(origin).netloc.lower() != request.headers.get("host", "").lower()


def create_app(data_dir: Path | None = None, static_dir: Path | None = None) -> FastAPI:
    """Build the application. `data_dir` defaults to `$DATA_DIR` or `./data`."""
    if data_dir is None:
        data_dir = Path(os.environ.get("DATA_DIR") or "data")
    store = Store(data_dir, SEED_FILE)
    app = FastAPI(title="Meeting rooms", docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def reject_foreign_origin(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.method not in SAFE_METHODS and _is_foreign_origin(request):
            return error_response(
                ErrorCode.FORBIDDEN_ORIGIN, "Requests from another origin are not allowed."
            )
        return await call_next(request)

    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, error: AppError) -> JSONResponse:
        return error_response(error.code, error.message, error.field)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(_: Request, error: StarletteHTTPException) -> JSONResponse:
        if error.status_code == 405:
            return error_response(ErrorCode.METHOD_NOT_ALLOWED, "The method is not allowed here.")
        return error_response(ErrorCode.NOT_FOUND, "The resource does not exist.")

    @app.exception_handler(Exception)
    async def handle_unexpected(_: Request, error: Exception) -> JSONResponse:
        logger.error("Unhandled error", exc_info=error)
        return error_response(ErrorCode.INTERNAL_ERROR, "An unexpected error occurred.")

    app.include_router(build_router(ReservationService(store)))
    app.include_router(build_schedule_router(ScheduleService(store)))
    ui = static_dir or DEFAULT_STATIC_DIR
    if ui.is_dir():
        app.mount("/", StaticFiles(directory=ui, html=True), name="ui")
    return app
