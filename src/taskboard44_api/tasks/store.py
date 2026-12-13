"""In-memory task store."""

from __future__ import annotations

import threading
import uuid
from typing import Protocol

from fastapi import Request

from .models import Task


class StoreUnavailableError(Exception):
    """The database could not be reached or timed out."""


class TaskRepository(Protocol):
    def add(self, title: str, due_date: str | None) -> Task: ...

    def list_all(self) -> list[Task]: ...

    def ping(self) -> bool: ...


class TaskStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tasks: list[Task] = []

    def add(self, title: str, due_date: str | None) -> Task:
        task = Task(id=str(uuid.uuid4()), title=title, due_date=due_date)
        with self._lock:
            self._tasks.append(task)
        return task

    def list_all(self) -> list[Task]:
        with self._lock:
            return list(self._tasks)

    def ping(self) -> bool:
        return True


def get_task_store(request: Request) -> TaskRepository:
    store: TaskRepository = request.app.state.task_store
    return store
