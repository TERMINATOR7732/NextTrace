"""Schemas for Platform Administration overview, organizations, users, and support grants."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import AccountStatus, AccountType, MembershipStatus, OrganizationStatus


class AdminOverviewResponse(BaseModel):
    """Real aggregate counts and operational posture for Platform Admins."""

    organization_count: int
    user_count: int
    active_membership_count: int
    active_support_grant_count: int
    database_status: Literal["ok", "not_configured", "unavailable"]
    storage_status: Literal["ok", "not_configured", "unavailable"]


class AdminOrganizationRead(BaseModel):
    """Organization summary visible to Platform Admins."""

    id: uuid.UUID
    name: str
    slug: str
    status: OrganizationStatus
    active_member_count: int
    active_grant_count: int
    created_at: datetime
    updated_at: datetime


class AdminOrganizationListResponse(BaseModel):
    items: list[AdminOrganizationRead]
    total: int


class AdminUserMembershipSummary(BaseModel):
    """Organization-scoped membership summary (kept distinct from global roles)."""

    organization_id: uuid.UUID
    organization_name: str
    organization_slug: str
    role_key: str
    status: MembershipStatus


class AdminUserRead(BaseModel):
    """Sanitized user identity record (never includes password hashes or session tokens)."""

    id: uuid.UUID
    email: str
    display_name: str
    account_type: AccountType
    status: AccountStatus
    global_roles: list[str]
    memberships: list[AdminUserMembershipSummary]
    created_at: datetime


class AdminUserListResponse(BaseModel):
    items: list[AdminUserRead]
    total: int


class AdminSupportGrantRead(BaseModel):
    """Internal support access grant record with lifecycle status."""

    id: uuid.UUID
    organization_id: uuid.UUID
    organization_name: str
    organization_slug: str
    internal_user_id: uuid.UUID
    internal_user_email: str
    internal_user_display_name: str
    granted_by_user_id: uuid.UUID
    granted_by_display_name: str
    reason: str
    expires_at: datetime
    revoked_at: datetime | None
    created_at: datetime
    status: Literal["active", "expired", "revoked"]


class AdminSupportGrantListResponse(BaseModel):
    items: list[AdminSupportGrantRead]
    total: int


class AdminOrganizationCreateRequest(BaseModel):
    """Payload for Platform Admin creation of a new customer organization."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=2, max_length=120)
    slug: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class AdminSupportGrantCreateRequest(BaseModel):
    """Payload for Platform Admin creation of a time-bounded internal support grant."""

    model_config = ConfigDict(extra="forbid")

    organization_id: uuid.UUID
    internal_user_id: uuid.UUID
    reason: str = Field(..., min_length=5, max_length=500)
    duration_days: int = Field(default=14, ge=1, le=90)
