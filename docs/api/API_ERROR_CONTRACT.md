# API Error Contract

## Standard Error Envelope

All FastAPI HTTP exceptions (`StarletteHTTPException`), validation errors (`RequestValidationError`), and unhandled server exceptions (`Exception`) are normalized by `apps/api/app/core/exceptions.py` into `ApiErrorResponse`:

```json
{
  "error": {
    "code": "HTTP_404",
    "message": "Ticket not found",
    "correlation_id": "5c91ca05-d638-43cd-8ed1-9a050515fa0c"
  }
}
```

## Status Code Mapping

| Status | `error.code` | Cause |
| --- | --- | --- |
| `401` | `HTTP_401` | Missing, expired, or revoked session cookie / agent token / invalid credentials |
| `403` | `HTTP_403` | Missing RBAC permission, CSRF token mismatch, or unauthorized tenant/resource scope |
| `404` | `HTTP_404` | Resource missing or outside caller's tenant/grant scope |
| `409` | `HTTP_409` | Invalid workflow state transition, duplicate conflict, or job already claimed |
| `422` | `VALIDATION_ERROR` / `HTTP_422` | Request schema or path UUID validation failure |
| `429` | `HTTP_429` | Login throttling active (`Retry-After` header included) |
| `500` | `INTERNAL_SERVER_ERROR` | Unhandled server exception (sanitized; stack trace logged server-side only) |
| `503` | N/A (`ReadinessResponse`) | Dependency readiness failure on `GET /api/v1/ready` |

## Audit Findings & Fixes

- **Correlation ID on `500` responses**: Previously, unhandled exceptions caught by Starlette's `ServerErrorMiddleware` bypassed `RequestContextMiddleware` header injection on the response. `_error_response()` in `apps/api/app/core/exceptions.py` now explicitly attaches `X-Correlation-ID` to every error response header.
- **Settings override propagation**: `get_app_settings(request: Request)` in `apps/api/app/api/dependencies.py` now reads `request.app.state.settings` set in `create_app(settings_override=...)`.
- **Frontend `apiClient.ts` contract**: Handles JSON, HTTP `204` / empty bodies, non-JSON proxy errors, malformed JSON, network failures, `AbortSignal`, `401`/`403`/`404`/`409`/`422`/`429` (`Retry-After`), and `500`/`503`, surfacing `ApiError` with `status`, `code`, `correlationId`, and `retryAfterSeconds`.
