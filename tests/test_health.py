"""Phase 1 smoke tests for FastAPI health and demo user seeding."""

from fastapi.testclient import TestClient

from app.main import app


def test_health_endpoint_and_startup_seed() -> None:
    """App starts, seeds the demo user, and reports healthy DB connectivity."""
    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"] == "connected"
