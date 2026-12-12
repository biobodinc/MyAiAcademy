# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.
"""Server settings, all of them from the environment.

Nothing here has a secret as a default. A missing password gives an empty string and a
connection that fails loudly, which is the right outcome — a default that happens to work
locally is how a development credential ends up in production.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _origins() -> list[str]:
    raw = os.getenv("MYAI_SERVER_CORS_ORIGINS", "")
    return [item.strip() for item in raw.split(",") if item.strip()] or ["http://localhost:3000"]


def normalise_database_url(url: str) -> str:
    """Make a provider-supplied URL one SQLAlchemy will accept.

    Managed Postgres is handed over as a single URL, and a good share of providers still
    write the scheme `postgres://`. SQLAlchemy 2 removed that alias and raises on it, so a
    perfectly correct connection string from the host's own dashboard fails at start-up with
    an error about a dialect nobody chose. One rename is cheaper than that conversation.
    """
    if url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://") :]
    return url


@dataclass(frozen=True, slots=True)
class ServerSettings:
    database_url_override: str = field(
        default_factory=lambda: normalise_database_url(os.getenv("DATABASE_URL", "").strip())
    )
    """A whole connection URL, which wins over the five parts below when it is set.

    `DATABASE_URL` rather than a `MYAI_`-prefixed name on purpose: it is what every managed
    Postgres injects into a service without being asked — Neon, Supabase, Render, Railway,
    Fly — so honouring it means a deployment needs no translation step, and a translation
    step done by hand is a password pasted into five boxes.
    """

    postgres_host: str = field(default_factory=lambda: os.getenv("POSTGRES_HOST", "localhost"))
    postgres_port: str = field(default_factory=lambda: os.getenv("POSTGRES_PORT", "5432"))
    postgres_db: str = field(default_factory=lambda: os.getenv("POSTGRES_DB", "myai_academy"))
    postgres_user: str = field(default_factory=lambda: os.getenv("POSTGRES_USER", "postgres"))
    postgres_password: str = field(default_factory=lambda: os.getenv("POSTGRES_PASSWORD", ""))

    base_url: str = field(
        default_factory=lambda: os.getenv("MYAI_SERVER_BASE_URL", "http://localhost:3000")
    )
    """Where the website lives. Verification and password-reset links are built against this.

    Getting it wrong is not a cosmetic problem: every link this server mails points at it, so
    a deployment still carrying the localhost default sends out links nobody can follow.
    """

    cors_origins: list[str] = field(default_factory=_origins)

    @property
    def database_url(self) -> str:
        if self.database_url_override:
            return self.database_url_override
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )
