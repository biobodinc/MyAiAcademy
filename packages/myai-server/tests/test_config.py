# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.
"""Reading the environment, which is the only place this server's settings come from."""

from __future__ import annotations

from myai_server.config import ServerSettings, normalise_database_url


def test_the_parts_compose_a_url_when_no_whole_one_is_given(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("POSTGRES_HOST", "db.internal")
    monkeypatch.setenv("POSTGRES_PORT", "6543")
    monkeypatch.setenv("POSTGRES_DB", "accounts")
    monkeypatch.setenv("POSTGRES_USER", "svc")
    monkeypatch.setenv("POSTGRES_PASSWORD", "hunter2")

    assert ServerSettings().database_url == "postgresql://svc:hunter2@db.internal:6543/accounts"


def test_a_whole_url_wins_over_the_parts(monkeypatch):
    """A host that injects DATABASE_URL must not be silently overridden by stale parts."""
    monkeypatch.setenv("POSTGRES_HOST", "leftover.example")
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@managed.example:5432/app")

    assert ServerSettings().database_url == "postgresql://u:p@managed.example:5432/app"


def test_the_legacy_scheme_is_renamed(monkeypatch):
    """SQLAlchemy 2 raises on `postgres://`, which several providers still hand out."""
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@managed.example:5432/app")

    assert ServerSettings().database_url.startswith("postgresql://")


def test_an_empty_url_is_not_treated_as_a_url(monkeypatch):
    """An unset variable and one set to the empty string reach us identically on some hosts."""
    monkeypatch.setenv("DATABASE_URL", "   ")
    monkeypatch.setenv("POSTGRES_HOST", "fallback.example")

    assert "fallback.example" in ServerSettings().database_url


def test_normalising_leaves_other_schemes_alone():
    assert normalise_database_url("sqlite://") == "sqlite://"
    assert normalise_database_url("postgresql+psycopg://u@h/d") == "postgresql+psycopg://u@h/d"


def test_cors_origins_split_on_commas(monkeypatch):
    monkeypatch.setenv("MYAI_SERVER_CORS_ORIGINS", "https://a.example, https://b.example")
    assert ServerSettings().cors_origins == ["https://a.example", "https://b.example"]


def test_cors_origins_fall_back_to_local_development(monkeypatch):
    monkeypatch.delenv("MYAI_SERVER_CORS_ORIGINS", raising=False)
    assert ServerSettings().cors_origins == ["http://localhost:3000"]
