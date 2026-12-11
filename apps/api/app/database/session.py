"""SQLAlchemy 2.x engine, pooling, session lifecycle, and connectivity verification."""

import logging
from collections.abc import Generator

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, SessionTransaction, sessionmaker

from app.core.config import Settings, get_settings
from app.tenancy.context import bind_tenant_context, get_current_tenant_context

logger = logging.getLogger(__name__)


@event.listens_for(Session, "after_begin")
def _apply_bound_tenant_context_on_begin(
    session: Session,
    transaction: SessionTransaction,
    connection: Connection,
) -> None:
    """Re-apply transaction-local PostgreSQL RLS variables whenever a new txn begins."""
    del session, transaction
    if connection.dialect.name != "postgresql":
        return
    ctx = get_current_tenant_context()
    if ctx is None:
        return
    connection.execute(
        text("SELECT set_config('app.current_organization_id', :org_id, true)"),
        {"org_id": str(ctx.organization_id)},
    )
    connection.execute(
        text("SELECT set_config('app.current_user_id', :user_id, true)"),
        {"user_id": str(ctx.actor_user_id)},
    )

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def build_engine(settings: Settings) -> Engine:
    """Create a configured SQLAlchemy Engine with bounded pooling for PostgreSQL."""
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is not configured")

    return create_engine(
        settings.database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout_seconds,
        pool_recycle=settings.db_pool_recycle_seconds,
        pool_pre_ping=True,
        future=True,
    )


def get_engine(settings: Settings | None = None) -> Engine | None:
    """Return the singleton SQLAlchemy Engine, or None when DATABASE_URL is unset."""
    global _engine, _session_factory
    active_settings = settings or get_settings()
    if not active_settings.database_url:
        return None
    if _engine is None:
        _engine = build_engine(active_settings)
        _session_factory = sessionmaker(
            bind=_engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
            class_=Session,
        )
    return _engine


def get_session_factory(settings: Settings | None = None) -> sessionmaker[Session] | None:
    """Return the singleton sessionmaker, or None when DATABASE_URL is unset."""
    engine = get_engine(settings)
    if engine is None:
        return None
    return _session_factory


def dispose_engine() -> None:
    """Dispose the active SQLAlchemy Engine and reset session factory state."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
        _engine = None
    _session_factory = None


def get_db_session() -> Generator[Session, None, None]:
    """Yield a transactional SQLAlchemy session with explicit commit/rollback boundaries."""
    factory = get_session_factory()
    if factory is None:
        raise RuntimeError("Database session requested while DATABASE_URL is not configured")

    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        bind_tenant_context(None)
        session.close()


def check_database_connection(settings: Settings | None = None) -> tuple[bool, str]:
    """Verify PostgreSQL connectivity via a lightweight SELECT 1 probe."""
    active_settings = settings or get_settings()
    if not active_settings.database_url:
        return False, "not_configured"

    engine = get_engine(active_settings)
    if engine is None:
        return False, "not_configured"

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True, "ok"
    except SQLAlchemyError as exc:
        logger.warning("Database readiness check failed: %s", type(exc).__name__)
        return False, "unavailable"
