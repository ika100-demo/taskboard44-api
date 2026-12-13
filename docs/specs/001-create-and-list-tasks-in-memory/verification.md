# Verification — 001 Create and list tasks in memory

**Result:** pass
**Commit:** bfbf6f0 · **Base:** f00e397 · **Trace:** 7/7 criteria named by tests

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-001.1 | met | `tests/test_tasks_acceptance.py::test_ac_001_1_create_with_due_date`, smoke `tests/test_smoke_ac_001_1.py::test_smoke_create_task` | `src/taskboard44_api/tasks/router.py:19`, `src/taskboard44_api/tasks/store.py:16`, `src/taskboard44_api/main.py:27` | asserts 201, non-empty string `id`, `title` "Buy milk", `due_date` "2027-01-31" |
| AC-001.2 | met | `tests/test_tasks_acceptance.py::test_ac_001_2_due_date_defaults_to_null` | `src/taskboard44_api/tasks/models.py:19` | asserts 201 and `due_date is None` |
| AC-001.3 | met | `tests/test_tasks_acceptance.py::test_ac_001_3_invalid_title` (missing, empty, whitespace, 201 chars) | `src/taskboard44_api/tasks/models.py:17` | asserts 422, `title` in `detail[].loc[-1]`, then `GET /tasks` == `[]` |
| AC-001.4 | met | `tests/test_tasks_acceptance.py::test_ac_001_4_invalid_due_date` ("31.01.2027", "2027-02-30") | `src/taskboard44_api/tasks/models.py:26` (regex), `:29` (`date.fromisoformat`) | asserts 422, `due_date` named, list empty |
| AC-001.5 | met | `tests/test_tasks_acceptance.py::test_ac_001_5_list_in_creation_order`, smoke `tests/test_smoke_ac_001_5.py::test_smoke_list_in_creation_order` | `src/taskboard44_api/tasks/router.py:27`, `src/taskboard44_api/tasks/store.py:22` | asserts 200 and list equals the three creation bodies in order |
| AC-001.6 | met | `tests/test_tasks_acceptance.py::test_ac_001_6_empty_list` | `src/taskboard44_api/tasks/store.py:14`, `:30` | fresh store via the design's dependency override; asserts 200 and `[]` |
| AC-001.7 | met | `tests/test_tasks_acceptance.py::test_ac_001_7_duplicate_titles_get_distinct_ids` | `src/taskboard44_api/tasks/store.py:17` (`uuid4`) | asserts both listed, ids differ and match the created ids |

## Non-goals

No durable storage, single-task read/update/delete, filtering/sorting/paging, auth or front end was added. No template-owned layout change: `main.py` gains only the router import and `include_router`. ✔

## Deviations from the plan

- `tests/test_tasks_acceptance.py`, `tests/test_smoke_ac_001_1.py`, `tests/test_smoke_ac_001_5.py` are in no task's `files`: acceptable, they are the acceptance and smoke tests written in the red phase before t1.
- `spec.md` status change to `building`: acceptable, lifecycle update.
- Task t1 is `done: true`; no task lacks `done`.
- The readonly smoke check `test_smoke_list_shape_readonly` (AC-001.5) passes on an empty list and cannot prove order; acceptable as the staging/prod read-only check, the writing smoke test proves the criterion in dev.

## Contract

Matches `design.md`: `POST /tasks` 201 with `id`/`title`/`due_date`, native FastAPI 422 with field in `loc[-1]`, strict trimmed title 1..200, `due_date` regex plus `fromisoformat` returned unchanged, `GET /tasks` in creation order, `TaskStore` with lock and `get_task_store` dependency, `task_created` logged with `task_id` only. ✔

## Mutation check (report only)

9 of 14 mutants of the changed code were caught by the acceptance tests (64 %; spec 152, report only).

Survived (a test that names the criterion would fail if it checked this):
- `src/taskboard44_api/tasks/models.py:25 return value → None`
- `src/taskboard44_api/tasks/models.py:17 1 → 2`
- `src/taskboard44_api/tasks/models.py:17 200 → 201`
- `src/taskboard44_api/tasks/models.py:17 True → False`
- `src/taskboard44_api/tasks/store.py:31 return value → None`
