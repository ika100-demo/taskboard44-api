---
spec_id: 002-store-tasks-in-postgres
shape: service-python
spec_hash: d22f64bdd4db
summary: Tasks stored in Postgres (psycopg 3 + checked pool), 503 on database outage, /ready follows the database
tasks:
  - id: t1
    title: Add psycopg, psycopg-pool and testcontainers dependencies
    files: [pyproject.toml, uv.lock]
    covers: []
    parallel_safe: true
    depends_on: []
    done: true
  - id: t2
    title: Add PostgresTaskStore, TaskRepository protocol and Postgres test fixtures
    files: [src/taskboard44_api/tasks/store.py, src/taskboard44_api/tasks/pg_store.py, src/taskboard44_api/tasks/__init__.py, tests/conftest.py, tests/test_pg_store.py]
    covers: [AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.6, AC-002.7]
    parallel_safe: true
    depends_on: [t1]
    done: true
  - id: t3
    title: Wire the Postgres store into the app (create_app, 503 handler, /ready check)
    files: [src/taskboard44_api/main.py, src/taskboard44_api/tasks/router.py, src/taskboard44_api/tasks/store.py, tests/conftest.py, docs/env-vars.md, docs/project-notes.md]
    covers: [AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.6, AC-002.7]
    parallel_safe: true
    depends_on: [t2]
    done: true
human_steps:
  - In ika100-demo/taskboard44-gitops system.yaml, check that the taskboard44-api readiness probe on /ready has timeoutSeconds of at least 4 (the database check may take up to 3 s; the Kubernetes default of 1 s would mark pods unready during slow but healthy connects)
  - The spec-001 human step "run exactly one replica" no longer applies; the system plan sets replicas 2 in dev
  - Create the ADR for the storage stack (this planning agent could not run it), cplat adr add postgres-task-store --decision "Tasks are stored in Postgres via psycopg 3 and psycopg_pool; schema created by the service itself", then fill its MADR sections from design.md Decisions
---

# Plan — 002 Store tasks in Postgres

Three strictly sequential tasks: the dependencies first, then the store with its own fixtures and unit tests (it does not yet change any route, so existing tests stay green), then the wiring into the app that makes the HTTP acceptance tests pass. The contract, signatures, schema and test fixtures are in [design.md](design.md).

## t1 — Add psycopg, psycopg-pool and testcontainers dependencies

**Files:** pyproject.toml, uv.lock
**Covers:** none (packages only)
**Goal:** The runtime and test libraries are installed and locked, so later tasks and the acceptance tests can import them.

**Implementation notes:**
- `[project].dependencies`: add `"psycopg[binary]>=3.2"` and `"psycopg-pool>=3.2"` (the binary wheel bundles libpq, so the slim image needs no apt package).
- `[project.optional-dependencies].dev`: add `"testcontainers[postgres]>=4.8"`.
- Refresh `uv.lock` through the devbox environment (`devbox run test-fast` runs the init hook `uv sync --all-extras`, which re-locks), never `uv add` or `pip` directly.
- `devbox run audit` must stay green.

**Done when:** `uv.lock` contains the three packages, `devbox run quality` and `devbox run audit` pass, and the existing tests still pass.

## t2 — Add PostgresTaskStore, TaskRepository protocol and Postgres test fixtures

**Files:** src/taskboard44_api/tasks/store.py, src/taskboard44_api/tasks/pg_store.py, src/taskboard44_api/tasks/__init__.py, tests/conftest.py, tests/test_pg_store.py
**Covers:** AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.6, AC-002.7
**Goal:** A Postgres-backed store that keeps tasks durably in creation order, creates its table when missing, raises `StoreUnavailableError` within the timeouts when the database is unreachable, and recovers without a restart.

