"""Deterministic role and permission catalog definitions and idempotent seeding."""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import RoleKey, RoleScope
from app.models.permission import Permission
from app.models.role import Role, RolePermission

_SEED_NAMESPACE = uuid.UUID("7f3b9a84-5c12-4d30-9e6a-0c8e2b541101")


@dataclass(frozen=True)
class PermissionSpec:
    key: str
    domain: str
    description: str


@dataclass(frozen=True)
class RoleSpec:
    key: RoleKey
    name: str
    description: str
    scope: RoleScope
    permissions: tuple[str, ...]


PERMISSION_CATALOG: tuple[PermissionSpec, ...] = (
    PermissionSpec(
        "platform.organizations.read",
        "platform",
        "Read customer organization metadata",
    ),
    PermissionSpec(
        "platform.organizations.manage",
        "platform",
        "Create, suspend, and manage customer organizations",
    ),
    PermissionSpec(
        "platform.users.read",
        "platform",
        "Read user identity records",
    ),
    PermissionSpec(
        "platform.users.manage",
        "platform",
        "Create, suspend, and manage user identities and global roles",
    ),
    PermissionSpec(
        "support.tickets.read",
        "support",
        "View customer support tickets across authorized queues",
    ),
    PermissionSpec(
        "support.tickets.manage",
        "support",
        "Triage, assign, and update support tickets",
    ),
    PermissionSpec(
        "support.internal_notes.read",
        "support",
        "Read internal PSE investigation notes",
    ),
    PermissionSpec(
        "support.diagnostics.execute",
        "support",
        "Request and review bounded diagnostic runs",
    ),
    PermissionSpec(
        "support.incidents.manage",
        "support",
        "Manage incidents, escalations, and problem records",
    ),
    PermissionSpec(
        "support.incidents.read",
        "support",
        "Read operational incidents and timelines",
    ),
    PermissionSpec(
        "support.incidents.publish",
        "support",
        "Publish customer-visible incident updates",
    ),
    PermissionSpec(
        "support.problems.read",
        "support",
        "Read problem records and root-cause analyses",
    ),
    PermissionSpec(
        "support.problems.manage",
        "support",
        "Create, update, and link problem records",
    ),
    PermissionSpec(
        "support.postmortems.review",
        "support",
        "Approve or reject post-incident reviews",
    ),
    PermissionSpec(
        "support.postmortems.publish",
        "support",
        "Publish approved post-incident reviews",
    ),
    PermissionSpec(
        "support.analytics.read",
        "support",
        "View internal operational and workforce analytics",
    ),
    PermissionSpec(
        "support.sla.read",
        "support",
        "View ticket SLA state, history, and escalations",
    ),
    PermissionSpec(
        "support.sla.manage",
        "support",
        "Manage SLA policies, business calendars, escalation policies, and escalation actions",
    ),
    PermissionSpec(
        "support.knowledge.read",
        "support",
        "Read internal and customer-visible knowledge base articles",
    ),
    PermissionSpec(
        "support.knowledge.manage",
        "support",
        "Create, edit, submit, and link knowledge base article drafts",
    ),
    PermissionSpec(
        "support.knowledge.review",
        "support",
        "Approve or reject knowledge base article revisions",
    ),
    PermissionSpec(
        "support.knowledge.publish",
        "support",
        "Publish, archive, and supersede knowledge base articles",
    ),
    PermissionSpec(
        "support.runbooks.read",
        "support",
        "Read internal operational runbooks and execution history",
    ),
    PermissionSpec(
        "support.runbooks.manage",
        "support",
        "Create, edit, archive, and link operational runbook drafts",
    ),
    PermissionSpec(
        "support.runbooks.execute",
        "support",
        "Start and record controlled runbook execution sessions",
    ),
    PermissionSpec(
        "support.runbooks.review",
        "support",
        "Approve, reject, and publish operational runbook revisions",
    ),
    PermissionSpec(
        "customer.tickets.create",
        "customer",
        "Create support tickets within own organization",
    ),
    PermissionSpec(
        "customer.tickets.read",
        "customer",
        "Read customer-visible tickets within own organization",
    ),
    PermissionSpec(
        "customer.members.manage",
        "customer",
        "Invite and manage customer members within own organization",
    ),
    PermissionSpec(
        "customer.knowledge.read",
        "customer",
        "Search, read, and submit feedback on published customer-visible articles",
    ),
)

