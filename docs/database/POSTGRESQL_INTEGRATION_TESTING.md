# PostgreSQL 16 Integration Testing Guide (M13)

## Architecture

NextTrace runs two complementary backend test tiers:
- **Unit & SQLite tests (`pytest -m "not integration"`)**: Fast isolated tests with zero external DB requirement on developer machines.
- **PostgreSQL 16 integration tests (`pytest -m integration`)**: Executed in CI (`postgres-integration` job) and optionally locally against a real PostgreSQL 16 instance.

## Role Separation

To prove Row-Level Security (`FORCE ROW LEVEL SECURITY`) works without superuser or table-owner bypasses:
- **`nexttrace_owner`** (`TEST_ADMIN_DATABASE_URL`): Non-superuser schema owner that runs `alembic upgrade head` / `downgrade` and test `TRUNCATE` cleanup.
- **`nexttrace_app`** (`TEST_DATABASE_URL`): Non-superuser, **non-owner**, `NOBYPASSRLS` application role with `SELECT, INSERT, UPDATE, DELETE` on tables and `USAGE, SELECT` on sequences in `public`.

## Running Locally (Optional PostgreSQL 16)

```bash
export TEST_ADMIN_DATABASE_URL="postgresql+psycopg://nexttrace_owner:<pass>@127.0.0.1:5432/nexttrace_test"
export TEST_DATABASE_URL="postgresql+psycopg://nexttrace_app:<pass>@127.0.0.1:5432/nexttrace_test"
export REQUIRE_POSTGRES_INTEGRATION=1
cd apps/api
python -m pytest -v -m integration
```

Without `TEST_DATABASE_URL` (and with `REQUIRE_POSTGRES_INTEGRATION` unset), `integration` tests skip cleanly so developer workstations without local PostgreSQL can still run `pytest -q`. In CI (`REQUIRE_POSTGRES_INTEGRATION=1`), missing `TEST_DATABASE_URL` causes an explicit failure.
