import asyncio
import json
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from minnothing import database
from minnothing.app import app
from minnothing.database import Database
from minnothing.observability import SafeFormatter, registry

DB_FIELDS = {
    "DB_HOST": "db.example",
    "DB_PORT": "5432",
    "DB_NAME": "minnothing",
    "DB_USER": "test user",
    "DB_PASSWORD": "fake-secret@:/ ' \\",
}


@pytest.fixture(autouse=True)
def config(monkeypatch):
    # No test ever falls back to the application's database.
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost:1/unreachable")
    for name in DB_FIELDS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DB_POOL_SIZE", "4")
    monkeypatch.setenv("LOG_LEVEL", "INFO")
    monkeypatch.setenv("LOG_FORMAT", "json")


@pytest.fixture
def logs():
    return StringIO()


@pytest.fixture
def client(monkeypatch, logs):
    async def down(self):
        raise psycopg.OperationalError("sensitive-password")

    monkeypatch.setattr(Database, "check", down)
    with redirect_stdout(logs), TestClient(app) as client:
        yield client
    assert app.state.db.pool.closed


@pytest.fixture
def postgres(monkeypatch):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to use an isolated PostgreSQL schema")
    schema = "test_" + uuid4().hex
    name = sql.Identifier(schema)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(name))
        try:
            dsn = make_conninfo(url, options=f"-csearch_path={schema}")
            monkeypatch.setenv("DATABASE_URL", dsn)
            yield dsn
        finally:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(name))


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("DATABASE_URL", ""),
        ("DATABASE_URL", "postgresql://bad:secret@host:invalid/db"),
        ("DATABASE_URL", "postgresql://host"),
        ("DB_POOL_SIZE", "0"),
        ("DB_POOL_SIZE", "65"),
        ("DB_POOL_SIZE", "x"),
        ("LOG_LEVEL", "verbose"),
        ("LOG_FORMAT", "invalid"),
    ],
)
def test_bad_configuration(key, value, monkeypatch, capsys):
    monkeypatch.setenv(key, value)
    with pytest.raises(ValueError, match=key), TestClient(app):
        pytest.fail("invalid settings accepted")
    raw = capsys.readouterr()
    assert "secret" not in raw.out + raw.err
    assert json.loads(raw.out)["event"] == "configuration.invalid"


@pytest.fixture
def db_fields(monkeypatch):
    for name, value in DB_FIELDS.items():
        monkeypatch.setenv(name, value)


def test_db_fields_fallback(db_fields, monkeypatch):
    monkeypatch.delenv("DATABASE_URL")
    params = conninfo_to_dict(Database().pool.conninfo)
    assert params == {
        "host": DB_FIELDS["DB_HOST"],
        "port": DB_FIELDS["DB_PORT"],
        "dbname": DB_FIELDS["DB_NAME"],
        "user": DB_FIELDS["DB_USER"],
        "password": DB_FIELDS["DB_PASSWORD"],
    }


def test_database_url_takes_precedence(db_fields):
    assert conninfo_to_dict(Database().pool.conninfo)["host"] == "localhost"


@pytest.mark.parametrize(("key", "value"), [("DB_USER", ""), ("DB_PORT", "65536"), ("DB_PORT", "secret")])
def test_invalid_db_fields(db_fields, monkeypatch, capsys, key, value):
    monkeypatch.delenv("DATABASE_URL")
    monkeypatch.setenv(key, value)
    with pytest.raises(ValueError, match=key), TestClient(app):
        pytest.fail("invalid settings accepted")
    raw = capsys.readouterr()
    assert "secret" not in raw.out + raw.err
    assert json.loads(raw.out)["event"] == "configuration.invalid"


def test_probe_failure_and_private_logs(client, logs):
    rid = uuid4().hex
    headers = {"X-Request-ID": rid, "Authorization": "Bearer secret-token"}
    assert client.get("/live").json() == {"status": "ok"}
    response = client.get("/ready?key=secret-query", headers=headers)
    assert response.status_code == 503
    assert response.json() == {"detail": "База данных недоступна"}
    assert response.headers["X-Request-ID"] == rid
    assert client.get("/api/health").status_code == 503
    raw = logs.getvalue()
    assert all(value not in raw for value in ("sensitive-password", "secret-token", "secret-query"))
    events = [json.loads(line) for line in raw.splitlines()]
    related = [e for e in events if e.get("request_id") == rid]
    assert [e["event"] for e in related] == ["database.unavailable", "http.request"]
    assert related[0]["error"] == "OperationalError"
    assert related[1]["duration_ms"] >= 0
    assert related[1]["status"] == 503


def test_safe_unexpected_error(client, monkeypatch, logs):
    # A programming error must not be reported as a transient outage.
    async def failure():
        raise RuntimeError("sensitive-exception")

    monkeypatch.setattr(app.state.db, "check", failure)
    response = client.get("/ready")
    assert response.status_code == 500
    assert set(response.json()) == {"detail"}
    raw = logs.getvalue()
    assert "sensitive-exception" not in raw + response.text
    assert "RuntimeError" in raw and "frames" in raw


def test_text_format():
    record = logging.LogRecord("psycopg.pool", logging.WARNING, "", 0, "secret", (), None)
    line = SafeFormatter("text").format(record)
    assert "level=WARNING" in line and "secret" not in line


