"""Customer-facing organization-scoped support ticket endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_app_settings, get_db, require_csrf_for_session
from app.authorization.constants import PermissionMatchMode
from app.core.config import Settings
from app.core.domain_errors import NotFoundError
from app.models.enums import TicketStatus
from app.schemas.ticket import (
    CustomerTicketDetail,
    CustomerTicketListResponse,
    TicketCreateRequest,
)
from app.security.rate_limit import enforce_authenticated_rate_limit
from app.services.ticket import (
    create_customer_ticket,
    get_customer_ticket_detail,
    list_customer_tickets,
)
from app.tenancy.dependencies import require_tenant_permission
from app.tenancy.models import TenantContext

router = APIRouter(
    prefix="/organizations/{organization_id}/tickets",
    tags=["Customer Tickets"],
)


@router.post(
    "",
    response_model=CustomerTicketDetail,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf_for_session)],
    summary="Create a new customer support ticket within the organization",
)
def create_ticket(
    payload: TicketCreateRequest,
    request: Request,
    response: Response,
    tenant_context: TenantContext = Depends(require_tenant_permission("customer.tickets.create")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> CustomerTicketDetail:
    """Create a support ticket scoped strictly to the verified organization context."""
    enforce_authenticated_rate_limit(
        request,
        db,
        settings,
        route_group="ticket_create",
        user_id=tenant_context.actor_user_id,
        organization_id=tenant_context.organization_id,
        limit=settings.rate_limit_ticket_create_requests,
        window_seconds=settings.rate_limit_ticket_create_window_seconds,
    )
    response.headers["Cache-Control"] = "no-store"
    return create_customer_ticket(
        db,
        tenant_context=tenant_context,
        payload=payload,
    )


@router.get(
    "",
    response_model=CustomerTicketListResponse,
    status_code=status.HTTP_200_OK,
    summary="List customer support tickets within the organization",
)
def list_tickets(
    response: Response,
    status_filter: TicketStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    tenant_context: TenantContext = Depends(
        require_tenant_permission(
            "customer.tickets.read",
            "support.tickets.read",
            match=PermissionMatchMode.ANY,
        )
    ),
    db: Session = Depends(get_db),
) -> CustomerTicketListResponse:
    """List paginated customer-visible tickets for the verified organization."""
    response.headers["Cache-Control"] = "no-store"
    return list_customer_tickets(
        db,
        tenant_context=tenant_context,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{ticket_id}",
    response_model=CustomerTicketDetail,
    status_code=status.HTTP_200_OK,
    summary="Get customer-safe details for a single support ticket",
)
def get_ticket(
    ticket_id: uuid.UUID,
    response: Response,
    tenant_context: TenantContext = Depends(
        require_tenant_permission(
            "customer.tickets.read",
            "support.tickets.read",
            match=PermissionMatchMode.ANY,
        )
    ),
    db: Session = Depends(get_db),
) -> CustomerTicketDetail:
    """Fetch a single customer ticket within the verified organization."""
    response.headers["Cache-Control"] = "no-store"
    try:
        return get_customer_ticket_detail(
            db,
            tenant_context=tenant_context,
            ticket_id=ticket_id,
        )
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found.",
        ) from exc
