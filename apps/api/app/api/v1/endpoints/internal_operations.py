"""Internal Platform Admin operational diagnostics endpoint (M14)."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_app_settings, get_db
from app.authorization.dependencies import require_global_role
from app.authorization.models import AuthorizationSubject
from app.core.config import Settings
from app.models.enums import RoleKey
from app.schemas.health import OperationalHealthResponse
from app.services.operations_health import get_operational_health

router = APIRouter(
    prefix="/internal/operations",
    tags=["Internal Operations"],
)


@router.get(
    "/health",
    response_model=OperationalHealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Platform Admin operational health and worker heartbeat diagnostics",
)
def get_internal_operations_health(
    response: Response,
    _subject: AuthorizationSubject = Depends(require_global_role(RoleKey.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> OperationalHealthResponse:
    """Expose safe internal operational diagnostics exclusively to Platform Admins."""
    response.headers["Cache-Control"] = "no-store"
    return get_operational_health(db, settings=settings)
