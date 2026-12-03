"""Shared pytest fixtures for NextTrace API tests."""

from collections.abc import Iterator

import pytest
from app.core.config import Settings, get_settings
from app.database.session import dispose_engine
from app.main import create_app
from fastapi.testclient import TestClient


@pytest.fixture
def test_settings() -> Settings:
    """Provide isolated test settings without production credentials."""
    return Settings(
        app_env="test",
        app_name="NextTrace",
        api_v1_prefix="/api/v1",
        database_url=None,
        cors_origins="http://localhost:5173",
        log_level="WARNING",
    )


@pytest.fixture
def client(test_settings: Settings) -> Iterator[TestClient]:
    """Provide a FastAPI TestClient wired with isolated test settings."""
    get_settings.cache_clear()
    dispose_engine()
    app = create_app(settings_override=test_settings)
    app.dependency_overrides = {}

    from app.api.dependencies import get_app_settings

    app.dependency_overrides[get_app_settings] = lambda: test_settings
    with TestClient(app) as test_client:
        yield test_client
    dispose_engine()
