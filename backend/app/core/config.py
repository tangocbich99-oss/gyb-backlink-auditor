from __future__ import annotations

import os
from pathlib import Path
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


DEFAULT_ROOT_DIR = Path(__file__).resolve().parents[3]
IS_VERCEL = bool(os.getenv("VERCEL"))


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_name: str = "GYB Backlink Auditor"
    app_env: str = "production" if IS_VERCEL else "development"
    log_level: str = "INFO"

    database_url: str = (
        f"sqlite:////tmp/local_dev.db" if IS_VERCEL else f"sqlite:///{DEFAULT_ROOT_DIR / 'local_dev.db'}"
    )
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    config_dir: Path = DEFAULT_ROOT_DIR / "config"
    storage_dir: Path = Path("/tmp/gyb_storage") if IS_VERCEL else DEFAULT_ROOT_DIR / "storage"

    # Cloudflare R2 Object Storage
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket_name: str = ""
    r2_endpoint_url: str = ""

    ai_provider: str = ""
    ai_api_key: str = ""
    ai_monthly_budget_usd: float = 0.0

    cors_origins: str = "*" if IS_VERCEL else "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def r2_enabled(self) -> bool:
        return bool(
            self.r2_account_id
            and self.r2_access_key_id
            and self.r2_secret_access_key
            and self.r2_bucket_name
        )

    @property
    def resolved_r2_endpoint(self) -> str:
        if self.r2_endpoint_url:
            return self.r2_endpoint_url
        if self.r2_account_id:
            return f"https://{self.r2_account_id}.r2.cloudflarestorage.com"
        return ""

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_postgres_driver(cls, v: str) -> str:
        if isinstance(v, str):
            if v.startswith("postgres://"):
                return "postgresql+psycopg://" + v[len("postgres://") :]
            if v.startswith("postgresql://") and "+psycopg" not in v:
                return "postgresql+psycopg://" + v[len("postgresql://") :]
        return v

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
