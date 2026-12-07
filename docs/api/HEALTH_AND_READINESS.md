# Health and Readiness Verification

## Overview

NextTrace exposes two unauthenticated operational probe endpoints under `/api/v1`:

- `GET /api/v1/health`: Process liveness probe. Must not depend on PostgreSQL or external dependencies.
- `GET /api/v1/ready`: Dependency readiness probe. Executes `SELECT 1` against PostgreSQL when `DATABASE_URL` is configured.

## Verified HTTP Behavior (Direct FastAPI & Vite Dev Proxy)

Tested directly against FastAPI (`http://127.0.0.1:8000`) and through the Vite dev proxy (`http://127.0.0.1:5173`):

### `GET /api/v1/health`

- **Status**: `200 OK`
- **Headers**: `content-type: application/json`, `cache-control: no-store`, `x-correlation-id: <uuid>`, `x-content-type-options: nosniff`, `x-frame-options: DENY`, `referrer-policy: strict-origin-when-cross-origin`
- **Body**:
  ```json
  {"status":"ok","service":"NextTrace"}
  ```

### `GET /api/v1/ready` (PostgreSQL Not Configured)

- **Status**: `503 Service Unavailable`
- **Headers**: `content-type: application/json`, `cache-control: no-store`, `x-correlation-id: <uuid>`
- **Body**:
  ```json
  {"status":"not_ready","service":"NextTrace","dependencies":{"database":{"status":"not_configured"}}}
  ```

### `GET /api/v1/ready` (PostgreSQL Configured but Unreachable)

Verified in `tests/test_api_contract_audit.py::test_health_and_readiness_headers_and_no_secret_disclosure`:

- **Status**: `503 Service Unavailable`
- **Body**:
  ```json
  {"status":"not_ready","service":"NextTrace","dependencies":{"database":{"status":"unavailable"}}}
  ```
- **Security**: Database credentials, hostnames, and raw `SQLAlchemyError` exception messages are never included in the response body.

## Root Cause of Historical `"Unexpected end of JSON input"`

When the Vite development server ran without the FastAPI process listening on `127.0.0.1:8000`, Vite's `/api` proxy returned an HTTP `500` with an empty body (`ECONNREFUSED`). The frontend `probeEndpoint()` in `apps/web/src/lib/apiClient.ts` now reads the response as text first, handles empty and non-JSON payloads cleanly, and preserves `X-Correlation-ID` and HTTP status codes.

## Environment Limitation

- Live PostgreSQL `200 OK` readiness (`{"dependencies":{"database":{"status":"ok"}}}`) was not exercised locally because PostgreSQL is not installed in this environment (`TEST_DATABASE_URL` unset; live DB tests in `tests/test_database.py` skipped).
