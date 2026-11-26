"""Shared pytest fixtures for FastAPI + MCP integration tests."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="session")
def client() -> Generator[TestClient, None, None]:
    """Single session-scoped TestClient so MCP StreamableHTTPSessionManager runs once."""
    with TestClient(app) as test_client:
        yield test_client
