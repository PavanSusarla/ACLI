"""Authentication must reject absent, opaque, and unconfigured bearer tokens."""

import asyncio
import base64
import time
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jose import jwt

import apps.api.dependencies.auth as auth
import apps.api.routers.auth as local_auth_router
from acli.core.errors import AuthenticationError
from apps.api.dependencies.auth import (
    create_local_access_token,
    verify_local_bearer,
    verify_oidc_bearer,
)
from apps.api.main import app


@pytest.mark.parametrize("authorization", [None, "Basic abc", "Bearer ", "Bearer opaque-token"])
def test_oidc_verifier_rejects_missing_or_untrusted_tokens(authorization):
    with pytest.raises(AuthenticationError):
        asyncio.run(verify_oidc_bearer(authorization))


def test_local_adapter_issues_and_verifies_only_signed_short_lived_tokens(monkeypatch):
    secret = "local-only-test-signing-secret"
    monkeypatch.setattr(
        auth,
        "get_settings",
        lambda: SimpleNamespace(
            app_env="local",
            auth_provider="local",
            secret_key=secret,
        ),
    )
    token = create_local_access_token("configured-local-subject", secret)

    assert asyncio.run(verify_local_bearer(f"Bearer {token}")) == (
        "urn:acli:local-development",
        "configured-local-subject",
    )
    with pytest.raises(AuthenticationError):
        asyncio.run(verify_local_bearer("Bearer demo"))


def test_local_adapter_cannot_run_outside_local_environment(monkeypatch):
    monkeypatch.setattr(
        auth,
        "get_settings",
        lambda: SimpleNamespace(
            app_env="production",
            auth_provider="local",
            secret_key="local-only-test-signing-secret",
        ),
    )

    with pytest.raises(AuthenticationError, match="not enabled"):
        asyncio.run(verify_local_bearer("Bearer demo"))


def test_local_session_endpoint_returns_only_configured_local_identity(monkeypatch):
    settings = SimpleNamespace(
        app_env="local",
        auth_provider="local",
        secret_key="local-only-test-signing-secret",
        local_auth_subject="configured-local-subject",
    )
    monkeypatch.setattr(local_auth_router, "get_settings", lambda: settings)
    monkeypatch.setattr(auth, "get_settings", lambda: settings)

    with TestClient(app) as client:
        response = client.post("/api/v1/auth/local/session")

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 900
    assert body["environment"] == "local-development-only"
    assert asyncio.run(verify_local_bearer(f"Bearer {body['access_token']}")) == (
        "urn:acli:local-development",
        "configured-local-subject",
    )


def test_local_session_endpoint_is_disabled_outside_local(monkeypatch):
    settings = SimpleNamespace(
        app_env="production",
        auth_provider="oidc",
        secret_key="local-only-test-signing-secret",
        local_auth_subject="configured-local-subject",
    )
    monkeypatch.setattr(local_auth_router, "get_settings", lambda: settings)

    with TestClient(app) as client:
        response = client.post("/api/v1/auth/local/session")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_error"


def _base64url_uint(value: int) -> str:
    encoded = value.to_bytes((value.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(encoded).rstrip(b"=").decode("ascii")


def test_oidc_verifier_accepts_configured_signed_token(monkeypatch):
    issuer = "https://issuer.example"
    subject = "user-123"
    audience = "acli-client"
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("ascii")
    public_numbers = private_key.public_key().public_numbers()
    jwks = {
        "keys": [
            {
                "kty": "RSA",
                "kid": "key-1",
                "use": "sig",
                "alg": "RS256",
                "n": _base64url_uint(public_numbers.n),
                "e": _base64url_uint(public_numbers.e),
            }
        ]
    }
    now = int(time.time())
    token = jwt.encode(
        {"iss": issuer, "sub": subject, "aud": audience, "iat": now, "exp": now + 300},
        private_pem,
        algorithm="RS256",
        headers={"kid": "key-1"},
    )

    async def load_metadata(*_args):
        return {"issuer": issuer}, jwks

    monkeypatch.setattr(
        auth,
        "get_settings",
        lambda: SimpleNamespace(
            auth_provider="oidc",
            oidc_issuer=issuer,
            oidc_client_id=audience,
            oidc_discovery_url=None,
        ),
    )
    monkeypatch.setattr(auth, "_load_oidc_metadata", load_metadata)

    assert asyncio.run(verify_oidc_bearer(f"Bearer {token}")) == (issuer, subject)
