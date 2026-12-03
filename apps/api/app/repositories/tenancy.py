"""Reusable tenant-scoped repository helper enforcing explicit TenantContext arguments."""

import uuid

from sqlalchemy import Select
from sqlalchemy.orm import InstrumentedAttribute, Session

from app.core.domain_errors import DomainValidationError
from app.tenancy.models import TenantContext


class TenantScopedRepository:
    """Base helper ensuring customer-scoped queries require an explicit TenantContext."""

    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def require_tenant_id(tenant_context: TenantContext | None) -> uuid.UUID:
        """Require a valid TenantContext before executing any customer-scoped query."""
        if tenant_context is None:
            raise DomainValidationError("Explicit TenantContext is required for tenant queries")
        return tenant_context.organization_id

    @classmethod
    def scope_by_tenant(
        cls,
        stmt: Select[tuple[object]],
        org_column: InstrumentedAttribute[uuid.UUID],
        tenant_context: TenantContext,
    ) -> Select[tuple[object]]:
        """Attach an authoritative organization_id predicate from TenantContext."""
        tenant_id = cls.require_tenant_id(tenant_context)
        return stmt.where(org_column == tenant_id)
