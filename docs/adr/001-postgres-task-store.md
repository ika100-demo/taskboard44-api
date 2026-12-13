# ADR-001: Postgres task store

**Status:** Proposed (2026-12-13)

## Context

<!-- why a decision is needed: the forces and constraints -->

## Decision

Tasks are stored in Postgres via psycopg 3 and psycopg_pool; schema created by the service itself

## Consequences

<!-- what becomes easier or harder, what a later change must keep -->
