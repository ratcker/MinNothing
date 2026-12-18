import asyncio
import json
import logging
import os
import re
import sys
import time
import traceback
from contextvars import ContextVar
from datetime import UTC, datetime
from uuid import uuid4

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

log = logging.getLogger("minnothing")
REQUEST_ID = re.compile(r"[a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", re.IGNORECASE)
request_id = ContextVar("request_id", default=None)

# One registry per process. The container runs exactly one Uvicorn worker.
registry = CollectorRegistry()
requests = Counter(
    "http_requests_total", "Completed requests", ["method", "route", "status"], registry=registry
)
duration = Histogram(
    "http_request_duration_seconds",
    "Request latency including response send",
    ["method", "route"],
    registry=registry,
)
errors = Counter("http_errors_total", "Client and server errors", ["route", "class"], registry=registry)
active = Gauge("http_requests_in_progress", "Requests currently being served", registry=registry)
created = Counter(
    "minnothing_applications_created_total", "Applications committed by this process", registry=registry
)


class SafeFormatter(logging.Formatter):
    def __init__(self, style="json"):
        super().__init__()
        self.style = style

    def format(self, record):
        # Do not serialize raw paths, headers, SQL, driver messages or locals.
        data = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "event": record.msg if record.name == log.name else record.name,
        }
        if rid := request_id.get():
            data["request_id"] = rid
        for field in ("method", "route", "status", "duration_ms", "setting"):
            if hasattr(record, field):
                data[field] = getattr(record, field)
        if record.exc_info:
            exc_type, exc, tb = record.exc_info
            data["error"] = exc_type.__name__
            if getattr(exc, "sqlstate", None):
                data["sqlstate"] = exc.sqlstate
            data["frames"] = [
                f"{os.path.basename(frame.f_code.co_filename)}:{line}:{frame.f_code.co_name}"
                for frame, line in traceback.walk_tb(tb)
            ][-6:]
        if self.style == "text":
            return " ".join(f"{key}={value}" for key, value in data.items())
        return json.dumps(data, ensure_ascii=False)


def configure_logging(level=None, style=None):
    level = level or os.getenv("LOG_LEVEL", "INFO").upper()
    style = style or os.getenv("LOG_FORMAT", "json").lower()
    if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        raise ValueError("Invalid LOG_LEVEL")
    if style not in {"json", "text"}:
        raise ValueError("Invalid LOG_FORMAT")
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(SafeFormatter(style))
    library_level = max(logging.WARNING, logging.getLevelName(level))
    for logger in (log, logging.getLogger("uvicorn"), logging.getLogger("psycopg")):
        logger.handlers = [handler]
        logger.propagate = False
        logger.setLevel(level if logger is log else library_level)
    logging.getLogger("uvicorn.access").disabled = True


class ObserveHTTP:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        incoming = Headers(scope=scope).get("x-request-id", "")
        rid = incoming if REQUEST_ID.fullmatch(incoming) else uuid4().hex
        token = request_id.set(rid)
        started = time.monotonic()
        status = None
        method = scope["method"]
        if method not in {"GET", "HEAD", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"}:
            method = "OTHER"

        async def send_response(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = rid
                headers["Cache-Control"] = "no-store"
            await send(message)

        active.inc()
        try:
            await self.app(scope, receive, send_response)
        except asyncio.CancelledError:
            status = 499
            raise
        except Exception:
            log.exception("request.failed")
            if status is not None:
                raise
            response = JSONResponse({"detail": "Внутренняя ошибка сервиса"}, status_code=500)
            await response(scope, receive, send_response)
        finally:
            elapsed = time.monotonic() - started
            active.dec()
            route = getattr(scope.get("route"), "path", "unmatched")
            status = status or 500
            requests.labels(method, route, str(status)).inc()
            duration.labels(method, route).observe(elapsed)
            if status >= 400:
                errors.labels(route, f"{status // 100}xx").inc()
            log.log(
                logging.ERROR if status >= 500 else logging.INFO,
                "http.request",
                extra={
                    "method": method,
                    "route": route,
                    "status": status,
                    "duration_ms": round(elapsed * 1000, 2),
                },
            )
            request_id.reset(token)
