"""Foundation liveness and readiness checks."""

from typing import Literal

from app.core.config import Settings
from app.database.session import check_database_connection
from app.schemas.health import (
    DependencyStatus,
    HealthResponse,
    ReadinessDependencies,
    ReadinessResponse,
)


def get_health_status(settings: Settings) -> HealthResponse:
    """Return process liveness without inspecting external dependencies."""
    return HealthResponse(status="ok", service=settings.app_name)


def get_readiness_status(settings: Settings) -> tuple[bool, ReadinessResponse]:
    """Validate critical dependencies and return (is_ready, ReadinessResponse)."""
    db_ok, db_state = check_database_connection(settings)
    normalized_state: Literal["ok", "not_configured", "unavailable"] = (
        "ok"
        if db_state == "ok"
        else ("not_configured" if db_state == "not_configured" else "unavailable")
    )

    response = ReadinessResponse(
        status="ready" if db_ok else "not_ready",
        service=settings.app_name,
        dependencies=ReadinessDependencies(
            database=DependencyStatus(status=normalized_state),
        ),
    )
    return db_ok, response
