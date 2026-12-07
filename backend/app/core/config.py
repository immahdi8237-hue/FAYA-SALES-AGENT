from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(BASE_DIR / ".env"), env_prefix="FAYA_", extra="ignore")

    app_name: str = "FAYA Sales Agent"
    environment: str = "development"
    secret_key: str = "change-me-in-production-please-use-a-long-random-string"
    # Fernet key for credential encryption at rest. If empty, derived from secret_key.
    fernet_key: str = ""

    database_url: str = f"sqlite:///{BASE_DIR / 'data' / 'faya.db'}"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720
    # Both spellings of the dev origin: browsers treat http://127.0.0.1:3000 as a different origin
    # from http://localhost:3000, and a preflight rejection there looks like a dead backend.
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Scheduler
    scheduler_enabled: bool = True
    daily_run_hour: int = 8
    daily_run_minute: int = 0
    timezone: str = "Asia/Tehran"

    # Browser automation
    playwright_headless: bool = True
    browser_profiles_dir: str = str(BASE_DIR / "data" / "browser_profiles")

    # Cost limits (USD)
    daily_ai_cost_limit: float = 20.0
    monthly_ai_cost_limit: float = 400.0

    # App public base url used in notification links
    public_base_url: str = "http://localhost:3000"

    # Where the local FAYA builder agent writes generated project deliverables.
    deliverables_dir: str = str(BASE_DIR / "data" / "deliverables")

    # SMTP (email notifications) — configured via admin panel or env
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "noreply@fayatech.local"
    smtp_tls: bool = True

    # Bootstrap admin (used only by seed when no users exist). The password has no default on
    # purpose: leaving it unset makes seed generate a strong one-time password instead of shipping
    # a guessable shared credential in the repository.
    bootstrap_admin_username: str = "admin"
    bootstrap_admin_password: str = ""
    bootstrap_admin_email: str = "admin@fayatech.local"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

os.makedirs(BASE_DIR / "data", exist_ok=True)
