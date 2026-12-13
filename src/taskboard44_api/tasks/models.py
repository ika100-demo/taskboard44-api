"""Task request and response models."""

from __future__ import annotations

import re
from datetime import date
from typing import Annotated

from pydantic import BaseModel, StringConstraints, field_validator

_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


class TaskCreate(BaseModel):
    title: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=200, strict=True),
    ]
    due_date: str | None = None

    @field_validator("due_date")
    @classmethod
    def _check_due_date(cls, v: str | None) -> str | None:
        if v is None:
            return v
        if not _DATE_RE.fullmatch(v):
            raise ValueError("due_date must be a calendar date in YYYY-MM-DD format")
        try:
            date.fromisoformat(v)
        except ValueError as exc:
            raise ValueError("due_date must be a calendar date in YYYY-MM-DD format") from exc
        return v


class Task(BaseModel):
    id: str
    title: str
    due_date: str | None
