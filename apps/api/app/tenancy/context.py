"""Request-local ContextVar and transaction-local PostgreSQL RLS context helpers."""

import uuid
from contextvars import ContextVar

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.tenancy.models import TenantContext

_tenant_ctx: ContextVar[TenantContext | None] = ContextVar("tenant_context", default=None)


def get_current_tenant_context() -> TenantContext | None:
    """Return the active coroutine/request TenantContext, or None if unset."""
    return _tenant_ctx.get()


def bind_tenant_context(context: TenantContext | None) -> None:
    """Bind TenantContext strictly to the current execution context."""
    _tenant_ctx.set(context)


def set_postgres_tenant_context(
    session: Session,
    *,
    organization_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> None:
    """Set transaction-local PostgreSQL RLS variables (`is_local=true`).

    No-op on non-PostgreSQL dialects used for isolated unit testing.
    """
    bind = session.get_bind()
    if bind.dialect.name != "postgresql":
        return

    session.execute(
        text("SELECT set_config('app.current_organization_id', :org_id, true)"),
        {"org_id": str(organization_id)},
    )
    session.execute(
        text("SELECT set_config('app.current_user_id', :user_id, true)"),
        {"user_id": str(actor_user_id)},
    )


def set_postgres_actor_context(session: Session, *, actor_user_id: uuid.UUID) -> None:
    """Set transaction-local app.current_user_id for self-grant RLS lookups."""
    bind = session.get_bind()
    if bind.dialect.name != "postgresql":
        return

    session.execute(
        text("SELECT set_config('app.current_user_id', :user_id, true)"),
        {"user_id": str(actor_user_id)},
    )


def clear_postgres_tenant_context(session: Session) -> None:
    """Explicitly clear transaction-local PostgreSQL RLS variables."""
    bind = session.get_bind()
    if bind.dialect.name != "postgresql":
        return

    session.execute(text("SELECT set_config('app.current_organization_id', '', true)"))
    session.execute(text("SELECT set_config('app.current_user_id', '', true)"))
