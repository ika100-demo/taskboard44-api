# Project notes

- Tests need Docker (testcontainers starts `postgres:17-alpine`) or a Postgres named by `TEST_DATABASE_URL`. Without either, the Postgres acceptance tests fail on purpose.
- The in-memory `TaskStore` is a test double only; production uses `PostgresTaskStore`.
- The service creates its `tasks` table itself (`CREATE TABLE IF NOT EXISTS`); there is no migration tool.
