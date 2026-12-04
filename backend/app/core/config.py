"""Configuration centralisée (variables d'environnement / fichier .env)."""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent
# Permet d'importer le paquet `ml` (pipeline ML partagé) depuis le backend.
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

INSECURE_DEFAULT_KEY = "dev-only-change-me-please-use-a-long-random-secret"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
                                      env_file_encoding="utf-8", extra="ignore")

    app_name: str = "FraudShield"
    app_env: str = "development"  # development | test | production
    secret_key: str = INSECURE_DEFAULT_KEY
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'fraudshield.db').as_posix()}"
    cors_origins: str = "http://localhost:5173,http://localhost:8000"
    frontend_url: str = "http://localhost:5173"
    frontend_dist: str = str(ROOT_DIR / "frontend" / "dist")
    model_artifacts_dir: str = str(ROOT_DIR / "ml" / "artifacts")

    auto_migrate: bool = True
    seed_demo_data: bool = False
    demo_password: str = "FraudShield#2026"
    enable_background_jobs: bool = True

    max_upload_mb: int = 5
    max_import_rows: int = 200_000
    async_import_threshold: int = 2000
    history_days: int = 60

    login_max_attempts: int = 5
    lockout_minutes: int = 15
    rate_limit_login_per_minute: int = 20
    reset_token_minutes: int = 30

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "no-reply@fraudshield.local"
    log_level: str = "INFO"

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def email_enabled(self) -> bool:
        return bool(self.smtp_host)


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.is_production and (s.secret_key == INSECURE_DEFAULT_KEY or len(s.secret_key) < 32):
        raise RuntimeError("SECRET_KEY must be set to a random value (>= 32 chars) in production.")
    return s
