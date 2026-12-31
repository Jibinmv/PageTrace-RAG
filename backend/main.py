import logging
import sqlite3
import tempfile
import traceback
from contextlib import asynccontextmanager
from logging.handlers import RotatingFileHandler

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Receive, Scope, Send

from backend.api import router
from backend.config import ROOT, Settings, settings
from backend.errors import Problem, too_large
from backend.intelligence.api import router as intelligence_router
from backend.library import Library
from backend.rag.api import router as chat_router
from backend.rag.history import initialize
from backend.workspace import router as workspace_router

log = logging.getLogger("backend")


def report_fault(exc: Exception):
    """Keep a useful failure location without exception messages or request data."""
    frames = traceback.extract_tb(exc.__traceback__)
    location = frames[-1] if frames else None
    log.error(
        "Backend failure type=%s function=%s line=%s",
        type(exc).__name__,
        location.name if location else "unknown",
        location.lineno if location else 0,
    )


class PrivateErrors:
    """Handle unexpected faults before the server logs a raw request traceback."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        started = False

        async def track(event):
            nonlocal started
            if event["type"] == "http.response.start":
                started = True
            await send(event)

        try:
            await self.app(scope, receive, track)
        except Exception as exc:
            report_fault(exc)
            if started:
                raise RuntimeError("Response interrupted") from None
            await error(500, "internal", "Unable to complete the operation.")(scope, receive, send)


def error(status: int, code: str, message: str):
    log.warning("Request failed status=%d code=%s", status, code)
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


class RequestLimit:
    """Enforce a wire limit even when the client omits Content-Length."""

    def __init__(self, app: ASGIApp, max_bytes: int):
        self.app = app
        self.maximum = max_bytes + 64 * 1024  # multipart envelope

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http" or scope["method"] not in {"POST", "PATCH"}:
            return await self.app(scope, receive, send)
        limit = self.maximum if scope["path"].rstrip("/").endswith("/documents") else 65536
        length = dict(scope["headers"]).get(b"content-length", b"0")
        if not length.isdigit() or len(length) > 20:
            return await error(400, "length", "Invalid Content-Length.")(scope, receive, send)
        if int(length) > limit:
            return await error(413, too_large().code, str(too_large()))(scope, receive, send)
        total = 0

        async def bounded():
            nonlocal total
            event = await receive()
            total += len(event.get("body", b""))
            if total > limit:
                raise HTTPException(413)
            return event

        await self.app(scope, bounded, send)


@asynccontextmanager
async def lifespan(app: FastAPI):
    tmp = ROOT / ".cache/tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    logs = app.state.cfg.log_dir
    logs.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        logs / "backend.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    old_tmp = tempfile.tempdir
    tempfile.tempdir = str(tmp)
    try:
        store = Library(app.state.cfg)
        app.state.library = store
        try:
            initialize(store.db)
            log.info("Document backend ready")
            yield
        finally:
            store.close()
            log.info("Document backend stopped")
    finally:
        tempfile.tempdir = old_tmp
        log.removeHandler(handler)
        handler.close()


def create_app(cfg: Settings | None = None) -> FastAPI:
    app = FastAPI(title="Document Intelligence API", version="0.4.0", lifespan=lifespan)
    app.state.cfg = cfg or settings()
    app.add_middleware(RequestLimit, max_bytes=app.state.cfg.max_upload_bytes)
    app.add_middleware(PrivateErrors)
    app.include_router(router)
    app.include_router(chat_router)
    app.include_router(intelligence_router)
    app.include_router(workspace_router)

    @app.get("/health", tags=["system"])
    def health(request: Request):
        store = request.app.state.library
        with store.db.connect() as db:
            db.execute("SELECT 1 FROM documents LIMIT 1")
        store.index.client.heartbeat()
        return {"status": "ok", "sqlite": "ok", "chroma": "ok"}

    @app.exception_handler(Problem)
    async def expected(request: Request, exc: Problem):
        return error(exc.status, exc.code, str(exc))

    @app.exception_handler(RequestValidationError)
    async def validation(request: Request, exc: RequestValidationError):
        fields = ", ".join(".".join(map(str, e["loc"])) for e in exc.errors()[:5])
        return error(422, "validation", f"Check request fields: {fields}.")

    @app.exception_handler(HTTPException)
    async def http_failure(request: Request, exc: HTTPException):
        if exc.status_code == 413:
            return error(413, too_large().code, str(too_large()))
        response = error(exc.status_code, "http_error", str(exc.detail))
        response.headers.update(exc.headers or {})
        return response

    @app.exception_handler(sqlite3.OperationalError)
    async def database_failure(request: Request, exc: sqlite3.OperationalError):
        report_fault(exc)
        return error(503, "storage", "Local storage is unavailable.")

    return app


app = create_app()
