import asyncio
import os
from contextlib import asynccontextmanager
from datetime import datetime

import psycopg
from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel
from psycopg.rows import dict_row


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS applications (
    id BIGSERIAL PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    status TEXT NOT NULL DEFAULT 'approved'
)
"""


class Application(BaseModel):
    id: int
    created_at: datetime
    status: str


class Stats(BaseModel):
    total: int


def connect():
    database_url = os.environ.get("DATABASE_URL")
    if database_url:
        return psycopg.connect(conninfo=database_url, row_factory=dict_row)

    environment_parameters = {
        "host": "DB_HOST",
        "port": "DB_PORT",
        "dbname": "DB_NAME",
        "user": "DB_USER",
        "password": "DB_PASSWORD",
    }
    missing_variables = [
        variable
        for variable in environment_parameters.values()
        if not os.environ.get(variable)
    ]
    if missing_variables:
        missing = ", ".join(missing_variables)
        raise RuntimeError(f"Database connection is not configured: missing {missing}")

    connection_parameters = {
        parameter: os.environ[variable]
        for parameter, variable in environment_parameters.items()
    }
    return psycopg.connect(**connection_parameters, row_factory=dict_row)


async def initialize_database() -> None:
    last_error: Exception | None = None
    for attempt in range(30):
        try:
            with connect() as connection:
                connection.execute(CREATE_TABLE_SQL)
            return
        except (psycopg.Error, RuntimeError) as error:
            last_error = error
            if attempt < 29:
                await asyncio.sleep(2)
    raise RuntimeError("PostgreSQL did not become available") from last_error


@asynccontextmanager
async def lifespan(_: FastAPI):
    await initialize_database()
    yield


app = FastAPI(title="Министерство ничего", lifespan=lifespan)


@app.post(
    "/api/applications",
    response_model=Application,
    status_code=status.HTTP_201_CREATED,
)
def create_application():
    try:
        with connect() as connection:
            return connection.execute(
                """
                INSERT INTO applications (status)
                VALUES (%s)
                RETURNING id, created_at, status
                """,
                ("approved",),
            ).fetchone()
    except (psycopg.Error, RuntimeError) as error:
        raise HTTPException(status_code=503, detail="База данных недоступна") from error


@app.get("/api/applications", response_model=list[Application])
def list_applications():
    try:
        with connect() as connection:
            return connection.execute(
                """
                SELECT id, created_at, status
                FROM applications
                ORDER BY created_at DESC, id DESC
                LIMIT %s
                """,
                (10,),
            ).fetchall()
    except (psycopg.Error, RuntimeError) as error:
        raise HTTPException(status_code=503, detail="База данных недоступна") from error


@app.get("/api/stats", response_model=Stats)
def get_stats():
    try:
        with connect() as connection:
            return connection.execute(
                "SELECT COUNT(*) AS total FROM applications"
            ).fetchone()
    except (psycopg.Error, RuntimeError) as error:
        raise HTTPException(status_code=503, detail="База данных недоступна") from error


@app.get("/api/health")
def health():
    try:
        with connect() as connection:
            connection.execute("SELECT %s", (1,)).fetchone()
        return {"status": "ok", "database": "available"}
    except (psycopg.Error, RuntimeError) as error:
        raise HTTPException(status_code=503, detail="База данных недоступна") from error
