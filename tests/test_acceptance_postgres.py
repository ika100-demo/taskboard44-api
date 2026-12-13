"""Acceptance tests for spec 002 (store tasks in Postgres)."""

from __future__ import annotations

import time

import pytest

UNAVAILABLE = {"detail": "The task store is unavailable."}


def _create(client, title, due_date=None):
    payload = {"title": title}
    if due_date is not None:
        payload["due_date"] = due_date
    r = client.post("/tasks", json=payload)
    assert r.status_code == 201
    return r.json()


def test_restart_keeps_tasks(make_client, pg_url):  # AC-002.1
    c1 = make_client(pg_url)
    created = _create(c1, "Buy milk", "2027-01-31")
    c1.app.state.task_store.close()

    c2 = make_client(pg_url)
    r = c2.get("/tasks")
    assert r.status_code == 200
    found = [t for t in r.json() if t["id"] == created["id"]]
    assert len(found) == 1
    assert found[0]["title"] == created["title"] == "Buy milk"
    assert found[0]["due_date"] == created["due_date"] == "2027-01-31"


def test_two_instances_share_tasks(make_client, pg_url):  # AC-002.2
    a = make_client(pg_url)
    b = make_client(pg_url)
    created = _create(a, "shared")
    for i in range(10):
        c = a if i % 2 == 0 else b
        r = c.get("/tasks")
        assert r.status_code == 200
        assert created["id"] in [t["id"] for t in r.json()]


def test_list_empty(make_client, pg_url):  # AC-002.3
    r = make_client(pg_url).get("/tasks")
    assert r.status_code == 200
    assert r.json() == []


def test_list_in_creation_order(make_client, pg_url):  # AC-002.3
    c = make_client(pg_url)
    created = [
        _create(c, "one", "2027-01-01"),
        _create(c, "two"),
        _create(c, "three", "2027-03-03"),
        _create(c, "one"),
    ]
    r = c.get("/tasks")
    assert r.status_code == 200
    assert r.json() == created
    assert [t["title"] for t in r.json()] == ["one", "two", "three", "one"]


@pytest.mark.parametrize("due", [None, "2027-02-01"])
def test_create_with_and_without_due_date(make_client, pg_url, due):  # AC-002.4
    c = make_client(pg_url)
    payload = {"title": "Call Bob"}
    if due:
        payload["due_date"] = due
    r = c.post("/tasks", json=payload)
    assert r.status_code == 201
    assert r.json()["due_date"] == due
    listed = c.get("/tasks").json()
    assert [(t["title"], t["due_date"]) for t in listed] == [("Call Bob", due)]


@pytest.mark.parametrize(
    ("payload", "expected_type"),
    [
        ({}, "missing"),
        ({"title": ""}, "string_too_short"),
        ({"title": "   "}, "string_too_short"),
        ({"title": "x" * 201}, "string_too_long"),
        ({"title": "  " + "x" * 201 + "  "}, "string_too_long"),
    ],
    ids=["missing", "empty", "spaces", "too-long", "too-long-padded"],
)
def test_invalid_title_rejected(make_client, pg_url, payload, expected_type):  # AC-002.5
    c = make_client(pg_url)
    r = c.post("/tasks", json=payload)
    assert r.status_code == 422
    entries = [e for e in r.json()["detail"] if e["loc"][-1] == "title"]
    assert [e["type"] for e in entries] == [expected_type]
    listed = c.get("/tasks")
    assert listed.status_code == 200
    assert listed.json() == []


def test_unreachable_database_answers_503(make_client, unreachable_pg_url):  # AC-002.6
    c = make_client(unreachable_pg_url)
    start = time.monotonic()
    got = c.get("/tasks")
    assert got.status_code == 503
    assert got.json() == UNAVAILABLE
    assert time.monotonic() - start < 5

    start = time.monotonic()
    posted = c.post("/tasks", json={"title": "lost"})
    assert posted.status_code == 503
    assert posted.json() == UNAVAILABLE
    assert time.monotonic() - start < 5

    assert c.get("/ready").status_code == 503
    assert c.get("/health").status_code == 200


def test_cut_database_answers_503_and_creates_nothing(make_client, pg_url, pg_proxy):  # AC-002.6
    c = make_client(pg_proxy.url)
    _create(c, "before")
    pg_proxy.cut()

    start = time.monotonic()
    got = c.get("/tasks")
    assert got.status_code == 503
    assert got.json() == UNAVAILABLE
    assert time.monotonic() - start < 5

    start = time.monotonic()
    posted = c.post("/tasks", json={"title": "during"})
    assert posted.status_code == 503
    assert posted.json() == UNAVAILABLE
    assert time.monotonic() - start < 5
    assert c.get("/ready").status_code == 503
    assert c.get("/health").status_code == 200

    direct = make_client(pg_url).get("/tasks").json()
    assert [t["title"] for t in direct] == ["before"]


def test_recovers_after_outage(make_client, pg_proxy):  # AC-002.7
    c = make_client(pg_proxy.url)
    created = [_create(c, "one", "2027-05-05"), _create(c, "two")]
    pg_proxy.cut()
    assert c.get("/tasks").status_code == 503
    assert c.get("/ready").status_code == 503

    pg_proxy.restore()
    assert c.get("/ready").status_code == 200
    r = c.get("/tasks")
    assert r.status_code == 200
    assert r.json() == created
