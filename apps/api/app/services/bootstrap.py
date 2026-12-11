"""Transactional Platform Admin bootstrap and local development demo-data provisioning."""

from __future__ import annotations

import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.domain_errors import ConflictError, DomainValidationError
from app.models.enums import (
    AccountStatus,
    AccountType,
    ArticleType,
    AuthAuditOutcome,
    AuthEventType,
    IncidentSeverity,
    KnowledgeVisibility,
    MembershipStatus,
    OrganizationStatus,
    RoleKey,
    TicketCategory,
    TicketImpact,
    TicketMessageVisibility,
    TicketPriority,
)
from app.models.membership import OrganizationMembership
from app.models.mixins import utc_now
from app.models.role import Role, UserGlobalRole
from app.models.user import User
from app.repositories.auth import AuthAuditRepository, CredentialRepository
from app.repositories.identity import UserRepository
from app.repositories.organization import OrganizationRepository
from app.repositories.role_catalog import RoleCatalogRepository
from app.repositories.ticket import TicketRepository
from app.schemas.incident import IncidentCreateRequest, ProblemCreateRequest
from app.schemas.internal_ticket import InternalTicketMessageCreateRequest
from app.schemas.knowledge import (
    ArticleCreateRequest,
    ArticlePublishRequest,
    ArticleReviewDecisionRequest,
)
from app.schemas.sla import (
    BusinessCalendarCreateRequest,
    SlaPolicyCreateRequest,
    WorkingIntervalPayload,
)
from app.schemas.ticket import TicketCreateRequest
from app.security.passwords import hash_password
from app.services.incident import create_incident, create_problem
from app.services.internal_ticket import (
    add_internal_ticket_message,
    assign_internal_ticket,
    update_internal_ticket_priority,
)
from app.services.knowledge import (
    create_article,
    publish_article_revision,
    review_article_revision,
    submit_article_for_review,
)
from app.services.role_catalog import ROLE_CATALOG, seed_role_and_permission_catalog
from app.services.sla_admin import create_business_calendar, create_sla_policy
from app.services.support_access import grant_internal_support_access
from app.services.ticket import create_customer_ticket
from app.tenancy.context import bind_tenant_context, set_postgres_tenant_context
from app.tenancy.models import TenantAccessKind, TenantContext

_EMAIL_RE = re.compile(r"^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+$")


@dataclass(frozen=True)
class BootstrapAdminResult:
    """Result of provisioning the initial Platform Admin account."""

    user_id: uuid.UUID
    email: str
    display_name: str
    generated_password: str | None


@dataclass(frozen=True)
class ProvisionedCredential:
    """Credentials generated once for a local development demo account."""

    role_label: str
    email: str
    password: str


@dataclass(frozen=True)
class DemoSeedResult:
    """Summary of local development demo data and generated account credentials."""

    organization_id: uuid.UUID
    organization_slug: str
    accounts: tuple[ProvisionedCredential, ...]
    ticket_references: tuple[str, ...]
    incident_reference: str
    problem_reference: str
    article_references: tuple[str, ...]


def _normalize_and_validate_email(raw_email: str) -> str:
    cleaned = raw_email.strip().lower()
    if not cleaned or len(cleaned) > 320 or not _EMAIL_RE.fullmatch(cleaned):
        raise DomainValidationError("Invalid email address format.")
    return cleaned


def _existing_platform_admin(session: Session) -> User | None:
    stmt = (
        select(User)
        .join(UserGlobalRole, UserGlobalRole.user_id == User.id)
        .join(Role, Role.id == UserGlobalRole.role_id)
        .where(Role.key == RoleKey.PLATFORM_ADMIN.value)
        .limit(1)
    )
    return session.scalar(stmt)


