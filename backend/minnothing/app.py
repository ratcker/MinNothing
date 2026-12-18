import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Literal

import uvicorn
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field
from starlette.requests import ClientDisconnect

from .database import UNAVAILABLE, Database
from .observability import ObserveHTTP, configure_logging, created, log, registry


class Application(BaseModel):
    id: int = Field(gt=0)
    created_at: datetime
    status: str


class Stats(BaseModel):
    total: int = Field(ge=0)


class Live(BaseModel):
    status: Literal["ok"] = "ok"


class Healthy(Live):
    database: Literal["available"] = "available"


class Error(BaseModel):
    detail: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        configure_logging()
        database = Database()
    except ValueError as exc:
        # Configuration errors contain a setting name only, never its value.
        configure_logging("INFO", "json")
        log.critical("configuration.invalid", extra={"setting": str(exc)})
        raise
    app.state.db = database
    try:
        await database.open()
        log.info("application.started")
        yield
    finally:
        await database.close()
        log.info("application.stopped")


failures = {
    500: {"model": Error, "description": "Внутренняя ошибка сервиса"},
    503: {"model": Error, "description": "Сервис временно недоступен"},
}
app = FastAPI(
    title="Министерство ничего",
    version="1.0.0",
    docs_url=None,
    redoc_url=None,
    lifespan=lifespan,
    redirect_slashes=False,
)
app.add_middleware(ObserveHTTP)


async def unavailable(request: Request, exc: Exception):
    log.warning("database.unavailable", exc_info=exc)
    return JSONResponse({"detail": "База данных недоступна"}, status_code=503)


for exception in UNAVAILABLE:
    app.add_exception_handler(exception, unavailable)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    return JSONResponse({"detail": "Некорректный запрос"}, status_code=422)


async def validate_submission(request: Request):
    # This operation takes no input and can be invoked by a plain HTML form.
    site = request.headers.get("sec-fetch-site")
    origin = request.headers.get("origin")
    host = request.headers.get("host")
    if site not in {None, "same-origin", "none"} or origin not in {
        None,
        f"http://{host}",
        f"https://{host}",
    }:
        raise HTTPException(403, "Недопустимый источник запроса")
    if request.scope["query_string"]:
        raise HTTPException(400, "Параметры запроса не требуются")
    try:
        async with asyncio.timeout(2):
            async for chunk in request.stream():
                if chunk:
                    raise HTTPException(400, "Тело заявления должно быть пустым")
    except TimeoutError:
        raise HTTPException(408, "Истекло время ожидания запроса") from None
    except ClientDisconnect:
        raise HTTPException(400, "Запрос прерван") from None


@app.post(
    "/api/applications",
    status_code=201,
    summary="Подать заявление без параметров",
    responses={
        **failures,
        400: {"model": Error, "description": "Лишние данные в запросе"},
        403: {"model": Error, "description": "Недопустимый источник"},
        408: {"model": Error, "description": "Истекло время ожидания запроса"},
    },
)
async def create_application(request: Request) -> Application:
    await validate_submission(request)
    row = await request.app.state.db.create_application()
    created.inc()
    log.info("application.created")
    return Application(**row)


@app.get(
    "/api/applications",
    summary="Десять последних заявлений",
    responses=failures,
    response_model=list[Application],
)
async def list_applications(request: Request):
    return await request.app.state.db.recent_applications()


@app.get("/api/stats", summary="Общее число заявлений", responses=failures)
async def get_stats(request: Request) -> Stats:
    return Stats(total=await request.app.state.db.count_applications())


@app.get("/live", summary="Проверка процесса")
async def live() -> Live:
    return Live()


@app.get("/ready", summary="Готовность к работе", responses=failures)
@app.get("/api/health", summary="Состояние сервиса и базы данных", responses=failures)
async def ready(request: Request) -> Healthy:
    await request.app.state.db.check()
    return Healthy()


@app.get("/metrics", include_in_schema=False)
async def metrics():
    return Response(generate_latest(registry), headers={"Content-Type": CONTENT_TYPE_LATEST})


if __name__ == "__main__":
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        workers=1,
        log_config=None,
        access_log=False,
        server_header=False,
        ws="none",
        proxy_headers=False,
        timeout_graceful_shutdown=12,
    )
