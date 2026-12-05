"""Foundational health and readiness endpoints."""

from fastapi import APIRouter, Depends, Response, status
from fastapi.responses import JSONResponse

from app.api.dependencies import get_app_settings
from app.core.config import Settings
from app.schemas.health import HealthResponse, ReadinessResponse
from app.services.health_service import get_health_status, get_readiness_status

router = APIRouter(tags=["System"])


@router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Process liveness check",
)
def health_check(
    response: Response,
    settings: Settings = Depends(get_app_settings),
) -> HealthResponse:
    """Confirm that the FastAPI process is running without exposing sensitive state."""
    response.headers["Cache-Control"] = "no-store"
    return get_health_status(settings)


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={
        status.HTTP_200_OK: {"model": ReadinessResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse},
    },
    summary="Dependency readiness check",
)
def readiness_check(
    response: Response,
    settings: Settings = Depends(get_app_settings),
) -> ReadinessResponse | JSONResponse:
    """Verify PostgreSQL connectivity and critical dependency readiness."""
    response.headers["Cache-Control"] = "no-store"
    is_ready, payload = get_readiness_status(settings)
    if not is_ready:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
            headers={"Cache-Control": "no-store"},
        )
    return payload
