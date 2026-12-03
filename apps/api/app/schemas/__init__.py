"""Shared Pydantic response and domain boundary schemas."""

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

__all__ = [
    "ApiErrorDetail",
    "ApiErrorResponse",
    "DependencyStatus",
    "GlobalRoleAssignmentInput",
    "HealthResponse",
    "MembershipCreateInput",
    "MembershipRead",
    "OrganizationCreateInput",
    "OrganizationRead",
    "PermissionRead",
    "ReadinessResponse",
    "RoleRead",
    "UserCreateInput",
    "UserGlobalRoleRead",
    "UserRead",
]
