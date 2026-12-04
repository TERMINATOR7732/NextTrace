"""Shared Pydantic response and domain boundary schemas."""

from app.schemas.auth import (
    AuthenticatedUserResponse,
    CsrfTokenResponse,
    LoginRequest,
    LogoutResponse,
    SupportOrganizationSummary,
    UserOrganizationSummary,
)
from app.schemas.authorization import (
    GlobalRoleAssignmentInput,
    PermissionRead,
    RoleRead,
    UserGlobalRoleRead,
)
from app.schemas.common import ApiErrorDetail, ApiErrorResponse
from app.schemas.health import DependencyStatus, HealthResponse, ReadinessResponse
from app.schemas.identity import UserCreateInput, UserRead
from app.schemas.internal_ticket import (
    InternalAssigneeSummary,
    InternalTicketActivityListResponse,
    InternalTicketActivityRead,
    InternalTicketAssignmentRequest,
    InternalTicketDetail,
    InternalTicketListResponse,
    InternalTicketMessageCreateRequest,
    InternalTicketMessageRead,
    InternalTicketPriorityRequest,
    InternalTicketStatusRequest,
    InternalTicketSummary,
    InternalWorkbenchSummaryResponse,
)
from app.schemas.membership import MembershipCreateInput, MembershipRead
from app.schemas.organization import OrganizationCreateInput, OrganizationRead
from app.schemas.ticket import (
    CustomerTicketDetail,
    CustomerTicketListResponse,
    CustomerTicketReplyRead,
    CustomerTicketSummary,
    TicketCreateRequest,
)

__all__ = [
    "ApiErrorDetail",
    "ApiErrorResponse",
    "AuthenticatedUserResponse",
    "CsrfTokenResponse",
    "CustomerTicketDetail",
    "CustomerTicketListResponse",
    "CustomerTicketReplyRead",
    "CustomerTicketSummary",
    "DependencyStatus",
    "GlobalRoleAssignmentInput",
    "HealthResponse",
    "InternalAssigneeSummary",
    "InternalTicketActivityListResponse",
    "InternalTicketActivityRead",
    "InternalTicketAssignmentRequest",
    "InternalTicketDetail",
    "InternalTicketListResponse",
    "InternalTicketMessageCreateRequest",
    "InternalTicketMessageRead",
    "InternalTicketPriorityRequest",
    "InternalTicketStatusRequest",
    "InternalTicketSummary",
    "InternalWorkbenchSummaryResponse",
    "LoginRequest",
    "LogoutResponse",
    "MembershipCreateInput",
    "MembershipRead",
    "OrganizationCreateInput",
    "OrganizationRead",
    "PermissionRead",
    "ReadinessResponse",
    "RoleRead",
    "SupportOrganizationSummary",
    "TicketCreateRequest",
    "UserCreateInput",
    "UserGlobalRoleRead",
    "UserOrganizationSummary",
    "UserRead",
]
