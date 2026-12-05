"""Pytest configuration and shared fixtures for ACLI tests."""

import os
import sys
import pytest

# Ensure `packages` and `apps` are importable as top-level names (e.g.
# `from core.config import ...` and `from api.main import app`) when running
# pytest from the repo root.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(_REPO_ROOT, "packages"), os.path.join(_REPO_ROOT, "apps")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core.config import get_settings, Settings
from core.logging import configure_logging


@pytest.fixture(scope="session", autouse=True)
def configure_test_logging():
    configure_logging(log_level="WARNING")


@pytest.fixture
def settings() -> Settings:
    return get_settings()


@pytest.fixture(autouse=True)
def reset_db_engine():
    """Ensure a fresh engine per test to avoid stale pooled connections."""
    yield

