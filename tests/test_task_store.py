"""Unit tests for the in-memory task store."""

from __future__ import annotations

from taskboard44_api.tasks import TaskStore


def test_add_preserves_order() -> None:
    store = TaskStore()
    for t in ("a", "b", "c"):
        store.add(t, None)
    assert [t.title for t in store.list_all()] == ["a", "b", "c"]


def test_ids_unique_for_same_title() -> None:
    store = TaskStore()
    a = store.add("same", None)
    b = store.add("same", "2027-01-31")
    assert a.id and b.id and a.id != b.id


def test_list_returns_independent_copy() -> None:
    store = TaskStore()
    store.add("a", None)
    snapshot = store.list_all()
    snapshot.clear()
    assert len(store.list_all()) == 1