ROLE_CATALOG: tuple[RoleSpec, ...] = (
    RoleSpec(
        key=RoleKey.PLATFORM_ADMIN,
        name="Platform Admin",
        description="Manages customer organizations, internal users, and platform governance.",
        scope=RoleScope.GLOBAL_INTERNAL,
        permissions=(
            "platform.organizations.read",
            "platform.organizations.manage",
            "platform.users.read",
            "platform.users.manage",
            "support.sla.read",
            "support.sla.manage",
            "support.incidents.read",
            "support.incidents.publish",
            "support.problems.read",
            "support.problems.manage",
            "support.postmortems.review",
            "support.postmortems.publish",
            "support.knowledge.read",
            "support.knowledge.manage",
            "support.knowledge.review",
            "support.knowledge.publish",
            "support.runbooks.read",
            "support.runbooks.manage",
            "support.runbooks.execute",
            "support.runbooks.review",
        ),
    ),
    RoleSpec(
        key=RoleKey.SUPPORT_MANAGER,
        name="Support Manager",
        description="Oversees support queues, escalations, incidents, and operational analytics.",
        scope=RoleScope.GLOBAL_INTERNAL,
        permissions=(
            "platform.organizations.read",
            "platform.users.read",
            "support.tickets.read",
            "support.tickets.manage",
            "support.internal_notes.read",
            "support.incidents.read",
            "support.incidents.manage",
            "support.incidents.publish",
            "support.problems.read",
            "support.problems.manage",
            "support.postmortems.review",
            "support.postmortems.publish",
            "support.analytics.read",
            "support.sla.read",
            "support.sla.manage",
            "support.knowledge.read",
            "support.knowledge.manage",
            "support.knowledge.review",
            "support.knowledge.publish",
            "support.runbooks.read",
            "support.runbooks.manage",
            "support.runbooks.execute",
            "support.runbooks.review",
        ),
    ),
    RoleSpec(
        key=RoleKey.PRODUCT_SUPPORT_ENGINEER,
        name="Product Support Engineer",
        description="Investigates customer issues, internal notes, and approved diagnostics.",
        scope=RoleScope.GLOBAL_INTERNAL,
        permissions=(
            "platform.organizations.read",
            "support.tickets.read",
            "support.tickets.manage",
            "support.internal_notes.read",
            "support.diagnostics.execute",
            "support.incidents.read",
            "support.incidents.manage",
            "support.problems.read",
            "support.problems.manage",
            "support.sla.read",
            "support.knowledge.read",
            "support.knowledge.manage",
            "support.runbooks.read",
            "support.runbooks.execute",
        ),
    ),
    RoleSpec(
        key=RoleKey.CUSTOMER_ADMIN,
        name="Customer Admin",
        description="Manages organization members and support tickets for their own organization.",
        scope=RoleScope.ORGANIZATION,
        permissions=(
            "customer.tickets.create",
            "customer.tickets.read",
            "customer.members.manage",
            "customer.knowledge.read",
        ),
    ),
    RoleSpec(
        key=RoleKey.CUSTOMER_USER,
        name="Customer User",
        description="Creates and tracks support tickets within their own organization.",
        scope=RoleScope.ORGANIZATION,
        permissions=(
            "customer.tickets.create",
            "customer.tickets.read",
            "customer.knowledge.read",
        ),
    ),
)


def deterministic_role_id(role_key: str) -> uuid.UUID:
    """Return deterministic UUIDv5 for a canonical role key."""
    return uuid.uuid5(_SEED_NAMESPACE, f"role:{role_key}")


def deterministic_permission_id(permission_key: str) -> uuid.UUID:
    """Return deterministic UUIDv5 for a canonical permission key."""
    return uuid.uuid5(_SEED_NAMESPACE, f"perm:{permission_key}")


def seed_role_and_permission_catalog(session: Session) -> dict[str, int]:
    """Idempotently insert missing roles, permissions, and baseline role-permission links.

    Existing records and custom administrator role-permission assignments are preserved.
    """
    inserted_permissions = 0
    inserted_roles = 0
    inserted_links = 0

    existing_perms = {p.key: p for p in session.scalars(select(Permission)).all()}
    for spec in PERMISSION_CATALOG:
        if spec.key not in existing_perms:
            perm = Permission(
                id=deterministic_permission_id(spec.key),
                key=spec.key,
                domain=spec.domain,
                description=spec.description,
            )
            session.add(perm)
            existing_perms[spec.key] = perm
            inserted_permissions += 1

    existing_roles = {r.key: r for r in session.scalars(select(Role)).all()}
    for role_spec in ROLE_CATALOG:
        if role_spec.key.value not in existing_roles:
            role = Role(
                id=deterministic_role_id(role_spec.key.value),
                key=role_spec.key.value,
                name=role_spec.name,
                description=role_spec.description,
                scope=role_spec.scope.value,
                is_system=True,
            )
            session.add(role)
            existing_roles[role_spec.key.value] = role
            inserted_roles += 1

    session.flush()

    existing_links = {
        (link.role_id, link.permission_id)
        for link in session.scalars(select(RolePermission)).all()
    }
    for role_spec in ROLE_CATALOG:
        role = existing_roles[role_spec.key.value]
        for perm_key in role_spec.permissions:
            perm = existing_perms[perm_key]
            pair = (role.id, perm.id)
            if pair not in existing_links:
                session.add(RolePermission(role_id=role.id, permission_id=perm.id))
                existing_links.add(pair)
                inserted_links += 1

    session.flush()
    return {
        "permissions_inserted": inserted_permissions,
        "roles_inserted": inserted_roles,
        "links_inserted": inserted_links,
    }
