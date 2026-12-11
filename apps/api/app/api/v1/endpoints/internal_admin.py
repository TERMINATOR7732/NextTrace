"""Platform Admin endpoints for organizations, users, and internal support grants."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_app_settings, get_db, require_csrf_for_session
from app.authorization.dependencies import require_global_role
from app.authorization.models import AuthorizationSubject
from app.core.config import Settings
from app.core.domain_errors import (
    ConflictError,
    DomainValidationError,
    NotFoundError,
    RoleScopeViolationError,
)
from app.database.session import check_database_connection
from app.models.enums import AccountType, MembershipStatus, OrganizationStatus, RoleKey
from app.models.membership import OrganizationMembership
from app.models.mixins import utc_now
from app.models.organization import Organization
from app.models.role import Role, UserGlobalRole
from app.models.support_grant import OrganizationSupportGrant
from app.models.user import User
from app.repositories.organization import OrganizationRepository
from app.schemas.admin import (
    AdminOrganizationCreateRequest,
    AdminOrganizationListResponse,
    AdminOrganizationRead,
    AdminOverviewResponse,
    AdminSupportGrantCreateRequest,
    AdminSupportGrantListResponse,
    AdminSupportGrantRead,
    AdminUserListResponse,
    AdminUserMembershipSummary,
    AdminUserRead,
)
from app.services.support_access import (
    grant_internal_support_access,
    revoke_internal_support_access,
)
from app.storage.factory import get_storage_provider
from app.tenancy.context import set_postgres_tenant_context

router = APIRouter(
    prefix="/internal/admin",
    tags=["Platform Administration"],
)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _grant_status(
    grant: OrganizationSupportGrant, now: datetime
) -> Literal["active", "expired", "revoked"]:
    if grant.revoked_at is not None:
        return "revoked"
    if _ensure_utc(grant.expires_at) <= now:
        return "expired"
    return "active"


def _collect_org_scoped_counts(
    db: Session,
    *,
    orgs: list[Organization],
    actor_user_id: uuid.UUID,
    now: datetime,
) -> tuple[dict[uuid.UUID, int], dict[uuid.UUID, int]]:
    """Query RLS-protected membership and grant counts per organization safely."""
    member_counts: dict[uuid.UUID, int] = {}
    grant_counts: dict[uuid.UUID, int] = {}
    for org in orgs:
        set_postgres_tenant_context(db, organization_id=org.id, actor_user_id=actor_user_id)
        member_counts[org.id] = int(
            db.scalar(
                select(func.count(OrganizationMembership.id)).where(
                    OrganizationMembership.organization_id == org.id,
                    OrganizationMembership.status == MembershipStatus.ACTIVE.value,
                )
            )
            or 0
        )
        grant_counts[org.id] = int(
            db.scalar(
                select(func.count(OrganizationSupportGrant.id)).where(
                    OrganizationSupportGrant.organization_id == org.id,
                    OrganizationSupportGrant.revoked_at.is_(None),
                    OrganizationSupportGrant.expires_at > now,
                )
            )
            or 0
        )
    return member_counts, grant_counts


@router.get(
    "/summary",
    response_model=AdminOverviewResponse,
    status_code=status.HTTP_200_OK,
    summary="Platform Admin aggregate counts and dependency health",
)
def get_admin_overview(
    response: Response,
    subject: AuthorizationSubject = Depends(require_global_role(RoleKey.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AdminOverviewResponse:
    response.headers["Cache-Control"] = "no-store"
    now = datetime.now(UTC)
    orgs = list(db.scalars(select(Organization)).all())
    user_count = int(db.scalar(select(func.count(User.id))) or 0)
    member_counts, grant_counts = _collect_org_scoped_counts(
        db, orgs=orgs, actor_user_id=subject.user_id, now=now
    )

    _, db_state = check_database_connection(settings)
    db_status: Literal["ok", "not_configured", "unavailable"] = (
        "ok"
        if db_state == "ok"
        else ("not_configured" if db_state == "not_configured" else "unavailable")
    )
    _, raw_storage = get_storage_provider(settings).check_availability()
    storage_status: Literal["ok", "not_configured", "unavailable"] = (
        "ok"
        if raw_storage == "ok"
        else ("not_configured" if raw_storage == "not_configured" else "unavailable")
    )

    return AdminOverviewResponse(
        organization_count=len(orgs),
        user_count=user_count,
        active_membership_count=sum(member_counts.values()),
        active_support_grant_count=sum(grant_counts.values()),
        database_status=db_status,
        storage_status=storage_status,
    )


@router.get(
    "/organizations",
    response_model=AdminOrganizationListResponse,
    status_code=status.HTTP_200_OK,
    summary="List customer organizations for Platform Admins",
)
def list_admin_organizations(
    response: Response,
    search: str | None = Query(default=None, max_length=120),
    status_filter: OrganizationStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    subject: AuthorizationSubject = Depends(require_global_role(RoleKey.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
) -> AdminOrganizationListResponse:
    response.headers["Cache-Control"] = "no-store"
    stmt = select(Organization)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(or_(Organization.name.ilike(pattern), Organization.slug.ilike(pattern)))
    if status_filter is not None:
        stmt = stmt.where(Organization.status == status_filter.value)

    all_matching = list(db.scalars(stmt.order_by(Organization.name.asc())).all())
    page_orgs = all_matching[offset : offset + limit]
    now = datetime.now(UTC)
    member_counts, grant_counts = _collect_org_scoped_counts(
        db, orgs=page_orgs, actor_user_id=subject.user_id, now=now
    )

    return AdminOrganizationListResponse(
        items=[
            AdminOrganizationRead(
                id=org.id,
                name=org.name,
                slug=org.slug,
                status=OrganizationStatus(org.status),
                active_member_count=member_counts.get(org.id, 0),
                active_grant_count=grant_counts.get(org.id, 0),
                created_at=_ensure_utc(org.created_at),
                updated_at=_ensure_utc(org.updated_at),
            )
            for org in page_orgs
        ],
        total=len(all_matching),
    )


@router.get(
    "/users",
    response_model=AdminUserListResponse,
    status_code=status.HTTP_200_OK,
    summary="List platform users with global roles and organization memberships",
)
def list_admin_users(
    response: Response,
    search: str | None = Query(default=None, max_length=120),
    account_type: AccountType | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    subject: AuthorizationSubject = Depends(require_global_role(RoleKey.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
) -> AdminUserListResponse:
    response.headers["Cache-Control"] = "no-store"
    stmt = select(User)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(or_(User.email.ilike(pattern), User.display_name.ilike(pattern)))
    if account_type is not None:
        stmt = stmt.where(User.account_type == account_type.value)

    all_users = list(db.scalars(stmt.order_by(User.created_at.desc())).all())
    page_users = all_users[offset : offset + limit]
    user_ids = [u.id for u in page_users]

    global_roles_by_user: dict[uuid.UUID, list[str]] = {}
    if user_ids:
        role_rows = db.execute(
            select(UserGlobalRole.user_id, Role.key)
            .join(Role, Role.id == UserGlobalRole.role_id)
            .where(UserGlobalRole.user_id.in_(user_ids))
        ).all()
        for uid, rkey in role_rows:
            global_roles_by_user.setdefault(uid, []).append(str(rkey))

    memberships_by_user: dict[uuid.UUID, list[AdminUserMembershipSummary]] = {}
    if user_ids:
        orgs = list(db.scalars(select(Organization)).all())
        org_by_id = {org.id: org for org in orgs}
        for org in orgs:
            set_postgres_tenant_context(db, organization_id=org.id, actor_user_id=subject.user_id)
            mem_rows = db.execute(
                select(OrganizationMembership, Role.key)
                .join(Role, Role.id == OrganizationMembership.role_id)
                .where(
                    OrganizationMembership.organization_id == org.id,
                    OrganizationMembership.user_id.in_(user_ids),
                )
            ).all()
            for mem, rkey in mem_rows:
                org_obj = org_by_id[org.id]
                memberships_by_user.setdefault(mem.user_id, []).append(
                    AdminUserMembershipSummary(
                        organization_id=org_obj.id,
                        organization_name=org_obj.name,
                        organization_slug=org_obj.slug,
                        role_key=str(rkey),
                        status=MembershipStatus(mem.status),
                    )
                )

    return AdminUserListResponse(
        items=[
            AdminUserRead(
                id=u.id,
                email=u.email,
                display_name=u.display_name,
                account_type=AccountType(u.account_type),
                status=u.status,
                global_roles=sorted(global_roles_by_user.get(u.id, [])),
                memberships=memberships_by_user.get(u.id, []),
                created_at=_ensure_utc(u.created_at),
            )
            for u in page_users
        ],
        total=len(all_users),
    )


@router.get(
    "/support-grants",
    response_model=AdminSupportGrantListResponse,
    status_code=status.HTTP_200_OK,
    summary="List internal support access grants across organizations",
)
def list_admin_support_grants(
    response: Response,
    status_filter: Literal["active", "expired", "revoked"] | None = Query(
        default=None, alias="status"
    ),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    subject: AuthorizationSubject = Depends(require_global_role(RoleKey.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
) -> AdminSupportGrantListResponse:
    response.headers["Cache-Control"] = "no-store"
    now = datetime.now(UTC)
    orgs = list(db.scalars(select(Organization).order_by(Organization.name.asc())).all())
    org_by_id = {org.id: org for org in orgs}
    users_by_id = {u.id: u for u in db.scalars(select(User)).all()}

    grants: list[AdminSupportGrantRead] = []
    for org in orgs:
        set_postgres_tenant_context(db, organization_id=org.id, actor_user_id=subject.user_id)
        rows = list(
            db.scalars(
                select(OrganizationSupportGrant)
                .where(OrganizationSupportGrant.organization_id == org.id)
                .order_by(OrganizationSupportGrant.created_at.desc())
            ).all()
        )
        for grant in rows:
            st = _grant_status(grant, now)
            if status_filter is not None and st != status_filter:
                continue
            org_obj = org_by_id[grant.organization_id]
            internal_u = users_by_id.get(grant.user_id)
            grantor_u = users_by_id.get(grant.granted_by_user_id)
            grants.append(
                AdminSupportGrantRead(
                    id=grant.id,
                    organization_id=org_obj.id,
                    organization_name=org_obj.name,
                    organization_slug=org_obj.slug,
                    internal_user_id=grant.user_id,
                    internal_user_email=internal_u.email if internal_u else "unknown",
                    internal_user_display_name=(
                        internal_u.display_name if internal_u else "Unknown User"
                    ),
                    granted_by_user_id=grant.granted_by_user_id,
                    granted_by_display_name=(
                        grantor_u.display_name if grantor_u else "Unknown User"
                    ),
                    reason=grant.reason,
                    expires_at=_ensure_utc(grant.expires_at),
                    revoked_at=_ensure_utc(grant.revoked_at) if grant.revoked_at else None,
                    created_at=_ensure_utc(grant.created_at),
                    status=st,
                )
            )

    grants.sort(key=lambda g: g.created_at, reverse=True)
    return AdminSupportGrantListResponse(
        items=grants[offset : offset + limit],
        total=len(grants),
    )


@router.post(
    "/support-grants/{grant_id}/revoke",
    response_model=AdminSupportGrantRead,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
    summary="Revoke an active internal support access grant",
)
def post_revoke_support_grant(
    grant_id: uuid.UUID,
    response: Response,
    subject: AuthorizationSubject = Depends(require_global_role(RoleKey.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
) -> AdminSupportGrantRead:
    response.headers["Cache-Control"] = "no-store"
    orgs = list(db.scalars(select(Organization)).all())
    target_org: Organization | None = None
    for org in orgs:
        set_postgres_tenant_context(db, organization_id=org.id, actor_user_id=subject.user_id)
        found = db.scalar(
            select(OrganizationSupportGrant).where(
                OrganizationSupportGrant.id == grant_id,
                OrganizationSupportGrant.organization_id == org.id,
            )
        )
        if found is not None:
            target_org = org
            break

    if target_org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Support access grant not found",
        )

    try:
        grant = revoke_internal_support_access(
            db, grant_id=grant_id, revoked_by_user_id=subject.user_id
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    internal_u = db.get(User, grant.user_id)
    grantor_u = db.get(User, grant.granted_by_user_id)
    result = AdminSupportGrantRead(
        id=grant.id,
        organization_id=target_org.id,
        organization_name=target_org.name,
        organization_slug=target_org.slug,
        internal_user_id=grant.user_id,
        internal_user_email=internal_u.email if internal_u else "unknown",
        internal_user_display_name=internal_u.display_name if internal_u else "Unknown User",
        granted_by_user_id=grant.granted_by_user_id,
        granted_by_display_name=grantor_u.display_name if grantor_u else "Unknown User",
        reason=grant.reason,
        expires_at=_ensure_utc(grant.expires_at),
        revoked_at=_ensure_utc(grant.revoked_at) if grant.revoked_at else None,
        created_at=_ensure_utc(grant.created_at),
        status="revoked",
    )
    db.commit()
    return result


@router.post(
    "/organizations",
    response_model=AdminOrganizationRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf_for_session)],
    summary="Create a new customer organization",
)
def post_create_admin_organization(
    payload: AdminOrganizationCreateRequest,
    response: Response,
    _subject: AuthorizationSubject = Depends(require_global_role(RoleKey.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
) -> AdminOrganizationRead:
    response.headers["Cache-Control"] = "no-store"
    repo = OrganizationRepository(db)
    if repo.get_by_slug(payload.slug) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"An organization with slug '{payload.slug}' already exists.",
        )
    org = repo.create(
        name=payload.name.strip(),
        slug=payload.slug,
        status=OrganizationStatus.ACTIVE.value,
    )
    db.flush()
    result = AdminOrganizationRead(
        id=org.id,
        name=org.name,
        slug=org.slug,
        status=OrganizationStatus(org.status),
        active_member_count=0,
        active_grant_count=0,
        created_at=_ensure_utc(org.created_at),
        updated_at=_ensure_utc(org.updated_at),
    )
    db.commit()
    return result


@router.post(
    "/support-grants",
    response_model=AdminSupportGrantRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf_for_session)],
    summary="Grant time-bounded internal support access to an organization",
)
def post_create_support_grant(
    payload: AdminSupportGrantCreateRequest,
    response: Response,
    subject: AuthorizationSubject = Depends(require_global_role(RoleKey.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
) -> AdminSupportGrantRead:
    response.headers["Cache-Control"] = "no-store"
    org = db.get(Organization, payload.organization_id)
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found",
        )
    set_postgres_tenant_context(db, organization_id=org.id, actor_user_id=subject.user_id)
    expires_at = utc_now() + timedelta(days=payload.duration_days)
    try:
        grant = grant_internal_support_access(
            db,
            organization_id=org.id,
            target_user_id=payload.internal_user_id,
            granted_by_user_id=subject.user_id,
            reason=payload.reason,
            expires_at=expires_at,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (DomainValidationError, RoleScopeViolationError, ConflictError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    internal_u = db.get(User, grant.user_id)
    grantor_u = db.get(User, grant.granted_by_user_id)
    result = AdminSupportGrantRead(
        id=grant.id,
        organization_id=org.id,
        organization_name=org.name,
        organization_slug=org.slug,
        internal_user_id=grant.user_id,
        internal_user_email=internal_u.email if internal_u else "unknown",
        internal_user_display_name=internal_u.display_name if internal_u else "Unknown User",
        granted_by_user_id=grant.granted_by_user_id,
        granted_by_display_name=grantor_u.display_name if grantor_u else "Unknown User",
        reason=grant.reason,
        expires_at=_ensure_utc(grant.expires_at),
        revoked_at=None,
        created_at=_ensure_utc(grant.created_at),
        status="active",
    )
    db.commit()
    return result
