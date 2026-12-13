"""Postgres-backed task store (psycopg 3 with a connection pool)."""

from __future__ import annotations

import os
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from psycopg_pool import ConnectionPool, PoolTimeout

from .models import Task
from .store import StoreUnavailableError

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    seq        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id         uuid        NOT NULL UNIQUE,
    title      text        NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
    due_date   date,
    created_at timestamptz NOT NULL DEFAULT now()
)
"""

_SCHEMA_LOCK_KEY = 4402
_TASK_TIMEOUT = 4.0
_PING_TIMEOUT = 3.0


class PostgresTaskStore:
    def __init__(self, conninfo: str) -> None:
        self._pool = ConnectionPool(
            conninfo,
            min_size=1,
            max_size=5,
            open=False,
            timeout=_TASK_TIMEOUT,
            check=ConnectionPool.check_connection,
            kwargs={
                "connect_timeout": 3,
                "tcp_user_timeout": 3000,
                "options": "-c statement_timeout=5000",
                "application_name": "taskboard44-api",
            },
        )
        self._open_lock = threading.Lock()
        self._opened = False
        self._schema_lock = threading.Lock()
        self._schema_ready = False

    @classmethod
    def from_env(cls) -> PostgresTaskStore:
        return cls(os.environ.get("DATABASE_URL", ""))

    def close(self) -> None:
        with self._open_lock:
            if self._opened:
                self._pool.close()
                self._opened = False

    def _ensure_open(self) -> None:
        with self._open_lock:
            if not self._opened:
                self._pool.open(wait=False)
                self._opened = True

    def _ensure_schema(self, conn: psycopg.Connection) -> None:
        if self._schema_ready:
            return
        with self._schema_lock:
            if self._schema_ready:
                return
            with conn.transaction():
                conn.execute("SELECT pg_advisory_xact_lock(%s)", (_SCHEMA_LOCK_KEY,))
                conn.execute(_SCHEMA)
            self._schema_ready = True

    @contextmanager
    def _conn(self, timeout: float) -> Iterator[psycopg.Connection]:
        try:
            self._ensure_open()
            with self._pool.connection(timeout=timeout) as conn:
                self._ensure_schema(conn)
                yield conn
        except (psycopg.OperationalError, psycopg.InterfaceError, PoolTimeout) as exc:
            raise StoreUnavailableError("The task store is unavailable.") from exc

    def add(self, title: str, due_date: str | None) -> Task:
        uid = uuid.uuid4()
        with self._conn(_TASK_TIMEOUT) as conn:
            conn.execute(
                "INSERT INTO tasks (id, title, due_date) VALUES (%s, %s, %s)",
                (uid, title, due_date),
            )
        return Task(id=str(uid), title=title, due_date=due_date)

    def list_all(self) -> list[Task]:
        with self._conn(_TASK_TIMEOUT) as conn:
            rows = conn.execute("SELECT id, title, due_date FROM tasks ORDER BY seq").fetchall()
        return [
            Task(id=str(row[0]), title=row[1], due_date=row[2].isoformat() if row[2] else None)
            for row in rows
        ]

    def ping(self) -> bool:
        try:
            with self._conn(_PING_TIMEOUT) as conn:
                conn.execute("SELECT 1")
        except StoreUnavailableError:
            return False
        return True
