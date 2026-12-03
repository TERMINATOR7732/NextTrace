"""Tests for foundational health, readiness, error envelope, and header behaviors."""

import pytest
from app.core.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient


def test_health_endpoint_returns_ok_and_no_sensitive_data(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "NextTrace"}
    assert "X-Correlation-ID" in response.headers
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"


def test_correlation_id_header_is_preserved_when_valid(client: TestClient) -> None:
    response = client.get(
        "/api/v1/health",
        headers={"X-Correlation-ID": "req-trace-12345678"},
    )
    assert response.status_code == 200
    assert response.headers["X-Correlation-ID"] == "req-trace-12345678"


def test_ready_endpoint_returns_503_when_database_unconfigured(client: TestClient) -> None:
    response = client.get("/api/v1/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "service": "NextTrace",
        "dependencies": {"database": {"status": "not_configured"}},
    }


def test_ready_endpoint_returns_200_when_database_is_healthy(
    monkeypatch: pytest.MonkeyPatch,
    test_settings: Settings,
) -> None:
    monkeypatch.setattr(
        "app.services.health_service.check_database_connection",
        lambda _s: (True, "ok"),
    )

    app = create_app(settings_override=test_settings)
    from app.api.dependencies import get_app_settings

    app.dependency_overrides[get_app_settings] = lambda: test_settings
    with TestClient(app) as local_client:
        response = local_client.get("/api/v1/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "service": "NextTrace",
        "dependencies": {"database": {"status": "ok"}},
    }


def test_ready_endpoint_returns_503_when_database_unavailable(
    monkeypatch: pytest.MonkeyPatch,
    test_settings: Settings,
) -> None:
    monkeypatch.setattr(
        "app.services.health_service.check_database_connection",
        lambda _s: (False, "unavailable"),
    )

    app = create_app(settings_override=test_settings)
    from app.api.dependencies import get_app_settings

    app.dependency_overrides[get_app_settings] = lambda: test_settings
    with TestClient(app) as local_client:
        response = local_client.get("/api/v1/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "service": "NextTrace",
        "dependencies": {"database": {"status": "unavailable"}},
    }


def test_not_found_uses_consistent_error_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/nonexistent")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "HTTP_404"
    assert body["error"]["correlation_id"] is not None
