from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./dev.db"

    session_secret: str = "change-me"
    admin_password: str = "change-me"

    app_base_url: str = "http://127.0.0.1:8000"

    # Email (optional; if not set, links are logged)
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None

    # Turnstile (optional; if not set, captcha is skipped)
    turnstile_secret: str | None = None
    turnstile_sitekey: str | None = None

    # Ingest API auth (optional)
    scraper_ingest_token: str | None = None


settings = Settings()

