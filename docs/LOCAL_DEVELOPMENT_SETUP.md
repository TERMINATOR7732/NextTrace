# NextTrace Local Development Setup

NextTrace uses **PostgreSQL 16** with Row-Level Security (`FORCE ROW LEVEL SECURITY`) enforced via a non-superuser application role (`nexttrace_app`). SQLite is used only for isolated unit tests and is never substituted for local development.

## 1. Prerequisites
- Python 3.12+ (`apps/api/.venv` configured)
- Node.js 20+ (`apps/web/node_modules` installed)
- PostgreSQL 16 (local installation, portable binaries, or Docker)

## 2. Database Initialization
1. Start PostgreSQL 16 on `127.0.0.1:5432`.
2. Create an owner role (for migrations) and a non-superuser application role (`NOBYPASSRLS`):
   ```sql
   CREATE ROLE nexttrace_owner WITH LOGIN SUPERUSER PASSWORD '<owner-password>';
   CREATE ROLE nexttrace_app WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD '<app-password>';
   CREATE DATABASE nexttrace OWNER nexttrace_owner;
   ```
3. Grant schema and table privileges to `nexttrace_app`:
   ```sql
   GRANT ALL PRIVILEGES ON DATABASE nexttrace TO nexttrace_app;
   GRANT USAGE, CREATE ON SCHEMA public TO nexttrace_app;
   ALTER DEFAULT PRIVILEGES FOR ROLE nexttrace_owner IN SCHEMA public
     GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO nexttrace_app;
   ALTER DEFAULT PRIVILEGES FOR ROLE nexttrace_owner IN SCHEMA public
     GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO nexttrace_app;
   ```

## 3. Environment Configuration (`apps/api/.env`, git-ignored)
Create `apps/api/.env` (never commit `.env` files):
```env
APP_ENV=development
DATABASE_URL=postgresql+psycopg://nexttrace_app:<app-password>@127.0.0.1:5432/nexttrace
CORS_ORIGINS=http://127.0.0.1:5173,http://localhost:5173
SESSION_COOKIE_SECURE=false
AUTH_CSRF_SECRET=<random-32-byte-secret>
LOG_LEVEL=INFO
```

## 4. Run Alembic Migrations
```powershell
Set-Location apps/api
$env:DATABASE_URL="postgresql+psycopg://nexttrace_owner:<owner-password>@127.0.0.1:5432/nexttrace"
.\.venv\Scripts\alembic.exe upgrade head
Remove-Item Env:\DATABASE_URL
```

## 5. Provision Platform Admin & Demo Data
See [ADMIN_BOOTSTRAP.md](ADMIN_BOOTSTRAP.md) and [DEMO_ACCOUNTS.md](DEMO_ACCOUNTS.md).

## 6. Start Backend & Frontend
- **Backend:** `Set-Location apps/api; .\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000`
- **Frontend:** `Set-Location apps/web; npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort`
- **Verify:**
  - `GET http://127.0.0.1:8000/api/v1/health` → `200 OK`
  - `GET http://127.0.0.1:8000/api/v1/ready` → `200 OK` (`database: ok`)
  - Open `http://127.0.0.1:5173`
