
from datetime import datetime, timezone
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_env: str = "development"

    app_now: datetime = datetime(
        2026, 11, 11, 15, 0, 0, tzinfo=timezone.utc
    )

    company_timezone: str = "America/Chicago"

    database_url: str

    demo_session_secret: str

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
