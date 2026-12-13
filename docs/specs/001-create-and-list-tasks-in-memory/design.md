# Design — 001 Create and list tasks in memory

## Decisions

- Tasks live in a process-local, lock-guarded list behind a small `TaskStore` class, reached by the routes only through the FastAPI dependency `get_task_store`. The list keeps creation order for free (AC-001.5); the lock makes concurrent `POST`s safe because sync routes run in the threadpool; the dependency lets tests swap in a fresh store, so "no task since start" (AC-001.6) is testable without restarting the app. No ADR: the in-memory store is explicitly temporary (spec non-goal "Durable storage"), and a later storage spec replaces `TaskStore` behind the same interface.
- `id` is `str(uuid.uuid4())` (A4, AC-001.7): opaque, unique without coordination, and stays valid when storage later becomes durable.
- `due_date` is validated as a string against `^\d{4}-\d{2}-\d{2}$` and then `datetime.date.fromisoformat`, and stored and returned as the exact string sent. Pydantic's lax `date` type would also accept integers (Unix timestamps), which A2/AC-001.4 rule out; the regex also blocks the compact `20270131` that `fromisoformat` accepts.
- `title` is trimmed, then checked for 1..200 characters, and stored trimmed (A3, AC-001.3) via `Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]` (strict string: a non-string title is 422 too).
- Validation errors use FastAPI's native 422 body unchanged (A6): the field is the last element of `loc`. No custom error handler.
- Unknown request fields are ignored (pydantic default), so clients may evolve ahead of the server.
- The spec's note "Run a single replica while storage is in memory" is followed as a human step in plan.md (check `replicas: 1` for `taskboard44-api` in the gitops repo's `system.yaml`), not a gitops task: the component's entry and file path in `ika100-demo/taskboard44-gitops` are not known from this repo, and the platform default is one replica.

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard44_api/tasks/__init__.py` | re-exports `router`, `TaskStore`, `get_task_store` | new |
| `src/taskboard44_api/tasks/models.py` | `TaskCreate` (request), `Task` (response) pydantic models and the `due_date` validator | new |
| `src/taskboard44_api/tasks/store.py` | `TaskStore` (add, list_all) and `get_task_store()` returning the process singleton | new |
| `src/taskboard44_api/tasks/router.py` | `APIRouter` with `POST /tasks`, `GET /tasks`; logs `task_created` (structlog, fields `task_id`, no title) | new |
| `src/taskboard44_api/main.py` | `app.include_router(tasks.router)` | changed |

Signatures:

```python
class TaskCreate(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200, strict=True)]
    due_date: str | None = None          # field_validator: None passes; else regex + date.fromisoformat, ValueError -> 422

class Task(BaseModel):
    id: str
    title: str
    due_date: str | None

class TaskStore:
    def add(self, title: str, due_date: str | None) -> Task: ...   # under lock: new uuid4 id, append, return
    def list_all(self) -> list[Task]: ...                          # under lock: copy in creation order

def get_task_store() -> TaskStore: ...   # returns the module-level singleton
```

## Contract

All bodies are `application/json`.

`POST /tasks`

- Request: `{"title": str, "due_date": "YYYY-MM-DD" | null}`; `due_date` optional, defaults to `null`. Other fields are ignored.
- `201` → `{"id": str, "title": str, "due_date": "YYYY-MM-DD" | null}`. `id` is a non-empty opaque string, unique per task (AC-001.1, AC-001.7); `title` is the trimmed title; `due_date` is the string sent, or `null` when absent or `null` (AC-001.2).
- `422` → FastAPI native error body, no task created:
  ```json
  {"detail": [{"loc": ["body", "title"], "msg": "<text>", "type": "<pydantic error type>", "input": ...}]}
  ```
  - `title` missing → `loc ["body","title"]`, `type "missing"`; empty or whitespace-only → `type "string_too_short"`; more than 200 characters after trimming → `type "string_too_long"`; not a string → `type "string_type"` (AC-001.3).
  - `due_date` not matching `YYYY-MM-DD` or not a real calendar date (`"31.01.2027"`, `"2027-02-30"`, a number) → `loc ["body","due_date"]`, `type "value_error"` (or `"string_type"` for a non-string) (AC-001.4).
  - Body not a JSON object → FastAPI native 422 with `loc ["body"]`.
  Tests identify the field by `detail[i].loc[-1]`; they do not assert on `msg`.

`GET /tasks`

- `200` → JSON array of `Task` objects in creation order, all tasks of this process, no paging (AC-001.5, AC-001.6); `[]` when none.

Test hook (in-process tests only): give each test a fresh store with
`store = TaskStore(); app.dependency_overrides[get_task_store] = lambda: store` and remove the override afterwards. Smoke tests run against a shared deployed instance, so they create `smoke-<uuid>` titles and assert only that their own tasks appear in order, never on the full list.

## Data

In memory only: `list[Task]` inside `TaskStore`, guarded by a `threading.Lock`. Lost on restart; each replica has its own list (spec non-goal).
