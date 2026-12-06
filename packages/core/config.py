"""Application configuration.

Settings are loaded from environment variables via pydantic-settings.
Never hardcode credentials; secrets must come from the environment or a
secrets manager in production.
"""

from functools import lru_cache
from typing import Literal, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """ACLI application settings."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Application ---
    app_name: str = Field("acli", validation_alias="APP_NAME")
    app_env: Literal["local", "staging", "production"] = Field("local", validation_alias="APP_ENV")
    app_debug: bool = Field(True, validation_alias="APP_DEBUG")
    log_level: str = Field("INFO", validation_alias="LOG_LEVEL")

    # --- API ---
    api_host: str = Field("0.0.0.0", validation_alias="API_HOST")
    api_port: int = Field(8000, validation_alias="API_PORT")
    api_version: str = Field("v1", validation_alias="API_VERSION")
    web_url: str = Field("http://localhost:3000", validation_alias="WEB_URL")
    api_url: str = Field("http://localhost:8000", validation_alias="API_URL")

    # --- Database ---
    database_url: str = Field(
        "postgresql+asyncpg://acli:acli_password@localhost:5432/acli",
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

    # --- Temporal ---
    temporal_host: str = Field("localhost", validation_alias="TEMPORAL_HOST")
    temporal_port: int = Field(7233, validation_alias="TEMPORAL_PORT")
    temporal_namespace: str = Field("default", validation_alias="TEMPORAL_NAMESPACE")

    # --- Queue ---
    queue_provider: Literal["local", "sqs"] = Field("local", validation_alias="QUEUE_PROVIDER")
    aws_region: str = Field("us-east-1", validation_alias="AWS_REGION")
    aws_access_key_id: Optional[str] = Field(None, validation_alias="AWS_ACCESS_KEY_ID")
    aws_secret_access_key: Optional[str] = Field(None, validation_alias="AWS_SECRET_ACCESS_KEY")
    sqs_queue_url: Optional[str] = Field(None, validation_alias="SQS_QUEUE_URL")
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

    # --- AI / LLM ---
    llm_provider: Literal["stub", "openai", "anthropic", "azure", "bedrock"] = Field(
        "stub", validation_alias="LLM_PROVIDER"
    )
    llm_model: str = Field("acli-stub-local", validation_alias="LLM_MODEL")
    llm_api_key: Optional[str] = Field(None, validation_alias="LLM_API_KEY")
    llm_base_url: Optional[str] = Field(None, validation_alias="LLM_BASE_URL")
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
    otel_exporter_otlp_endpoint: Optional[str] = Field(None, validation_alias="OTEL_EXPORTER_OTLP_ENDPOINT")

    # --- Tenancy / security ---
    default_organization_slug: str = Field("acli-demo", validation_alias="DEFAULT_ORGANIZATION_SLUG")
    bcrypt_rounds: int = Field(12, validation_alias="BCRYPT_ROUNDS")
    rate_limit_enabled: bool = Field(True, validation_alias="RATE_LIMIT_ENABLED")
    rate_limit_requests_per_minute: int = Field(60, validation_alias="RATE_LIMIT_REQUESTS_PER_MINUTE")

    # --- Feature flags ---
    feature_ai_intelligence: bool = Field(True, validation_alias="FEATURE_AI_INTELLIGENCE")
    feature_temporal_workflows: bool = Field(True, validation_alias="FEATURE_TEMPORAL_WORKFLOWS")
    feature_gmail_integration: bool = Field(False, validation_alias="FEATURE_GMAIL_INTEGRATION")


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()

