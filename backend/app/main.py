from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import config
from .db import init_engine
from .errors import AppError
from .routers import app_routes, application_routes, auth_routes, coach_routes, job_routes

log = logging.getLogger("career_assistant")


def create_app(db_url: str | None = None) -> FastAPI:
    init_engine(db_url)
    app = FastAPI(title="AI Career Assistant", docs_url=None, redoc_url=None)

    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError):
        return JSONResponse(status_code=exc.status_code, content={"code": exc.code, "detail": exc.detail})

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        return JSONResponse(status_code=422, content={"code": "invalid_input", "detail": str(exc.errors()[:3])})

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        code = exc.detail.get("code") if isinstance(exc.detail, dict) else "http_error"
        return JSONResponse(status_code=exc.status_code, content={"code": code, "detail": None})

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception):
        log.exception("Unexpected error", exc_info=exc)
        return JSONResponse(status_code=500, content={"code": "unexpected", "detail": f"{type(exc).__name__}: {exc}"[:300]})

    app.include_router(auth_routes.router)
    app.include_router(app_routes.router)
    app.include_router(application_routes.router)
    app.include_router(coach_routes.router)
    app.include_router(job_routes.router)

    # The built screens (frontend) are served from app/static.
    assets = config.STATIC_DIR / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse(status_code=404, content={"code": "not_found", "detail": None})
        candidate = (config.STATIC_DIR / path).resolve()
        if path and candidate.is_file() and config.STATIC_DIR.resolve() in candidate.parents:
            return FileResponse(candidate)
        index = config.STATIC_DIR / "index.html"
        if index.exists():
            return FileResponse(index)
        return JSONResponse({"message": "Screens not built yet. Run: cd frontend && npm install && npm run build"})

    return app
