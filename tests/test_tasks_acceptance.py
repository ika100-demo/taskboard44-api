"""Acceptance tests for spec 001 (create and list tasks in memory)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from taskboard44_api.main import app


@pytest.fixture()
def tasks_client() -> Iterator[TestClient]:
    from taskboard44_api.tasks import TaskStore, get_task_store

    store = TaskStore()
    app.dependency_overrides[get_task_store] = lambda: store
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_task_store, None)


def _fields(response) -> list:
    return [item["loc"][-1] for item in response.json()["detail"]]


def test_ac_001_1_create_with_due_date(tasks_client):  # AC-001.1
    r = tasks_client.post("/tasks", json={"title": "Buy milk", "due_date": "2027-01-31"})
    assert r.status_code == 201
    body = r.json()
    assert isinstance(body["id"], str) and body["id"]
    assert body["title"] == "Buy milk"
    assert body["due_date"] == "2027-01-31"


def test_ac_001_2_due_date_defaults_to_null(tasks_client):  # AC-001.2
    r = tasks_client.post("/tasks", json={"title": "Call Bob"})
    assert r.status_code == 201
    assert r.json()["due_date"] is None


@pytest.mark.parametrize(
    "payload",
    [{}, {"title": ""}, {"title": "   "}, {"title": "x" * 201}],
    ids=["missing", "empty", "whitespace", "too-long"],
)
def test_ac_001_3_invalid_title(tasks_client, payload):  # AC-001.3
    r = tasks_client.post("/tasks", json=payload)
    assert r.status_code == 422
    assert "title" in _fields(r)
    listed = tasks_client.get("/tasks")
    assert listed.status_code == 200
    assert listed.json() == []


@pytest.mark.parametrize("due", ["31.01.2027", "2027-02-30"])
def test_ac_001_4_invalid_due_date(tasks_client, due):  # AC-001.4
    r = tasks_client.post("/tasks", json={"title": "Bad date", "due_date": due})
    assert r.status_code == 422
    assert "due_date" in _fields(r)
    assert tasks_client.get("/tasks").json() == []


def test_ac_001_5_list_in_creation_order(tasks_client):  # AC-001.5
    created = []
    for title, due in [("one", "2027-01-01"), ("two", None), ("three", "2027-03-03")]:
        r = tasks_client.post("/tasks", json={"title": title, "due_date": due})
        assert r.status_code == 201
        created.append(r.json())
    r = tasks_client.get("/tasks")
    assert r.status_code == 200
    assert r.json() == created
    assert [t["title"] for t in r.json()] == ["one", "two", "three"]


def test_ac_001_6_empty_list(tasks_client):  # AC-001.6
    r = tasks_client.get("/tasks")
    assert r.status_code == 200
    assert r.json() == []


def test_ac_001_7_duplicate_titles_get_distinct_ids(tasks_client):  # AC-001.7
    a = tasks_client.post("/tasks", json={"title": "same"}).json()
    b = tasks_client.post("/tasks", json={"title": "same"}).json()
    listed = tasks_client.get("/tasks").json()
    assert [t["title"] for t in listed] == ["same", "same"]
    assert a["id"] != b["id"]
    assert [t["id"] for t in listed] == [a["id"], b["id"]]
