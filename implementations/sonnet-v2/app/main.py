"""Application factory and ASGI entry point."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import db
from .api import router
from .errors import ApiError
from .service import Service

ROOT = Path(__file__).resolve().parent.parent
SEED_FILE = ROOT / "fixtures" / "seed.json"
STATIC_DIR = ROOT / "frontend" / "dist"


def create_app(
    data_dir: Path | None = None,
    seed_file: Path = SEED_FILE,
    static_dir: Path | None = STATIC_DIR,
) -> FastAPI:
    if data_dir is None:
        data_dir = Path(os.environ.get("DATA_DIR") or "data")
    path = db.ensure_database(data_dir, seed_file)
    app = FastAPI(title="Meeting rooms", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.service = Service(path)

    @app.exception_handler(ApiError)
    def handle_api_error(_: Request, exc: ApiError) -> JSONResponse:
        return exc.to_response()

    @app.exception_handler(StarletteHTTPException)
    def handle_http_error(_: Request, exc: StarletteHTTPException) -> Response:
        code = "not_found" if exc.status_code == 404 else "method_not_allowed"
        error = ApiError(exc.status_code, code, "The request cannot be served.")
        return error.to_response()

    app.include_router(router)
    if static_dir is not None and static_dir.is_dir():
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="ui")
    return app


def app_factory() -> FastAPI:
    return create_app()
