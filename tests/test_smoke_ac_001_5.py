"""Smoke tests for AC-001.5 (list tasks in creation order) against SMOKE_BASE_URL."""

from __future__ import annotations

import datetime
import json
import urllib.request
import uuid

import pytest


def _request(url: str, method: str = "GET", body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        url, data=data, method=method, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=10) as response:
        return response.status, json.load(response)


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_list_in_creation_order(smoke_base_url: str) -> None:  # AC-001.5
    run = uuid.uuid4()
    created = []
    for n in range(3):
        status, body = _request(smoke_base_url + "/tasks", "POST", {"title": f"smoke-{run}-{n}"})
        assert status == 201
        created.append(body)
    status, listed = _request(smoke_base_url + "/tasks")
    assert status == 200
    mine = [t for t in listed if t["title"].startswith(f"smoke-{run}-")]
    assert mine == created


@pytest.mark.smoke
def test_smoke_list_shape_readonly(smoke_base_url: str) -> None:  # AC-001.5
    req = urllib.request.Request(smoke_base_url + "/tasks", method="GET")
    with urllib.request.urlopen(req, timeout=10) as response:
        assert response.status == 200
        assert response.headers.get_content_type() == "application/json"
        listed = json.load(response)
    # A missing endpoint (404/405/HTML page) fails above; the body must be a JSON array.
    assert isinstance(listed, list)
    for task in listed:
        assert isinstance(task, dict)
        assert set(task) == {"id", "title", "due_date"}
        assert isinstance(task["id"], str)
        assert task["id"]
        assert isinstance(task["title"], str)
        assert task["title"] == task["title"].strip()
        assert 1 <= len(task["title"]) <= 200
        if task["due_date"] is not None:
            assert isinstance(task["due_date"], str)
            datetime.date.fromisoformat(task["due_date"])
    ids = [task["id"] for task in listed]
    assert len(ids) == len(set(ids))
