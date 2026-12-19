"""Application settings loaded via pydantic-settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_ROOT.parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "SafeRoute AI API"
    APP_VERSION: str = "1.0.0"
    ENV: str = "development"

    DATABASE_URL: str = f"sqlite:///{(BACKEND_ROOT / 'saferoute_local.db').as_posix()}"

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def _normalize_database_url(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        url = value.strip()
        if url.startswith("postgres://"):
            url = "postgresql+psycopg://" + url[len("postgres://") :]
        elif url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://") :]
        if ("supabase.co" in url or "supabase.com" in url) and "sslmode=" not in url:
            sep = "&" if "?" in url else "?"
            url = f"{url}{sep}sslmode=require"
        return url

    JWT_SECRET_KEY: str = "saferoute-local-dev-secret-change-in-production-32b"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    PROD_WEB_ORIGIN: str = "https://saferoute-ai.pages.dev"
    ORS_API_KEY: str = ""
    TOMTOM_API_KEY: str = ""

    ML_ARTIFACT_PATH: str = str(REPO_ROOT / "ml" / "artifacts" / "severity_pipeline_v2.joblib")
    ML_METRICS_PATH: str = str(REPO_ROOT / "ml" / "artifacts" / "metrics_v2.json")
    TN_MACRO_CONTEXT_PATH: str = str(REPO_ROOT / "ml" / "artifacts" / "tn_macro_context.json")
    OSM_CORRIDORS_PATH: str = str(BACKEND_ROOT / "data" / "osm_tn_corridors.json")

    SEED_DEMO_ACCOUNTS: bool = True

    @property
    def is_postgres(self) -> bool:
        return self.DATABASE_URL.startswith("postgresql")

    @property
    def cors_origins(self) -> list[str]:
        origins = [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
        ]
        if self.PROD_WEB_ORIGIN and self.PROD_WEB_ORIGIN not in origins:
            origins.append(self.PROD_WEB_ORIGIN.rstrip("/"))
        return origins


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
