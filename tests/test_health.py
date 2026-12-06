"""Health endpoint tests."""

from fastapi.testclient import TestClient

from api.main import app


def test_health_returns_ok():
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "acli"
    assert "version" in data
    assert "correlation_id" in data


def test_root_returns_service_info():
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "acli"
