"""Shared Pydantic response and domain boundary schemas."""

from app.schemas.auth import (
    AuthenticatedUserResponse,
    CsrfTokenResponse,
    LoginRequest,
    LogoutResponse,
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
from app.schemas.membership import MembershipCreateInput, MembershipRead
from app.schemas.organization import OrganizationCreateInput, OrganizationRead
from app.schemas.ticket import (
    CustomerTicketDetail,
    CustomerTicketListResponse,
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
    "CustomerTicketSummary",
    "DependencyStatus",
    "GlobalRoleAssignmentInput",
    "HealthResponse",
    "LoginRequest",
    "LogoutResponse",
    "MembershipCreateInput",
    "MembershipRead",
    "OrganizationCreateInput",
    "OrganizationRead",
    "PermissionRead",
    "ReadinessResponse",
    "RoleRead",
    "TicketCreateRequest",
    "UserCreateInput",
    "UserGlobalRoleRead",
    "UserOrganizationSummary",
    "UserRead",
]
