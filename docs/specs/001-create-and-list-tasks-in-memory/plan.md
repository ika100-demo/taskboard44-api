---
spec_id: 001-create-and-list-tasks-in-memory
shape: service-python
spec_hash: 82899e727881
summary: POST /tasks and GET /tasks backed by a process-local, lock-guarded in-memory store
tasks:
  - id: t1
    title: Add tasks package (models, in-memory store, router) and mount it in the app
    files: [src/taskboard44_api/tasks/__init__.py, src/taskboard44_api/tasks/models.py, src/taskboard44_api/tasks/store.py, src/taskboard44_api/tasks/router.py, src/taskboard44_api/main.py, tests/test_task_store.py, tests/test_task_models.py]
    covers: [AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6, AC-001.7]
    parallel_safe: true
    depends_on: []
    done: true
human_steps:
  - Check that the taskboard44-api entry in ika100-demo/taskboard44-gitops system.yaml runs exactly one replica (replicas 1, no autoscaling) while tasks are stored in memory (spec note, design.md Decisions)
---

# Plan — 001 Create and list tasks in memory

One task: the feature is a single small package whose parts (models, store, router, mounting) are only testable together through the acceptance tests; splitting it would serialize the same coder work without any parallelism. The contract, signatures and test hook are in [design.md](design.md).

## t1 — Add tasks package (models, in-memory store, router) and mount it in the app

**Files:** src/taskboard44_api/tasks/__init__.py, src/taskboard44_api/tasks/models.py, src/taskboard44_api/tasks/store.py, src/taskboard44_api/tasks/router.py, src/taskboard44_api/main.py, tests/test_task_store.py, tests/test_task_models.py
**Covers:** AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6, AC-001.7
**Goal:** Clients can create a task with a trimmed 1..200 character title and an optional `YYYY-MM-DD` due date, and list all tasks of the process in creation order, with FastAPI's native 422 naming the failing field.

**Implementation notes:**
- `models.py`: `TaskCreate` and `Task` exactly as in design.md "Signatures"; `title` via `StringConstraints(strip_whitespace=True, min_length=1, max_length=200, strict=True)`.
- `models.py`: `due_date` `field_validator`: `None` passes; otherwise `re.fullmatch(r"\d{4}-\d{2}-\d{2}", v)` and `date.fromisoformat(v)`, raising `ValueError` on failure; return the string unchanged.
- `store.py`: `TaskStore` with a `threading.Lock`, `add()` creating `str(uuid.uuid4())` ids and appending, `list_all()` returning a copy; module-level singleton and `get_task_store()`.
- `router.py`: `APIRouter(tags=["tasks"])`; `POST /tasks` (`status_code=201`, `response_model=Task`) and `GET /tasks` (`response_model=list[Task]`), both sync, store injected with `Depends(get_task_store)`.
- `router.py`: log `task_created` with `task_id` through structlog; never log the title.
- `__init__.py`: re-export `router`, `TaskStore`, `get_task_store`, `Task`, `TaskCreate`.
- `main.py`: `app.include_router(tasks_router)`; nothing else changes.
- Unit tests: `tests/test_task_store.py` (order, unique ids, list copy is independent of the store), `tests/test_task_models.py` (trim, 200/201 chars, whitespace-only, due-date regex vs `20270131`, `2027-02-30`, integer).

**Done when:** all acceptance tests for AC-001.1 to AC-001.7 pass (the smoke tests for AC-001.1 and AC-001.5 run after deploy), the unit tests pass, and `devbox run ci` is green.
