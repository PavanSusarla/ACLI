"""Health endpoint tests."""

from fastapi.testclient import TestClient

import apps.api.main as api_module
from apps.api.main import app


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


def test_readiness_succeeds_when_database_is_available(monkeypatch):
    async def database_is_ready():
        return None

    monkeypatch.setattr(api_module, "init_db", database_is_ready)
    response = TestClient(app).get("/ready")

    assert response.status_code == 200
    assert response.json()["status"] == "ready"


def test_readiness_returns_safe_error_when_database_is_unavailable(monkeypatch):
    async def database_is_unavailable():
        raise RuntimeError("database password must not appear in the response")

    monkeypatch.setattr(api_module, "init_db", database_is_unavailable)
    response = TestClient(app).get("/ready")

    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"
    assert "password" not in response.text


def test_framework_http_errors_use_the_safe_api_error_contract():
    response = TestClient(app).get("/route-that-does-not-exist")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert response.json()["error"]["message"] == "The requested resource was not found."
    assert response.json()["error"]["correlation_id"]
