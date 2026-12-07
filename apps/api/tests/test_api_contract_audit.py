"""Regression tests for API contract, error envelopes, health/readiness, and CSRF."""

import uuid

from app.core.config import Settings
from app.main import create_app
from app.schemas.auth import LoginRequest
from fastapi import APIRouter
from fastapi.testclient import TestClient


def test_health_and_readiness_headers_and_no_secret_disclosure() -> None:
    """Verify /health and /ready return valid JSON, no-store, correlation ID, and no secrets."""
    secret_url = "postgresql+psycopg://secret_user:super_secret_pw@127.0.0.1:59999/nexttrace"
    settings = Settings(app_env="development", database_url=secret_url)
    app = create_app(settings_override=settings)
    client = TestClient(app)

    health_res = client.get("/api/v1/health", headers={"X-Correlation-ID": "audit-corr-1"})
    assert health_res.status_code == 200
    assert health_res.headers.get("Cache-Control") == "no-store"
    assert health_res.headers.get("X-Correlation-ID") == "audit-corr-1"
    assert health_res.json() == {"status": "ok", "service": "NextTrace"}

    ready_res = client.get("/api/v1/ready")
    assert ready_res.status_code == 503
    assert ready_res.headers.get("Cache-Control") == "no-store"
    assert uuid.UUID(ready_res.headers["X-Correlation-ID"])
    body = ready_res.json()
    assert body == {
        "status": "not_ready",
        "service": "NextTrace",
        "dependencies": {"database": {"status": "unavailable"}},
    }
    assert "super_secret_pw" not in ready_res.text
    assert "secret_user" not in ready_res.text


def test_unhandled_exception_and_validation_error_envelopes() -> None:
    """Verify 500 and 422 handlers return sanitized ApiErrorResponse envelopes."""
    settings = Settings(app_env="development", database_url=None)
    app = create_app(settings_override=settings)

    probe_router = APIRouter()

    @probe_router.get("/api/v1/_audit_boom")
    def _boom() -> dict[str, str]:
        raise RuntimeError("sensitive internal db connection string")

    @probe_router.post("/api/v1/_audit_val")
    def _val(payload: LoginRequest) -> dict[str, str]:
        return {"email": payload.email}

    app.include_router(probe_router)
    client = TestClient(app, raise_server_exceptions=False)

    err_res = client.get("/api/v1/_audit_boom", headers={"X-Correlation-ID": "boom-corr-9"})
    assert err_res.status_code == 500
    assert err_res.headers.get("X-Correlation-ID") == "boom-corr-9"
    assert err_res.json() == {
        "error": {
            "code": "INTERNAL_SERVER_ERROR",
            "message": "An unexpected internal error occurred",
            "correlation_id": "boom-corr-9",
        }
    }
    assert "sensitive internal" not in err_res.text

    val_res = client.post("/api/v1/_audit_val", json={"email": "not-an-email"})
    assert val_res.status_code == 422
    val_json = val_res.json()
    assert val_json["error"]["code"] == "VALIDATION_ERROR"
    assert val_json["error"]["message"] == "Request validation failed"
    assert val_json["error"]["correlation_id"]
