from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Application settings loaded from backend/.env or environment variables."""

    app_name: str = "Khelpulse Sports Intelligence Platform API"
    app_env: str = "development"
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_database: str = "sports_intelligence_platform"
    mongodb_raw_athletes_collection: str = "raw_athletes"
    postgresql_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/sports_intelligence_platform"

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
