"""Application settings loaded from environment (12-factor)."""

from functools import lru_cache
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Talking BI"
    debug: bool = False
    api_prefix: str = "/api/v1"

    # Database
    database_url: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/talking_bi",
        description="Async SQLAlchemy URL (asyncpg driver for PostgreSQL).",
    )

    # JWT
    jwt_secret_key: str = Field(default="change-me-in-production-use-openssl-rand-hex-32")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 14

    # Encryption for data source credentials (Fernet key — 32 url-safe base64 bytes)
    fernet_key: str = Field(
        default="VNYCIaIm48d0RulM_xT4jJvvmf5r2PoeudTly1UY8NA=",
        description="Set FERNET_KEY in production. Generate: python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\"",
    )

    # Redis (optional — rate limiting & cache)
    redis_url: Optional[str] = Field(default=None, description="redis://localhost:6379/0")

    # Rate limiting defaults (requests per minute per identity key)
    rate_limit_per_minute: int = 120

    # CORS
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

@lru_cache
def get_settings() -> Settings:
    return Settings()