@pytest.mark.parametrize(
    ("options", "status"),
    [
        ({"content": "not empty"}, 400),
        ({"json": {"status": "approved"}}, 400),
        ({"params": {"id": 12}}, 400),
        ({"headers": {"Origin": "https://other.invalid"}}, 403),
        ({"headers": {"Sec-Fetch-Site": "cross-site"}}, 403),
    ],
)
def test_rejected_post(client, options, status):
    response = client.post("/api/applications", **options)
    assert response.status_code == status
    assert set(response.json()) == {"detail"}
    assert "access-control-allow-origin" not in response.headers


def test_openapi_and_methods(client):
    paths = client.get("/openapi.json").json()["paths"]
    post = paths["/api/applications"]["post"]
    assert "requestBody" not in post
    assert {"201", "400", "403", "408", "503", "500"} <= post["responses"].keys()
    assert "/metrics" not in paths
    assert client.get("/docs").status_code == 404
    assert client.post("/api/stats").status_code == 405


def test_metrics_and_bounded_labels(client, logs):
    for i in range(12):
        response = client.request(
            f"WEIRD{i}", f"/raw-secret-{i}", headers={"X-Request-ID": "ignored-secret"}
        )
        assert response.status_code == 404
        assert len(response.headers["X-Request-ID"]) == 32
    client.get("/ready")
    response = client.get("/metrics")
    assert "text/plain" in response.headers["content-type"]
    assert "secret" not in response.text + logs.getvalue()
    samples = [s for f in text_string_to_metric_families(response.text) for s in f.samples]
    assert any(
        s.name == "http_requests_total"
        and s.labels == {"route": "unmatched", "method": "OTHER", "status": "404"}
        and s.value >= 12
        for s in samples
    )
    assert any(s.name == "http_request_duration_seconds_bucket" for s in samples)
    assert any(s.name == "http_errors_total" and s.labels["class"] == "5xx" for s in samples)
    assert any(s.name == "http_requests_in_progress" and s.value >= 1 for s in samples)
    assert registry.get_sample_value("http_requests_in_progress") == 0


@pytest.mark.integration
def test_concurrent_submissions(postgres, capsys):
    metric = "minnothing_applications_created_total"
    before = registry.get_sample_value(metric)
    with TestClient(app) as client:
        assert client.get("/ready").status_code == 200
        assert client.get("/api/health").json() == {
            "status": "ok",
            "database": "available",
        }
        assert client.get("/api/applications").json() == []
        assert client.get("/api/stats").json() == {"total": 0}
        with ThreadPoolExecutor(max_workers=6) as executor:
            responses = list(executor.map(lambda _: client.post("/api/applications"), range(16)))
        assert all(r.status_code == 201 and r.json()["status"] == "approved" for r in responses)
        assert len({r.json()["id"] for r in responses}) == 16
        assert len({r.headers["x-request-id"] for r in responses}) == 16
        rows = client.get("/api/applications").json()
        assert len(rows) == 10
        with psycopg.connect(postgres) as conn:
            expected = conn.execute(
                "SELECT id FROM applications ORDER BY created_at DESC,id DESC LIMIT 10"
            ).fetchall()
        assert [row["id"] for row in rows] == [row[0] for row in expected]
        assert client.get("/api/stats").json() == {"total": 16}
        assert registry.get_sample_value(metric) == before + 16
        assert app.state.db.pool.get_stats()["pool_size"] <= 4
        events = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
        assert {e["request_id"] for e in events if e["event"] == "application.created"} == {
            r.headers["x-request-id"] for r in responses
        }
    assert app.state.db.pool.closed
    with TestClient(app) as client:
        assert client.get("/api/stats").json() == {"total": 16}


@pytest.mark.integration
def test_lock_timeout_and_recovery(postgres):
    with TestClient(app) as client:
        with psycopg.connect(postgres) as conn:
            conn.execute("LOCK TABLE applications IN ACCESS EXCLUSIVE MODE")
            start = time.monotonic()
            assert client.post("/api/applications").status_code == 503
            assert time.monotonic() - start < 3
            assert client.get("/live").status_code == 200
        assert client.get("/api/stats").json() == {"total": 0}
        assert client.post("/api/applications").status_code == 201


@pytest.mark.integration
def test_unavailable_at_start_recovers(postgres, monkeypatch):
    original = Database.check

    async def down(self):
        raise TimeoutError()

    monkeypatch.setattr(Database, "check", down)
    with TestClient(app) as client:
        assert not app.state.db.initialized
        assert client.get("/live").status_code == 200
        assert client.get("/ready").status_code == 503
        monkeypatch.setattr(Database, "check", original)
        assert client.get("/ready").status_code == 200
        assert app.state.db.initialized


def test_slow_driver_cleanup_does_not_block_probe(monkeypatch):
    calls = 0

    async def stalled():
        nonlocal calls
        calls += 1
        try:
            await asyncio.sleep(10)
        finally:
            await asyncio.sleep(1)

    async def run():
        db = Database()
        monkeypatch.setattr(db, "_probe", stalled)
        monkeypatch.setattr(database, "PROBE_TIMEOUT", 0.05)
        try:
            async with asyncio.timeout(0.5):
                results = await asyncio.gather(db.check(), db.check(), return_exceptions=True)
                assert all(isinstance(result, TimeoutError) for result in results)
                with pytest.raises(TimeoutError):
                    await db.check()
                assert calls == 1
        finally:
            await db.close()

    asyncio.run(run())
