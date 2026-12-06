"""Pytest configuration and shared fixtures for ACLI tests."""

import asyncio

import pytest

from acli.core.config import Settings, get_settings
from acli.core.logging import configure_logging


@pytest.fixture(scope="session", autouse=True)
def configure_test_logging():
    configure_logging(log_level="WARNING")


@pytest.fixture
def settings() -> Settings:
    return get_settings()


@pytest.fixture(autouse=True)
def reset_db_engine():
    """Ensure a fresh engine per test to avoid stale pooled connections."""
    from acli.db.session import dispose_engine

    asyncio.run(dispose_engine())
    try:
        yield
    finally:
        asyncio.run(dispose_engine())
