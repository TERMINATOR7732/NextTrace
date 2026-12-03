"""FastAPI dependency injection providers."""

from collections.abc import Generator

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import get_db_session


def get_app_settings() -> Settings:
    """Provide application settings for route handlers and services."""
    return get_settings()


def get_db() -> Generator[Session, None, None]:
    """Provide a transactional SQLAlchemy session dependency."""
    yield from get_db_session()
