# ADR-0001: Error Response Correlation Headers and App-Scoped Settings Resolution

## Status
Accepted (2026-12-07)

## Context
During the backend API contract audit:
1. Unhandled server exceptions (`500`) returned `ApiErrorResponse` with `correlation_id` in JSON, but omitted the `X-Correlation-ID` HTTP response header because Starlette's `ServerErrorMiddleware` sits outside `RequestContextMiddleware`.
2. `get_app_settings()` returned the global `get_settings()` singleton instead of reading `request.app.state.settings`, causing `create_app(settings_override=...)` overrides to be ignored inside route dependencies such as `GET /api/v1/ready`.

## Decision
1. `_error_response()` in `apps/api/app/core/exceptions.py` now explicitly includes `X-Correlation-ID` in response headers whenever a correlation ID is bound.
2. `create_app()` stores `settings` on `application.state.settings`, and `get_app_settings(request: Request)` reads `request.app.state.settings` with fallback to `get_settings()`.

## Consequences
- Every 4xx and 5xx response includes `X-Correlation-ID` in both headers and JSON body.
- Isolated `create_app(settings_override=...)` test instances reliably use their overridden configuration across all route handlers.
