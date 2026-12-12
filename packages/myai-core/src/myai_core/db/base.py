# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.
"""Engine, session factory and declarative base."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    return datetime.now(tz=UTC)


CONNECTION_POOL_SIZE = 64
"""Comfortably above Starlette's 40-thread pool plus background jobs and streams."""


def make_engine(database_file: Path | str) -> Engine:
    """Create a SQLite engine with sane durability/concurrency pragmas.

    * WAL journal: readers do not block the writer (the UI polls while jobs write).
    * ``synchronous=NORMAL``: safe with WAL, far fewer fsyncs than FULL.
    * ``foreign_keys=ON``: SQLite disables FK enforcement per-connection by default.
    """
    if database_file == ":memory:":
        url = "sqlite+pysqlite:///:memory:"
        engine = create_engine(url, future=True)
    else:
        url = f"sqlite+pysqlite:///{Path(database_file)}"
        # The pool must be bigger than every thread that can ask for a connection at
        # once, or a request waits ``pool_timeout`` seconds and then fails. Starlette
        # runs sync routes and sync dependencies on an AnyIO threadpool of 40, and job
        # workers and streaming replies take connections on top of that, so the default
        # QueuePool (5 + 10 overflow) is far too small. SQLite connections are cheap;
        # the cap is here only to turn a leak into a prompt error instead of a stall,
        # which is also why the timeout is short.
        engine = create_engine(
            url, future=True, pool_size=CONNECTION_POOL_SIZE, max_overflow=0, pool_timeout=10
        )

    @event.listens_for(engine, "connect")
    def _set_pragmas(dbapi_connection: object, _record: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        if database_file != ":memory:":
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()

    return engine


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)


@contextmanager
def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    """Transactional scope: commit on success, roll back on error."""
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
