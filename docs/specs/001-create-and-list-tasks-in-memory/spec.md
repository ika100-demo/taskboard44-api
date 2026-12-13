---
spec_id: 001-create-and-list-tasks-in-memory
title: Create and list tasks in memory
status: done
priority: P1
shape: service-python
---

# 001 — Create and list tasks in memory

## Problem

The Task API so far offers only health and metrics; a client cannot record a single task. Users of a task board need, as the first step, to write down what they have to do and, where it matters, by when, and to see everything they have written down. Keeping the tasks in memory gives clients a working API now, before any decision about durable storage.

## Stories

As a task board user, I want to create a task with a title and an optional due date, so that I can write down what I have to do.

As a task board user, I want to list all tasks, so that I can see everything I have written down.

## Acceptance criteria

- **AC-001.1** Given the service is running, when a client sends `POST /tasks` with `{"title": "Buy milk", "due_date": "2027-01-31"}`, then the response is 201 with a JSON body holding a non-empty string `id`, `title` "Buy milk" and `due_date` "2027-01-31". (smoke)
- **AC-001.2** Given the service is running, when a client sends `POST /tasks` with only `{"title": "Call Bob"}`, then the response is 201 and the body's `due_date` is `null`.
- **AC-001.3** Given the service is running, when a client sends `POST /tasks` whose `title` is missing, empty, only whitespace or longer than 200 characters, then the response is 422 naming the field `title`, and a following `GET /tasks` does not contain such a task.
- **AC-001.4** Given the service is running, when a client sends `POST /tasks` with a `due_date` that is not a calendar date in the form `YYYY-MM-DD` (for example "31.01.2027" or "2027-02-30"), then the response is 422 naming the field `due_date`, and no task is created.
- **AC-001.5** Given three tasks were created one after another, when a client sends `GET /tasks`, then the response is 200 with a JSON array of the three tasks in creation order, each with `id`, `title` and `due_date` exactly as returned at creation. (smoke)
- ~~**AC-001.6**~~ superseded by AC-002.3 on 2026-12-13: Given no task has been created since the service started, when a client sends `GET /tasks`, then the response is 200 with an empty JSON array `[]`.
- **AC-001.7** Given two tasks are created with the same title, when a client lists the tasks, then both appear, each with a different `id`.

## Non-goals

- Durable storage: tasks are lost when the service restarts, and each running instance keeps its own tasks.
- Reading, updating, completing or deleting a single task.
- Filtering, sorting options, paging of the list.
- Users, authentication and per-user task lists.
- A web front end.

## Assumptions

- **A1** The resource lives at `/tasks`, with JSON fields `id`, `title`, `due_date` (other option: another path or camelCase names; affects AC-001.1, AC-001.2, AC-001.5).
- **A2** `due_date` is a calendar date `YYYY-MM-DD` without time or time zone; dates in the past are accepted (other option: a full timestamp, or rejecting past dates; affects AC-001.1, AC-001.4).
- **A3** A title is 1 to 200 characters after trimming leading and trailing whitespace, and is stored trimmed (other option: a different limit, or stored as sent; affects AC-001.3).
- **A4** `id` is a server-generated opaque string; clients cannot choose it (other option: sequential integers; affects AC-001.1, AC-001.7).
- **A5** The list returns all tasks in creation order without paging, since an in-memory list stays small (other option: paging with a limit; affects AC-001.5).
- **A6** Validation errors use the service's standard 422 error body, which names the failing field (other option: a 400 with a custom body; affects AC-001.3, AC-001.4).
- **A7** Duplicate titles are allowed (other option: 409 on a duplicate; affects AC-001.7).

## Notes for the architect

- Run a single replica while storage is in memory, or several instances will show different lists.

## Open questions

None.

<!-- Priority levels (spec 196) for the product-manager's PRIORITY line: P0 an outage, data loss, a security problem, or something that blocks all other work; P1 a normal bug or feature; the fallback when nothing signals urgency; P2 cosmetic, a convenience, or something with an easy workaround. A reason is "P<n>: <phrase>", one of: P0: outage, data loss, security problem, blocks all other work; P1: normal bug or feature; P2: cosmetic, convenience, easy workaround. -->

## Changelog

- 2026-12-13 created
- 2026-12-13 priority P1 proposed: P1: normal bug or feature
- 2026-12-13 approved
- 2026-12-13 building
- 2026-12-13 done
- 2026-12-13 AC-001.6 superseded by AC-002.3