def bootstrap_platform_admin(
    session: Session,
    *,
    email: str,
    password: str | None,
    display_name: str = "Platform Administrator",
    settings: Settings,
    allow_generate_password: bool = False,
) -> BootstrapAdminResult:
    """Create the initial Platform Admin account transactionally.

    Refuses duplicate bootstrap when any Platform Admin already exists.
    Production/staging environments must supply an explicit password.
    """
    seed_role_and_permission_catalog(session)

    if _existing_platform_admin(session) is not None:
        raise ConflictError(
            "A Platform Admin already exists. Duplicate bootstrap is refused; "
            "see docs/ADMIN_BOOTSTRAP.md for recovery steps."
        )

    normalized_email = _normalize_and_validate_email(email)
    cleaned_name = " ".join(display_name.strip().split())
    if len(cleaned_name) < 2:
        raise DomainValidationError("Display name must be at least 2 characters.")

    generated_password: str | None = None
    if password is None:
        if not allow_generate_password or settings.app_env not in ("development", "test"):
            raise DomainValidationError(
                "An explicit password is required unless --generate-password "
                "is used in development."
            )
        generated_password = secrets.token_urlsafe(18)
        plain_password = generated_password
    else:
        plain_password = password

    password_hash = hash_password(plain_password, settings)

    user_repo = UserRepository(session)
    if user_repo.get_by_email(normalized_email) is not None:
        raise ConflictError("A user with this email address already exists.")

    role_repo = RoleCatalogRepository(session)
    admin_role = role_repo.get_role_by_key(RoleKey.PLATFORM_ADMIN.value)
    if admin_role is None:
        raise DomainValidationError("Platform Admin role missing from role catalog.")

    try:
        user = user_repo.create(
            email=normalized_email,
            display_name=cleaned_name,
            account_type=AccountType.INTERNAL.value,
            status=AccountStatus.ACTIVE.value,
        )
        CredentialRepository(session).upsert_for_user(
            user_id=user.id,
            password_hash=password_hash,
        )
        user_repo.assign_global_role(
            user_id=user.id,
            role_id=admin_role.id,
            assigned_by_user_id=None,
        )
        AuthAuditRepository(session).record(
            event_type=AuthEventType.PLATFORM_ADMIN_BOOTSTRAPPED.value,
            outcome=AuthAuditOutcome.SUCCESS.value,
            user_id=user.id,
            session_id=None,
            correlation_id="cli-bootstrap",
            reason="initial_platform_admin_provisioned",
            client_ip_hash=None,
        )
        session.flush()
    except IntegrityError as exc:
        raise ConflictError("Platform Admin bootstrap conflicted with an existing record.") from exc

    return BootstrapAdminResult(
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
        generated_password=generated_password,
    )


def _create_user_with_password(
    session: Session,
    *,
    email: str,
    display_name: str,
    account_type: AccountType,
    settings: Settings,
) -> tuple[User, str]:
    user_repo = UserRepository(session)
    if user_repo.get_by_email(email) is not None:
        raise ConflictError(f"Demo user {email} already exists.")
    plain_password = secrets.token_urlsafe(16)
    password_hash = hash_password(plain_password, settings)
    user = user_repo.create(
        email=email,
        display_name=display_name,
        account_type=account_type.value,
        status=AccountStatus.ACTIVE.value,
    )
    CredentialRepository(session).upsert_for_user(
        user_id=user.id,
        password_hash=password_hash,
    )
    return user, plain_password


def _role_permissions(role_key: RoleKey) -> frozenset[str]:
    for spec in ROLE_CATALOG:
        if spec.key == role_key:
            return frozenset(spec.permissions)
    return frozenset()


