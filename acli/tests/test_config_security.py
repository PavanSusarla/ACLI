"""Production configuration must fail closed on unsafe settings."""

import pytest
from pydantic import ValidationError

from acli.core.config import Settings


def _set_valid_production_env(monkeypatch):
    values = {
        "APP_ENV": "production",
        "APP_DEBUG": "false",
        "AUTH_PROVIDER": "oidc",
        "OIDC_ISSUER": "https://identity.example",
        "OIDC_CLIENT_ID": "acli-production",
        "SECRET_KEY": "a" * 48,
        "ENCRYPTION_KEY": "b" * 48,
        "CORS_ALLOWED_ORIGINS": "https://app.example",
        "BOT_PROTECTION_ENABLED": "true",
        "TURNSTILE_SECRET_KEY": "turnstile-secret-" + "c" * 32,
        "TURNSTILE_EXPECTED_HOSTNAMES": "forms.example",
        "REDIS_URL": "rediss://:redis-secret@redis.example:6379/0",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)


def test_production_rejects_insecure_default_secrets(monkeypatch):
    _set_valid_production_env(monkeypatch)
    monkeypatch.delenv("SECRET_KEY", raising=False)

    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(_env_file=None)


def test_production_accepts_explicit_oidc_secrets_and_https_cors(monkeypatch):
    _set_valid_production_env(monkeypatch)

    settings = Settings(_env_file=None)

    assert settings.app_env == "production"
    assert settings.auth_provider == "oidc"
    assert settings.bot_protection_enabled is True


def test_production_requires_tls_for_redis_streams(monkeypatch):
    _set_valid_production_env(monkeypatch)
    monkeypatch.setenv("REDIS_URL", "redis://redis.example:6379/0")

    with pytest.raises(ValidationError, match="REDIS_URL must use TLS"):
        Settings(_env_file=None)


def test_production_rejects_mock_or_live_inference(monkeypatch):
    _set_valid_production_env(monkeypatch)
    monkeypatch.setenv("LLM_PROVIDER", "mock")

    with pytest.raises(ValidationError, match="restricted to local development and tests"):
        Settings(_env_file=None)


def test_local_mock_requires_explicit_ai_feature_flag(monkeypatch):
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("FEATURE_AI_INTELLIGENCE", "true")
    settings = Settings(_env_file=None)
    assert settings.llm_provider == "mock"


def test_legacy_stub_setting_maps_to_test_only_mock(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "stub")
    settings = Settings(_env_file=None)
    assert settings.llm_provider == "mock"


def test_bot_protection_requires_exact_hostname_when_enabled(monkeypatch):
    monkeypatch.setenv("BOT_PROTECTION_ENABLED", "true")
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "turnstile-secret")
    monkeypatch.setenv("TURNSTILE_EXPECTED_HOSTNAMES", "*.example.com")

    with pytest.raises(ValidationError, match="exact hostnames"):
        Settings(_env_file=None)


def test_cors_wildcard_is_rejected(monkeypatch):
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "*")

    with pytest.raises(ValidationError, match="cannot use"):
        Settings(_env_file=None)


def test_cors_rejects_non_origin_urls(monkeypatch):
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://app.example/path")

    with pytest.raises(ValidationError, match="valid origins"):
        Settings(_env_file=None)


def test_sql_echo_is_off_by_default(monkeypatch):
    monkeypatch.delenv("SQL_ECHO", raising=False)

    assert Settings(_env_file=None).sql_echo is False
