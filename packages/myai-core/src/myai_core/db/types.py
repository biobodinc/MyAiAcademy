# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.
"""Column types that survive a round trip through SQLite.

SQLite has no timezone type. ``DateTime(timezone=True)`` writes the offset into the text
it stores but reads the value back *naive*, so a timestamp saved as 22:01 UTC comes out
of the database as a bare 22:01. The API then serialises it with no zone, the UI does
``new Date(value)``, and the browser reads a zone-less string as local time: every date
in the app was out by the person's UTC offset, seven hours in Denver.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import DateTime
from sqlalchemy.engine.interfaces import Dialect
from sqlalchemy.sql.schema import Column
from sqlalchemy.types import TypeDecorator


class UTCDateTime(TypeDecorator[datetime]):
    """A timestamp that is always in UTC, going in and coming out.

    Use this for every datetime column. Storage is unchanged - the underlying type is
    still ``DateTime(timezone=True)`` - so no migration is needed; only what Python sees
    on the way in and out differs.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    @property
    def python_type(self) -> type[datetime]:
        # TypeDecorator does not forward this to its impl; left undefined it raises
        # NotImplementedError, and anything asking a column what it holds gets no answer.
        return datetime

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            # Naive here means a caller forgot ``utcnow()``. Reading it as UTC is a guess,
            # but it is the one the rest of the codebase already makes, and it is far
            # better than letting the database guess instead.
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def is_timestamp_column(column: Column[Any]) -> bool:
    """Whether a column holds a datetime, whatever type class is declaring it.

    Matching on ``DateTime`` is not enough: :class:`UTCDateTime` is a ``TypeDecorator``
    and so is *not* an instance of it. Unwrapping decorators and then asking for the
    Python type keeps this true for any wrapper added later as well.
    """
    type_ = column.type
    while isinstance(type_, TypeDecorator):
        type_ = type_.impl  # the instance the decorator wraps, not the class
    try:
        return issubclass(type_.python_type, datetime)
    except (NotImplementedError, AttributeError):
        return False