**Implementation notes:**
- `store.py`: add `StoreUnavailableError(Exception)` and `TaskRepository(Protocol)` (`add`, `list_all`, `ping`) as in design.md. Give the in-memory `TaskStore` a `ping() -> bool` returning `True`. Leave `get_task_store()` unchanged here (t3 changes it).
- `pg_store.py`: `PostgresTaskStore(conninfo)` and `from_env()` (`os.environ.get("DATABASE_URL", "")`; an empty conninfo lets libpq read `PG*`). The pool is exactly as in design.md: `open=False`, opened lazily under a `threading.Lock`, `check=ConnectionPool.check_connection`, `timeout=4`, libpq kwargs `connect_timeout=3`, `tcp_user_timeout=3000`, `options="-c statement_timeout=5000"`.
- Schema: run the DDL from design.md "Data" under `SELECT pg_advisory_xact_lock(4402)` in one transaction, on the first successful connection. Set a `_schema_ready` flag only after the commit.
- `add`: generate the id with `uuid.uuid4()`, then a single `INSERT` and commit. Return `Task(id=str(uid), title=title, due_date=due_date)`.
- `list_all`: `SELECT id, title, due_date FROM tasks ORDER BY seq`. Map each row to `Task(id=str(id), title=title, due_date=d.isoformat() if d else None)`.
- `ping`: `SELECT 1` with a pool wait of 3 s. It returns `False` on `StoreUnavailableError` and never raises.
- Error mapping: wrap `psycopg.OperationalError`, `psycopg.InterfaceError` and `psycopg_pool.PoolTimeout` in `StoreUnavailableError` (`raise ... from e`). Never put the conninfo into a message or a log.
- `close()`: close the pool when it was opened. The method is idempotent.
- `__init__.py`: also export `PostgresTaskStore`, `TaskRepository` and `StoreUnavailableError`.
- `tests/conftest.py`: add the fixtures `postgres_url`, `pg_url`, `pg_proxy` and `unreachable_pg_url` exactly as in the design.md "Test hooks" table. `pg_proxy` is a threaded TCP forwarder on `127.0.0.1`: `cut()` closes the listener and every forwarded socket, and `restore()` binds the same port again. Use only literal DSNs without credentials. The testcontainers URL is built at runtime with `driver=None`. Keep the existing `client` fixture as it is.
- `tests/test_pg_store.py` (unit tests, real Postgres via `pg_url`):
  - creation order across 3 adds, and ids that stay distinct for the same title
  - `due_date` round trip, including `None`
  - a second store instance sees the first one's tasks
  - with `unreachable_pg_url`, `add` and `list_all` raise `StoreUnavailableError` in under 5 s and `ping()` is `False`
  - after `pg_proxy.cut()` and `.restore()`, `ping()` is `True` again and the earlier tasks are listed
  - two stores bootstrapping the schema at the same time both succeed

**Done when:** `tests/test_pg_store.py` passes against a real Postgres (Docker or `TEST_DATABASE_URL`), all existing tests still pass, and `devbox run quality` is green. The HTTP acceptance tests for spec 002 pass only after t3.

## t3 — Wire the Postgres store into the app (create_app, 503 handler, /ready check)

**Files:** src/taskboard44_api/main.py, src/taskboard44_api/tasks/router.py, src/taskboard44_api/tasks/store.py, tests/conftest.py, docs/env-vars.md, docs/project-notes.md
**Covers:** AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.6, AC-002.7
**Goal:** The service serves `GET /tasks` and `POST /tasks` from Postgres and answers 503 `{"detail": "The task store is unavailable."}` when the database is unreachable. `/ready` follows the database while `/health` stays 200. The spec-001 tests and the contract check still pass on the in-memory double.

**Implementation notes:**
- `main.py`: add `create_app(store: TaskRepository | None = None) -> FastAPI`. It stores `store or PostgresTaskStore.from_env()` on `app.state.task_store` and keeps the middleware, tracing, router and `/health`, `/ping` and `/metrics` as they are. Then `app = create_app()` at module level.
- `main.py` lifespan: on startup call `ping()` once as a best effort (log `task_store_unavailable` and keep starting on `False`). On shutdown call `close()` if the store has it.
- `main.py`: `/ready` returns `200 {"status": "ready"}` when `ping()` is true, else a `JSONResponse(503, {"status": "unavailable"})`. It reads the store through the `get_task_store` dependency, so overrides apply.
- `main.py`: add an exception handler for `StoreUnavailableError` that returns `JSONResponse(503, {"detail": "The task store is unavailable."})` and logs `task_store_unavailable` with `error_type` only.
- `store.py`: change `get_task_store(request: Request) -> TaskRepository` to return `request.app.state.task_store`, and drop the module singleton `_store`.
- `router.py`: type the dependency as `TaskRepository`. Validation stays in `TaskCreate`, so a 422 never reaches the store (AC-002.5).
- `tests/conftest.py`:
  - add `make_client` as in design.md, closing the stores it made at teardown
  - change `client` to `TestClient(create_app(TaskStore()))`
  - override `contract_send` so the contract check runs in process on `create_app(TaskStore())`, keeping the default's send logic. Without the override it would need a database.
- `docs/env-vars.md`: add a "Database" section covering `DATABASE_URL` (preferred) and `PGHOST`/`PGPORT`/`PGDATABASE`/`PGUSER`/`PGPASSWORD` (used when `DATABASE_URL` is unset), injected by the system's `postgres` resource. Add `TEST_DATABASE_URL` (tests only). Use only example DSNs without credentials, such as `postgresql://host/<db>`.
- `docs/project-notes.md`: tests need Docker (testcontainers) or `TEST_DATABASE_URL`. The in-memory `TaskStore` is a test double only. The service creates its `tasks` table itself.

**Done when:**
- all acceptance tests for AC-002.1 to AC-002.7 pass
- `tests/test_tasks_acceptance.py` (spec 001), `tests/test_health.py`, `tests/test_metrics.py` and `tests/test_contract.py` pass unchanged
- `devbox run ci` is green
