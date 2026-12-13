"""Shared pytest fixtures."""

from __future__ import annotations

import os
import socket
import threading
from collections.abc import Callable, Iterator
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import pytest
from fastapi.testclient import TestClient

from taskboard44_api.main import create_app
from taskboard44_api.tasks import TaskStore


@pytest.fixture()
def client() -> TestClient:
    """A TestClient for the application on the in-memory test double."""
    return TestClient(create_app(TaskStore()))


@pytest.fixture()
def contract_send() -> Callable[[str, dict[str, Any]], tuple[int, Any]]:
    """Contract check in process on the in-memory test double (no database needed)."""
    contract_client = TestClient(create_app(TaskStore()))

    def send(endpoint: str, body: dict[str, Any]) -> tuple[int, Any]:
        method, path = endpoint.split(" ", 1)
        if "{" in path:
            raise AssertionError(
                f"{endpoint} has a path parameter: override contract_send in tests/conftest.py"
            )
        response = contract_client.request(method, path, json=body)
        try:
            return response.status_code, response.json()
        except ValueError:
            return response.status_code, response.text

    return send


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    """DSN of a real Postgres: TEST_DATABASE_URL, else a testcontainers container.

    Fails (never skips) when neither is available, so acceptance tests cannot pass vacuously.
    """
    env_url = os.environ.get("TEST_DATABASE_URL")
    if env_url:
        yield env_url
        return
    try:
        from testcontainers.postgres import PostgresContainer

        container = PostgresContainer("postgres:17-alpine", driver=None)
        container.start()
    except Exception as exc:  # noqa: BLE001 - any start failure must fail the test
        pytest.fail(
            "No Postgres for the tests: set TEST_DATABASE_URL or make Docker available "
            f"({type(exc).__name__}: {exc})",
            pytrace=False,
        )
    try:
        yield container.get_connection_url()
    finally:
        container.stop()


@pytest.fixture()
def pg_url(postgres_url: str) -> str:
    """The Postgres DSN with the tasks table dropped: every test starts empty."""
    import psycopg

    with psycopg.connect(postgres_url, autocommit=True, connect_timeout=10) as conn:
        conn.execute("DROP TABLE IF EXISTS tasks")
    return postgres_url


class PgProxy:
    """A threaded TCP forwarder in front of Postgres that can be cut and restored."""

    def __init__(self, target_host: str, target_port: int, port: int = 0) -> None:
        self._target = (target_host, target_port)
        self._lock = threading.Lock()
        self._conns: list[socket.socket] = []
        self._listener: socket.socket | None = None
        self.port = port
        self._listen()

    def _listen(self) -> None:
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", self.port))
        listener.listen(16)
        self.port = listener.getsockname()[1]
        self._listener = listener
        threading.Thread(target=self._accept, args=(listener,), daemon=True).start()

    def _accept(self, listener: socket.socket) -> None:
        while True:
            try:
                client_sock, _ = listener.accept()
            except OSError:
                return
            if listener is not self._listener:
                client_sock.close()
                return
            try:
                upstream = socket.create_connection(self._target, timeout=5)
            except OSError:
                client_sock.close()
                continue
            upstream.settimeout(None)
            with self._lock:
                self._conns.extend([client_sock, upstream])
            threading.Thread(target=self._pump, args=(client_sock, upstream), daemon=True).start()
            threading.Thread(target=self._pump, args=(upstream, client_sock), daemon=True).start()

    @staticmethod
    def _pump(src: socket.socket, dst: socket.socket) -> None:
        try:
            while data := src.recv(65536):
                dst.sendall(data)
        except OSError:
            pass
        finally:
            for s in (src, dst):
                try:
                    s.close()
                except OSError:
                    pass

    def cut(self) -> None:
        """Close open sockets and refuse new connections."""
        if self._listener is not None:
            listener, self._listener = self._listener, None
            try:
                listener.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            listener.close()
        with self._lock:
            conns, self._conns = self._conns, []
        for s in conns:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                s.close()
            except OSError:
                pass

    def restore(self) -> None:
        """Accept connections again on the same port."""
        if self._listener is None:
            self._listen()

    def stop(self) -> None:
        self.cut()


@pytest.fixture()
def pg_proxy(pg_url: str) -> Iterator[object]:
    """A proxy to pg_url with .url, .cut() and .restore() (same port)."""
    parts = urlsplit(pg_url)
    proxy = PgProxy(parts.hostname or "127.0.0.1", parts.port or 5432)
    userinfo = parts.netloc.rpartition("@")[0]
    netloc = f"{userinfo}@127.0.0.1:{proxy.port}" if userinfo else f"127.0.0.1:{proxy.port}"
    proxy.url = urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))  # type: ignore[attr-defined]
    try:
        yield proxy
    finally:
        proxy.stop()


@pytest.fixture()
def unreachable_pg_url() -> str:
    """A DSN to 127.0.0.1 on a free, closed port: connections are refused."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    return f"postgresql://127.0.0.1:{port}/postgres"


@pytest.fixture()
def make_client() -> Iterator[Callable[[str], TestClient]]:
    """make_client(url): TestClient for create_app(PostgresTaskStore(url)), closed at teardown."""
    stores: list[object] = []

    def _make(url: str) -> TestClient:
        from taskboard44_api.tasks import PostgresTaskStore

        store = PostgresTaskStore(url)
        stores.append(store)
        return TestClient(create_app(store))

    try:
        yield _make
    finally:
        for store in stores:
            close = getattr(store, "close", None)
            if close is not None:
                close()
