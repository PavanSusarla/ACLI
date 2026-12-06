"""Application configuration.

Settings are loaded from environment variables via pydantic-settings.
Never hardcode credentials; secrets must come from the environment or a
secrets manager in production.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPOSITORY_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    """ACLI application settings."""

    model_config = SettingsConfigDict(
        env_file=_REPOSITORY_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Application ---
    app_name: str = Field("acli", validation_alias="APP_NAME")
    app_env: Literal["local", "test", "staging", "production"] = Field(
        "local", validation_alias="APP_ENV"
    )
    app_debug: bool = Field(True, validation_alias="APP_DEBUG")
    sql_echo: bool = Field(False, validation_alias="SQL_ECHO")
    log_level: str = Field("INFO", validation_alias="LOG_LEVEL")

    # --- API ---
    api_host: str = Field("0.0.0.0", validation_alias="API_HOST")
    api_port: int = Field(8000, validation_alias="API_PORT")
    api_version: str = Field("v1", validation_alias="API_VERSION")
    web_url: str = Field("http://localhost:3000", validation_alias="WEB_URL")
    api_url: str = Field("http://localhost:8000", validation_alias="API_URL")
    cors_allowed_origins: str = Field(
        "http://localhost:3000", validation_alias="CORS_ALLOWED_ORIGINS"
    )

    # --- Database ---
    database_url: str = Field(
        "postgresql+asyncpg://acli_app:acli_app_password@localhost:5432/acli",
        validation_alias="DATABASE_URL",
    )
    database_sync_url: str = Field(
        "postgresql+psycopg2://acli:acli_password@localhost:5432/acli",
        validation_alias="DATABASE_SYNC_URL",
    )
    postgres_user: str = Field("acli", validation_alias="POSTGRES_USER")
    postgres_password: str = Field("acli_password", validation_alias="POSTGRES_PASSWORD")
    postgres_db: str = Field("acli", validation_alias="POSTGRES_DB")

    # --- Redis ---
    redis_url: str = Field("redis://localhost:6379/0", validation_alias="REDIS_URL")
    redis_stream_max_deliveries: int = Field(5, validation_alias="REDIS_STREAM_MAX_DELIVERIES")

    # --- Temporal ---
    temporal_host: str = Field("localhost", validation_alias="TEMPORAL_HOST")
    temporal_port: int = Field(7233, validation_alias="TEMPORAL_PORT")
    temporal_namespace: str = Field("default", validation_alias="TEMPORAL_NAMESPACE")

    # --- Queue ---
    s3_bucket: Optional[str] = Field(None, validation_alias="S3_BUCKET")
    s3_region: str = Field("us-east-1", validation_alias="S3_REGION")

    # --- Secrets ---
    secret_key: str = Field("change-me-in-production", validation_alias="SECRET_KEY")
    encryption_key: str = Field("change-me-in-production", validation_alias="ENCRYPTION_KEY")

    # --- Authentication ---
    auth_provider: Literal["local", "oidc"] = Field("local", validation_alias="AUTH_PROVIDER")
    oidc_issuer: Optional[str] = Field(None, validation_alias="OIDC_ISSUER")
    oidc_client_id: Optional[str] = Field(None, validation_alias="OIDC_CLIENT_ID")
    oidc_client_secret: Optional[str] = Field(None, validation_alias="OIDC_CLIENT_SECRET")
    oidc_discovery_url: Optional[str] = Field(None, validation_alias="OIDC_DISCOVERY_URL")
    local_auth_subject: str = Field("local-developer", validation_alias="LOCAL_AUTH_SUBJECT")

    # --- AI / LLM ---
    llm_provider: Literal["disabled", "mock"] = Field("disabled", validation_alias="LLM_PROVIDER")
    llm_temperature: float = Field(0.1, validation_alias="LLM_TEMPERATURE")
    llm_max_tokens: int = Field(2000, validation_alias="LLM_MAX_TOKENS")
    llm_timeout_seconds: int = Field(30, validation_alias="LLM_TIMEOUT_SECONDS")
    llm_max_retries: int = Field(2, validation_alias="LLM_MAX_RETRIES")

    # --- Langfuse ---
    langfuse_host: Optional[str] = Field(None, validation_alias="LANGFUSE_HOST")
    langfuse_public_key: Optional[str] = Field(None, validation_alias="LANGFUSE_PUBLIC_KEY")
    langfuse_secret_key: Optional[str] = Field(None, validation_alias="LANGFUSE_SECRET_KEY")
    langfuse_enabled: bool = Field(False, validation_alias="LANGFUSE_ENABLED")

    # --- OpenTelemetry ---
    otel_service_name: str = Field("acli", validation_alias="OTEL_SERVICE_NAME")
    otel_exporter_otlp_endpoint: Optional[str] = Field(
        None, validation_alias="OTEL_EXPORTER_OTLP_ENDPOINT"
    )

    # --- Tenancy / security ---
    default_organization_slug: str = Field(
        "acli-demo", validation_alias="DEFAULT_ORGANIZATION_SLUG"
    )
    bcrypt_rounds: int = Field(12, validation_alias="BCRYPT_ROUNDS")
    rate_limit_enabled: bool = Field(True, validation_alias="RATE_LIMIT_ENABLED")
    rate_limit_requests_per_minute: int = Field(
        60, validation_alias="RATE_LIMIT_REQUESTS_PER_MINUTE"
    )
    bot_protection_enabled: bool = Field(False, validation_alias="BOT_PROTECTION_ENABLED")
    turnstile_secret_key: Optional[str] = Field(None, validation_alias="TURNSTILE_SECRET_KEY")
    turnstile_expected_hostnames: str = Field("", validation_alias="TURNSTILE_EXPECTED_HOSTNAMES")
    turnstile_expected_action: str = Field(
        "website_form", validation_alias="TURNSTILE_EXPECTED_ACTION"
    )

    # --- Feature flags ---
    feature_ai_intelligence: bool = Field(False, validation_alias="FEATURE_AI_INTELLIGENCE")
    feature_temporal_workflows: bool = Field(True, validation_alias="FEATURE_TEMPORAL_WORKFLOWS")
    feature_gmail_integration: bool = Field(False, validation_alias="FEATURE_GMAIL_INTEGRATION")

    @field_validator("llm_provider", mode="before")
    @classmethod
    def migrate_legacy_stub_setting(cls, value: object) -> object:
        """Map the old local stub name to the explicitly test-only mock."""
        return "mock" if value == "stub" else value

    @model_validator(mode="after")
    def validate_security_settings(self) -> "Settings":
        """Reject unsafe runtime settings before a production process starts."""
        if self.redis_stream_max_deliveries < 1:
            raise ValueError("REDIS_STREAM_MAX_DELIVERIES must be at least 1")
        if self.feature_ai_intelligence and self.llm_provider != "mock":
            raise ValueError(
                "AI intelligence is unavailable until an approved provider is implemented"
            )
        if self.llm_provider == "mock" and self.app_env not in {"local", "test"}:
            raise ValueError("LLM_PROVIDER=mock is restricted to local development and tests")
        origins = [
            origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()
        ]
        if not origins or "*" in origins:
            raise ValueError(
                "CORS_ALLOWED_ORIGINS must contain explicit origins and cannot use '*'"
            )
        for origin in origins:
            parsed_origin = urlsplit(origin)
            if (
                parsed_origin.scheme not in {"http", "https"}
                or not parsed_origin.hostname
                or parsed_origin.path not in {"", "/"}
                or parsed_origin.query
                or parsed_origin.fragment
                or parsed_origin.username
                or parsed_origin.password
            ):
                raise ValueError("CORS_ALLOWED_ORIGINS must contain valid origins only")
        if self.bot_protection_enabled:
            hostnames = [
                hostname.strip().lower().rstrip(".")
                for hostname in self.turnstile_expected_hostnames.split(",")
                if hostname.strip()
            ]
            if not self.turnstile_secret_key:
                raise ValueError("TURNSTILE_SECRET_KEY is required when bot protection is enabled")
            if not hostnames or any("*" in hostname or "/" in hostname for hostname in hostnames):
                raise ValueError("TURNSTILE_EXPECTED_HOSTNAMES must list exact hostnames")
            if not self.turnstile_expected_action or len(self.turnstile_expected_action) > 32:
                raise ValueError("TURNSTILE_EXPECTED_ACTION must be 1 to 32 characters")
        if self.app_env == "production":
            placeholders = {"change-me-in-production", "secret", "changeme"}
            if self.app_debug:
                raise ValueError("APP_DEBUG must be false in production")
            if self.sql_echo:
                raise ValueError("SQL_ECHO must be false in production")
            if self.llm_provider != "disabled" or self.feature_ai_intelligence:
                raise ValueError(
                    "LLM inference must remain disabled in production until separately approved"
                )
            if self.auth_provider != "oidc":
                raise ValueError("AUTH_PROVIDER must be oidc in production")
            if not self.bot_protection_enabled:
                raise ValueError("BOT_PROTECTION_ENABLED must be true in production")
            redis_endpoint = urlsplit(self.redis_url)
            if (
                redis_endpoint.scheme != "rediss"
                or not redis_endpoint.hostname
                or redis_endpoint.hostname.lower() in {"localhost", "127.0.0.1", "::1"}
            ):
                raise ValueError("Production REDIS_URL must use TLS (rediss://)")
            if not self.oidc_issuer or not self.oidc_client_id:
                raise ValueError("OIDC_ISSUER and OIDC_CLIENT_ID are required in production")
            for name, value in (
                ("SECRET_KEY", self.secret_key),
                ("ENCRYPTION_KEY", self.encryption_key),
            ):
                if value.lower() in placeholders or len(value) < 32:
                    raise ValueError(
                        f"{name} must be a unique secret of at least 32 characters in production"
                    )
            if not origins or any(not origin.startswith("https://") for origin in origins):
                raise ValueError("Production CORS origins must use HTTPS")
        elif self.app_env == "staging" and self.auth_provider != "oidc":
            raise ValueError("AUTH_PROVIDER must be oidc outside local development")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
