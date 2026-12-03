# Local Development Infrastructure

`docker-compose.dev.yml` provides a disposable local PostgreSQL 16 instance for backend and migration development.

## Security Properties

- Development-only configuration; not suitable for production.
- Credentials are read from environment variables (`POSTGRES_PASSWORD` is required without a hardcoded default).
- Bound exclusively to `127.0.0.1:5432`.
- Non-privileged container (`no-new-privileges:true`) with no Docker socket mount.
- Frontend (`apps/web`) does **not** require Docker to run locally.

## Common Commands

Start local PostgreSQL:

```bash
POSTGRES_USER=nexttrace POSTGRES_PASSWORD=change-me-local POSTGRES_DB=nexttrace_dev \
  docker compose -f infrastructure/docker/docker-compose.dev.yml up -d
```

Stop without deleting data:

```bash
docker compose -f infrastructure/docker/docker-compose.dev.yml down
```

Reset disposable database volume completely (destructive to local dev data):

```bash
docker compose -f infrastructure/docker/docker-compose.dev.yml down -v
```
