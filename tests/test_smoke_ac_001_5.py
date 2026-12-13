"""Smoke tests for AC-001.5 (list tasks in creation order) against SMOKE_BASE_URL."""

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
    status, listed = _request(smoke_base_url + "/tasks")
    assert status == 200
    for task in listed:
        assert {"id", "title", "due_date"} <= set(task)
