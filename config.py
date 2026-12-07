from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://nexus:nexus@localhost:5432/nexus"
    readonly_database_url: str = "postgresql+psycopg://nexus_readonly:change-me-readonly@localhost:5432/nexus"

    jwt_secret: str = "dev-only-change-me"
    jwt_expires_minutes: int = 60 * 12

    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 1536

    sql_row_limit: int = 500
    sql_timeout_ms: int = 5000
    max_upload_mb: int = 20


@lru_cache
def get_settings() -> Settings:
    return Settings()


PLACEHOLDER_PREFIXES = ("replace-with", "dev-only")
MIN_SECRET_LENGTH = 32


def validate_jwt_secret(secret: str) -> None:
    """Refuse to run with a missing, placeholder, or weak signing secret."""
    if not secret or len(secret) < MIN_SECRET_LENGTH or secret.startswith(PLACEHOLDER_PREFIXES):
        raise ValueError(
            "JWT_SECRET is missing, a placeholder, or shorter than 32 characters. "
            "Generate one with: python -c \"import secrets; print(secrets.token_urlsafe(48))\""
        )
