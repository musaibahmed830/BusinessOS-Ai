"""Application configuration (SRS §8.1, §11).

Settings are loaded from environment / .env via pydantic-settings.
Secrets are never embedded in code or mobile binaries (§16.2).
"""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "BusinessOS AI"
    app_env: str = "development"  # development | test | production
    debug: bool = True
    api_v1_prefix: str = "/v1"

    # Database — production must be PostgreSQL (§8.1); tests default to SQLite.
    database_url: str = "sqlite:///./businessos.db"

    # Security (§11)
    secret_key: str = "dev-only-insecure-secret-change-me"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 30
    password_min_length: int = 8
    otp_expire_minutes: int = 10

    # Development convenience: echo the OTP in the response so onboarding can
    # be tested without an SMS/email provider. MUST be false in production.
    dev_otp_echo: bool = True

    cors_origins: list[str] = ["*"]

    log_level: str = "INFO"

    # AI providers (Phase 4 — replaceable adapters, §8.2)
    ai_provider: str = "rule"  # rule | ollama
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    stt_provider: str = "none"  # none | faster_whisper

    @property
    def is_test(self) -> bool:
        return self.app_env == "test"


@lru_cache
def get_settings() -> Settings:
    return Settings()
