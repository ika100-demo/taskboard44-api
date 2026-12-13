"""Unit tests for task input models."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from taskboard44_api.tasks import TaskCreate


def test_title_is_trimmed() -> None:
    assert TaskCreate(title="  Buy milk  ").title == "Buy milk"


def test_title_length_limits() -> None:
    assert TaskCreate(title="x" * 200).title == "x" * 200
    with pytest.raises(ValidationError):
        TaskCreate(title="x" * 201)


@pytest.mark.parametrize("title", ["", "   "])
def test_title_empty_or_whitespace_rejected(title: str) -> None:
    with pytest.raises(ValidationError):
        TaskCreate(title=title)


def test_valid_due_date_unchanged() -> None:
    assert TaskCreate(title="t", due_date="2027-01-31").due_date == "2027-01-31"


@pytest.mark.parametrize("value", ["20270131", "2027-02-30", "31.01.2027", 20270131])
def test_invalid_due_date_rejected(value: Any) -> None:
    with pytest.raises(ValidationError):
        TaskCreate(title="t", due_date=value)