def seed_local_demo_data(
    session: Session,
    *,
    admin_user_id: uuid.UUID,
    settings: Settings,
) -> DemoSeedResult:
    """Provision local development demo users, organization, tickets, SLA, incident, problem, KB."""
    if settings.app_env not in ("development", "test"):
        raise DomainValidationError(
            "Demo data provisioning is permitted only in development or test environments."
        )

    seed_role_and_permission_catalog(session)
    user_repo = UserRepository(session)
    role_repo = RoleCatalogRepository(session)
    org_repo = OrganizationRepository(session)

    admin_user = user_repo.get_by_id(admin_user_id)
    if admin_user is None:
        raise DomainValidationError(
            "Platform Admin user does not exist; run bootstrap-admin first."
        )

    if org_repo.get_by_slug("acme-corp") is not None:
        raise ConflictError("Demo organization 'acme-corp' already exists.")

    org = org_repo.create(
        name="Acme Corporation",
        slug="acme-corp",
        status=OrganizationStatus.ACTIVE.value,
    )

    manager_user, manager_pw = _create_user_with_password(
        session,
        email="manager@nexttrace.local",
        display_name="Maya Patel (Support Manager)",
        account_type=AccountType.INTERNAL,
        settings=settings,
    )
    pse_user, pse_pw = _create_user_with_password(
        session,
        email="pse@nexttrace.local",
        display_name="Jordan Chen (PSE)",
        account_type=AccountType.INTERNAL,
        settings=settings,
    )
    cust_admin_user, cust_admin_pw = _create_user_with_password(
        session,
        email="customer.admin@acme.local",
        display_name="Alex Rivera (Customer Admin)",
        account_type=AccountType.CUSTOMER,
        settings=settings,
    )
    cust_user, cust_user_pw = _create_user_with_password(
        session,
        email="customer.user@acme.local",
        display_name="Samira Khan (Customer User)",
        account_type=AccountType.CUSTOMER,
        settings=settings,
    )

    for u, role_key in (
        (manager_user, RoleKey.SUPPORT_MANAGER),
        (pse_user, RoleKey.PRODUCT_SUPPORT_ENGINEER),
    ):
        role = role_repo.get_role_by_key(role_key.value)
        if role is None:
            raise DomainValidationError(f"Missing role {role_key.value}")
        user_repo.assign_global_role(
            user_id=u.id, role_id=role.id, assigned_by_user_id=admin_user.id
        )

    set_postgres_tenant_context(session, organization_id=org.id, actor_user_id=admin_user.id)
    for u, role_key in (
        (cust_admin_user, RoleKey.CUSTOMER_ADMIN),
        (cust_user, RoleKey.CUSTOMER_USER),
    ):
        role = role_repo.get_role_by_key(role_key.value)
        if role is None:
            raise DomainValidationError(f"Missing role {role_key.value}")
        session.add(
            OrganizationMembership(
                organization_id=org.id,
                user_id=u.id,
                role_id=role.id,
                status=MembershipStatus.ACTIVE.value,
            )
        )
    session.flush()

    grant_expiry = utc_now() + timedelta(days=30)
    for staff in (manager_user, pse_user):
        grant_internal_support_access(
            session,
            organization_id=org.id,
            target_user_id=staff.id,
            granted_by_user_id=admin_user.id,
            reason="Local development support engineering demo grant",
            expires_at=grant_expiry,
        )

    admin_tenant = TenantContext(
        organization_id=org.id,
        actor_user_id=admin_user.id,
        actor_account_type=AccountType.INTERNAL,
        access_kind=TenantAccessKind.INTERNAL_SUPPORT_GRANT,
        effective_role_key=RoleKey.PLATFORM_ADMIN,
        permissions=_role_permissions(RoleKey.PLATFORM_ADMIN),
    )
    bind_tenant_context(admin_tenant)
    set_postgres_tenant_context(session, organization_id=org.id, actor_user_id=admin_user.id)
    calendar = create_business_calendar(
        session,
        tenant_context=admin_tenant,
        payload=BusinessCalendarCreateRequest(
            name="Acme UTC Business Hours",
            timezone="UTC",
            working_days=[0, 1, 2, 3, 4],
            working_intervals=[WorkingIntervalPayload(start="09:00", end="18:00")],
            holidays=[],
        ),
    )
    set_postgres_tenant_context(session, organization_id=org.id, actor_user_id=admin_user.id)
    create_sla_policy(
        session,
        tenant_context=admin_tenant,
        payload=SlaPolicyCreateRequest(
            name="Enterprise Gold SLA",
            description="30m first response and 4h resolution target for production issues.",
            priorities=[TicketPriority.URGENT, TicketPriority.HIGH, TicketPriority.NORMAL],
            first_response_target_minutes=30,
            resolution_target_minutes=240,
            use_business_hours=False,
            business_calendar_id=calendar.id,
            pause_on_waiting_on_customer=True,
        ),
    )
    session.commit()

    cust_tenant = TenantContext(
        organization_id=org.id,
        actor_user_id=cust_admin_user.id,
        actor_account_type=AccountType.CUSTOMER,
        access_kind=TenantAccessKind.CUSTOMER_MEMBERSHIP,
        effective_role_key=RoleKey.CUSTOMER_ADMIN,
        permissions=_role_permissions(RoleKey.CUSTOMER_ADMIN),
    )
    bind_tenant_context(cust_tenant)
    set_postgres_tenant_context(session, organization_id=org.id, actor_user_id=cust_admin_user.id)
    t1 = create_customer_ticket(
        session,
        tenant_context=cust_tenant,
        payload=TicketCreateRequest(
            title="TLS 1.3 handshake timeouts on eu-west ingress gateway",
            description=(
                "Customers in EU-West are experiencing intermittent TLS handshake resets "
                "during peak morning traffic since 04:00 UTC."
            ),
            product_service="Edge Gateway",
            category=TicketCategory.PERFORMANCE,
            impact=TicketImpact.HIGH,
        ),
    )
    set_postgres_tenant_context(session, organization_id=org.id, actor_user_id=cust_admin_user.id)
    t2 = create_customer_ticket(
        session,
        tenant_context=cust_tenant,
        payload=TicketCreateRequest(
            title="SSO SAML assertion clock-skew rejection on EU tenant",
            description=(
                "Two users received SAML NotBefore validation errors after the recent IdP "
                "certificate rotation."
            ),
            product_service="Identity SSO",
            category=TicketCategory.CONFIGURATION,
            impact=TicketImpact.MEDIUM,
        ),
    )

    pse_tenant = TenantContext(
        organization_id=org.id,
        actor_user_id=pse_user.id,
        actor_account_type=AccountType.INTERNAL,
        access_kind=TenantAccessKind.INTERNAL_SUPPORT_GRANT,
        effective_role_key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
        permissions=_role_permissions(RoleKey.PRODUCT_SUPPORT_ENGINEER),
    )
    bind_tenant_context(pse_tenant)
    set_postgres_tenant_context(session, organization_id=org.id, actor_user_id=pse_user.id)
    t1_orm = TicketRepository(session).get_by_id_for_tenant(pse_tenant, t1.id)
    if t1_orm is None:
        raise DomainValidationError("Failed to reload seeded ticket t1.")
    assign_internal_ticket(
        session,
        tenant_context=pse_tenant,
        ticket=t1_orm,
        assigned_engineer_user_id=pse_user.id,
    )
    set_postgres_tenant_context(session, organization_id=org.id, actor_user_id=pse_user.id)
    t1_orm = TicketRepository(session).get_by_id_for_tenant(pse_tenant, t1.id)
    if t1_orm is None:
        raise DomainValidationError("Failed to reload seeded ticket t1.")
    update_internal_ticket_priority(
        session,
        tenant_context=pse_tenant,
        ticket=t1_orm,
        new_priority=TicketPriority.URGENT,
    )
    set_postgres_tenant_context(session, organization_id=org.id, actor_user_id=pse_user.id)
    t1_orm = TicketRepository(session).get_by_id_for_tenant(pse_tenant, t1.id)
    if t1_orm is None:
        raise DomainValidationError("Failed to reload seeded ticket t1.")
    add_internal_ticket_message(
        session,
        tenant_context=pse_tenant,
        ticket=t1_orm,
        payload=InternalTicketMessageCreateRequest(
            visibility=TicketMessageVisibility.CUSTOMER_REPLY,
            body=(
                "We have isolated the eu-west-2b TLS termination pool "
                "and are collecting OCSP timings."
            ),
        ),
    )
    set_postgres_tenant_context(session, organization_id=org.id, actor_user_id=pse_user.id)
    t1_orm = TicketRepository(session).get_by_id_for_tenant(pse_tenant, t1.id)
    if t1_orm is None:
        raise DomainValidationError("Failed to reload seeded ticket t1.")
    add_internal_ticket_message(
        session,
        tenant_context=pse_tenant,
        ticket=t1_orm,
        payload=InternalTicketMessageCreateRequest(
            visibility=TicketMessageVisibility.INTERNAL_NOTE,
            body=(
                "INTERNAL ONLY: OCSP stapling cache expired under 18k conn/s burst; "
                "coordinating failover."
            ),
        ),
    )

    incident = create_incident(
        session,
        user=manager_user,
        payload=IncidentCreateRequest(
            title="EU-West Edge Gateway TLS Latency & Reset Spike",
            description=(
                "Elevated TLS handshake latency and connection resets across eu-west-2 edge nodes."
            ),
            severity=IncidentSeverity.SEV2,
            category="availability",
            affected_services=["edge-gateway", "tls-terminator"],
            impact_description="Approximately 6% of EU-West TLS 1.3 handshakes delayed or reset.",
            organization_ids=[org.id],
            owner_user_id=pse_user.id,
            commander_user_id=manager_user.id,
        ),
    )
    problem = create_problem(
        session,
        user=pse_user,
        payload=ProblemCreateRequest(
            title="OCSP Stapling Cache Expiry Under Connection Churn",
            description=(
                "Edge TLS nodes evict OCSP staple responses prematurely "
                "when connection table >80%."
            ),
            priority=TicketPriority.HIGH,
            category="networking",
            suspected_root_cause="LRU cache size cap shared with session ticket keys.",
            workaround=(
                "Pin OCSP refresh interval to 15 minutes and double staple cache allocation."
            ),
            owner_user_id=pse_user.id,
        ),
    )

    kb_public = create_article(
        session,
        user=pse_user,
        payload=ArticleCreateRequest(
            title="Diagnosing TLS 1.3 Handshake Timeouts on Edge Gateways",
            summary="Verify ALPN negotiation, cipher suites, and OCSP stapling responses.",
            body=(
                "## Symptoms\nIntermittent TLS handshake resets after ClientHello.\n\n"
                "## Verification Steps\n1. Run TLS inspect against the ingress VIP.\n"
                "2. Confirm OCSP staple freshness and certificate chain order."
            ),
            article_type=ArticleType.TROUBLESHOOTING_GUIDE,
            category="networking",
            product_service="Edge Gateway",
            visibility=KnowledgeVisibility.CUSTOMER_VISIBLE,
            tags=["tls", "edge", "networking"],
        ),
    )
    submit_article_for_review(session, user=pse_user, article_id=kb_public.id)
    review_article_revision(
        session,
        user=manager_user,
        article_id=kb_public.id,
        payload=ArticleReviewDecisionRequest(decision="approved", review_notes="Verified."),
    )
    publish_article_revision(
        session,
        user=manager_user,
        article_id=kb_public.id,
        payload=ArticlePublishRequest(confirm_customer_visible=True),
    )

    kb_internal = create_article(
        session,
        user=pse_user,
        payload=ArticleCreateRequest(
            title="Internal: Edge OCSP Cache Pressure Mitigation",
            summary="Internal engineering procedure for diagnosing staple eviction.",
            body=(
                "## Internal Procedure\n"
                "Inspect edge telemetry counters before draining node pool."
            ),
            article_type=ArticleType.INTERNAL_PROCEDURE,
            category="networking",
            product_service="Edge Gateway",
            visibility=KnowledgeVisibility.INTERNAL_ONLY,
            tags=["internal", "ocsp"],
        ),
    )
    submit_article_for_review(session, user=pse_user, article_id=kb_internal.id)
    review_article_revision(
        session,
        user=manager_user,
        article_id=kb_internal.id,
        payload=ArticleReviewDecisionRequest(
            decision="approved", review_notes="Approved internal."
        ),
    )
    publish_article_revision(
        session,
        user=manager_user,
        article_id=kb_internal.id,
        payload=ArticlePublishRequest(confirm_customer_visible=False),
    )

    bind_tenant_context(None)
    return DemoSeedResult(
        organization_id=org.id,
        organization_slug=org.slug,
        accounts=(
            ProvisionedCredential("Support Manager", manager_user.email, manager_pw),
            ProvisionedCredential("Product Support Engineer", pse_user.email, pse_pw),
            ProvisionedCredential("Customer Admin", cust_admin_user.email, cust_admin_pw),
            ProvisionedCredential("Customer User", cust_user.email, cust_user_pw),
        ),
        ticket_references=(t1.reference, t2.reference),
        incident_reference=incident.reference,
        problem_reference=problem.reference,
        article_references=(kb_public.reference, kb_internal.reference),
    )
