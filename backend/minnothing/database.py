import asyncio
import logging
import os
from contextlib import asynccontextmanager

import psycopg
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

log = logging.getLogger("minnothing")

UNAVAILABLE = (
    psycopg.OperationalError,
    psycopg.errors.ReadOnlySqlTransaction,
    TimeoutError,
)
PROBE_TIMEOUT = 1.5


def connection_config():
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        variables = {
            "host": "DB_HOST",
            "port": "DB_PORT",
            "dbname": "DB_NAME",
            "user": "DB_USER",
            "password": "DB_PASSWORD",
        }
        params = {key: os.getenv(name, "") for key, name in variables.items()}
        missing = [name for key, name in variables.items() if not params[key]]
        if missing:
            raise ValueError(f"Set DATABASE_URL or the missing fields: {', '.join(missing)}")
        try:
            if not 1 <= int(params["port"]) <= 65535:
                raise ValueError
        except ValueError:
            raise ValueError("Invalid DB_PORT") from None
        try:
            return make_conninfo(**params), ""
        except psycopg.Error:
            raise ValueError("Invalid DB_* connection settings") from None

    try:
        params = conninfo_to_dict(url)
        port = int(params.get("port", "5432"))
        if not params.get("host") or not params.get("dbname") or not 1 <= port <= 65535:
            raise ValueError
    except (ValueError, psycopg.Error):
        raise ValueError("Invalid DATABASE_URL") from None
    return url, params.get("options", "")


def pool_from_env():
    conninfo, options = connection_config()
    try:
        size = int(os.getenv("DB_POOL_SIZE", "8"))
        if not 1 <= size <= 64:
            raise ValueError
    except ValueError:
        raise ValueError("DB_POOL_SIZE must be between 1 and 64") from None

    return AsyncConnectionPool(
        conninfo,
        open=False,
        min_size=0,
        max_size=size,
        timeout=2,
        max_waiting=2 * size,
        reconnect_timeout=5,
        check=AsyncConnectionPool.check_connection,
        kwargs={
            "row_factory": dict_row,
            "autocommit": True,
            "connect_timeout": 2,
            "options": f"{options} -c statement_timeout=4000 -c lock_timeout=1000",
        },
    )


class Database:
    def __init__(self):
        self.pool = pool_from_env()
        self.initialized = False
        self.init_lock = asyncio.Lock()
        self.probe: asyncio.Task | None = None

    async def open(self):
        await self.pool.open()
        try:
            await self.check()
        except UNAVAILABLE:
            # Stay live. The next probe or business call can initialize the schema.
            log.warning("database.unavailable", exc_info=True)
        except Exception:
            log.exception("database.initialization_failed")
            raise

    async def close(self):
        if self.probe and not self.probe.done():
            self.probe.cancel()
            await asyncio.wait({self.probe}, timeout=1)
        await self.pool.close(timeout=3)

    async def initialize(self, conn):
        async with self.init_lock:
            if self.initialized:
                return
            async with conn.transaction():
                # Serialize first boot across containers sharing this database.
                await conn.execute("SELECT pg_advisory_xact_lock(1798273062)")
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS applications (
                        id BIGSERIAL PRIMARY KEY,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        status TEXT NOT NULL DEFAULT 'approved'
                    )
                """)
                await conn.execute("""
                    CREATE INDEX IF NOT EXISTS applications_recent_idx
                    ON applications (created_at DESC, id DESC)
                """)
            self.initialized = True
            log.info("database.initialized")

    @asynccontextmanager
    async def connection(self):
        # Each endpoint issues one atomic statement. Only schema setup needs BEGIN.
        async with asyncio.timeout(7):
            async with self.pool.connection() as conn:
                if not self.initialized:
                    await self.initialize(conn)
                yield conn

    async def check(self):
        # A driver can spend several seconds cancelling a query on a stalled
        # socket. Share one probe and bound HTTP latency separately from cleanup.
        if self.probe is None or self.probe.done():
            self.probe = asyncio.create_task(self._probe())
        probe = self.probe
        if probe.cancelling():
            raise TimeoutError
        done, _ = await asyncio.wait({probe}, timeout=PROBE_TIMEOUT)
        if not done and not probe.cancelling():
            probe.cancel()
        if not done or probe.cancelled():
            raise TimeoutError
        probe.result()

    async def _probe(self):
        async with self.connection() as conn:
            result = await conn.execute("""
                SELECT CASE WHEN to_regclass('applications') IS NULL THEN NULL
                   ELSE NOT current_setting('transaction_read_only')::boolean
                   AND has_table_privilege('applications', 'SELECT')
                   AND has_table_privilege('applications', 'INSERT')
                   AND coalesce(has_sequence_privilege(pg_get_serial_sequence('applications', 'id'), 'USAGE'), false)
                   END AS writable
            """)
            writable = (await result.fetchone())["writable"]
            if writable is None:
                self.initialized = False
            if not writable:
                raise psycopg.OperationalError("database not writable")

    async def create_application(self):
        async with self.connection() as conn:
            result = await conn.execute("""
                INSERT INTO applications (status) VALUES ('approved')
                RETURNING id, created_at, status
            """)
            return await result.fetchone()

    async def recent_applications(self):
        async with self.connection() as conn:
            result = await conn.execute("""
                SELECT id, created_at, status FROM applications
                ORDER BY created_at DESC, id DESC LIMIT 10
            """)
            return await result.fetchall()

    async def count_applications(self):
        async with self.connection() as conn:
            result = await conn.execute("SELECT COUNT(*) AS total FROM applications")
            return (await result.fetchone())["total"]
