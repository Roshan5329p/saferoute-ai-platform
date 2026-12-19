"""Unit tests for Settings.DATABASE_URL normalization (Supabase Session Pooler & SQLite)."""

from __future__ import annotations

from app.core.config import Settings


def test_raw_supabase_session_pooler_uri_normalized() -> None:
    raw = (
        "  postgresql://postgres.mewvgbnbyhxstpmwpfeb:p%40ss"
        "@aws-1-ap-south-1.pooler.supabase.com:5432/postgres  "
    )
    settings = Settings(DATABASE_URL=raw)
    assert settings.DATABASE_URL == (
        "postgresql+psycopg://postgres.mewvgbnbyhxstpmwpfeb:p%40ss"
        "@aws-1-ap-south-1.pooler.supabase.com:5432/postgres?sslmode=require"
    )
    assert settings.is_postgres is True


def test_already_normalized_supabase_uri_unchanged() -> None:
    url = (
        "postgresql+psycopg://postgres.mewvgbnbyhxstpmwpfeb:p%40ss"
        "@aws-1-ap-south-1.pooler.supabase.com:5432/postgres?sslmode=require"
    )
    settings = Settings(DATABASE_URL=url)
    assert settings.DATABASE_URL == url
    assert settings.DATABASE_URL.count("sslmode=") == 1


def test_supabase_uri_with_existing_query_appends_sslmode() -> None:
    raw = (
        "postgres://postgres.mewvgbnbyhxstpmwpfeb:secret"
        "@aws-1-ap-south-1.pooler.supabase.com:5432/postgres?application_name=saferoute"
    )
    settings = Settings(DATABASE_URL=raw)
    assert settings.DATABASE_URL == (
        "postgresql+psycopg://postgres.mewvgbnbyhxstpmwpfeb:secret"
        "@aws-1-ap-south-1.pooler.supabase.com:5432/postgres"
        "?application_name=saferoute&sslmode=require"
    )


def test_sqlite_default_url_unchanged() -> None:
    sqlite_url = "sqlite:///C:/tmp/saferoute_test.db"
    settings = Settings(DATABASE_URL=sqlite_url)
    assert settings.DATABASE_URL == sqlite_url
    assert settings.is_postgres is False
