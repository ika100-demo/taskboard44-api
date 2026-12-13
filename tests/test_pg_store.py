"""Store-level tests of PostgresTaskStore against a real Postgres."""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from typing import Any

import pytest

from taskboard44_api.tasks import PostgresTaskStore, StoreUnavailableError


@pytest.fixture()
def stores() -> Iterator[list[PostgresTaskStore]]:
    made: list[PostgresTaskStore] = []
    yield made
    for s in made:
        s.close()


@pytest.fixture()
def make_store(stores: list[PostgresTaskStore]):  # type: ignore[no-untyped-def]
    def _make(url: str) -> PostgresTaskStore:
        s = PostgresTaskStore(url)
        stores.append(s)
        return s

    return _make


def test_creation_order(pg_url: str, make_store: Any) -> None:
    store = make_store(pg_url)
    titles = ["b", "a", "c"]
    for t in titles:
        store.add(t, None)
    assert [t.title for t in store.list_all()] == titles


def test_distinct_ids_for_same_title(pg_url: str, make_store: Any) -> None:
    store = make_store(pg_url)
    a = store.add("same", None)
    b = store.add("same", None)
    assert a.id != b.id
    assert {t.id for t in store.list_all()} == {a.id, b.id}


def test_due_date_round_trip(pg_url: str, make_store: Any) -> None:
    store = make_store(pg_url)
    store.add("with", "2030-02-28")
    store.add("without", None)
    tasks = store.list_all()
    assert [t.due_date for t in tasks] == ["2030-02-28", None]


def test_second_instance_sees_tasks(pg_url: str, make_store: Any) -> None:
    first = make_store(pg_url)
    created = first.add("shared", "2031-01-01")
    second = make_store(pg_url)
    assert second.list_all() == [created]


def test_unreachable_raises_fast(unreachable_pg_url: str, make_store: Any) -> None:
    store = make_store(unreachable_pg_url)
    start = time.monotonic()
    with pytest.raises(StoreUnavailableError):
        store.add("x", None)
    with pytest.raises(StoreUnavailableError):
        store.list_all()
    assert store.ping() is False
    assert time.monotonic() - start < 5 * 2 + 3


def test_each_unreachable_call_under_five_seconds(unreachable_pg_url: str, make_store: Any) -> None:
    store = make_store(unreachable_pg_url)
    for call in (lambda: store.add("x", None), store.list_all):
        start = time.monotonic()
        with pytest.raises(StoreUnavailableError):
            call()
        assert time.monotonic() - start < 5


def test_recovers_after_outage(pg_proxy: Any, make_store: Any) -> None:
    store = make_store(pg_proxy.url)
    created = store.add("before", None)
    assert store.ping() is True
    pg_proxy.cut()
    assert store.ping() is False
    pg_proxy.restore()
    assert store.ping() is True
    assert created in store.list_all()


def test_concurrent_schema_bootstrap(pg_url: str, make_store: Any) -> None:
    stores = [make_store(pg_url) for _ in range(2)]
    errors: list[BaseException] = []
    barrier = threading.Barrier(2)

    def run(s: PostgresTaskStore) -> None:
        try:
            barrier.wait()
            s.add("x", None)
        except BaseException as exc:  # noqa: BLE001 - collect for the assertion
            errors.append(exc)

    threads = [threading.Thread(target=run, args=(s,)) for s in stores]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    assert len(stores[0].list_all()) == 2
