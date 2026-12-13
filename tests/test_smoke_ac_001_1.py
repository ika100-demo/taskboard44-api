"""Smoke tests for AC-001.1 (create a task) against SMOKE_BASE_URL."""

from __future__ import annotations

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
def test_smoke_create_task(smoke_base_url: str) -> None:  # AC-001.1
    title = f"smoke-{uuid.uuid4()}"
    status, body = _request(
        smoke_base_url + "/tasks", "POST", {"title": title, "due_date": "2027-01-31"}
    )
    assert status == 201
    assert isinstance(body["id"], str) and body["id"]
    assert body["title"] == title
    assert body["due_date"] == "2027-01-31"


@pytest.mark.smoke
def test_smoke_list_tasks_readonly(smoke_base_url: str) -> None:  # AC-001.1
    status, body = _request(smoke_base_url + "/tasks")
    assert status == 200
    assert isinstance(body, list)
