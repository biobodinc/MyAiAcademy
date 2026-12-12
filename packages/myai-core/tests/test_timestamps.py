# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.
"""Every timestamp the API hands out must say which zone it is in.

SQLite stores no zone, so a ``DateTime(timezone=True)`` column reads back naive. Those
naive values serialised with no offset, the UI does ``new Date(value)``, and a browser
reads a zone-less string as *local* time - so every date in Activity, Sync, Skills,
Profile and Portable was out by the person's UTC offset. Create responses looked right
only because the value had not been through the database yet.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from fastapi.testclient import TestClient

from myai_core.db.models import AIProfile
from myai_core.db.types import UTCDateTime, is_timestamp_column
from myai_core.profile.identity import new_ai_id

ZONED = re.compile(r"(Z|[+-]\d{2}:\d{2})$")


def _timestamps(value: Any, path: str = "") -> list[tuple[str, str]]:
    """Every string in the payload that looks like a date, with where it came from."""
    found: list[tuple[str, str]] = []
    if isinstance(value, dict):
        for key, item in value.items():
            found += _timestamps(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found += _timestamps(item, f"{path}[{index}]")
    elif isinstance(value, str) and re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", value):
        found.append((path, value))
    return found


def test_every_datetime_column_keeps_its_zone(session: Any) -> None:
    """The round trip itself, with no API in the way."""
    profile = AIProfile(ai_id=new_ai_id(), name="Nova")
    session.add(profile)
    session.commit()
    session.expire_all()  # force a read from the database rather than the identity map

    loaded = session.get(AIProfile, profile.ai_id)
    assert loaded.created_at.tzinfo is not None, "read back naive: the UI will call it local"
    assert loaded.created_at.utcoffset().total_seconds() == 0


def test_a_naive_value_is_stored_as_utc_rather_than_guessed_at(session: Any) -> None:
    profile = AIProfile(ai_id=new_ai_id(), name="Nova")
    # Deliberately naive: this is what a caller that forgot `utcnow()` would write.
    profile.created_at = datetime(2026, 3, 1, 12, 0, 0)
    session.add(profile)
    session.commit()
    session.expire_all()

    loaded = session.get(AIProfile, profile.ai_id)
    assert loaded.created_at == datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC)


def test_every_datetime_column_uses_the_utc_type() -> None:
    """A column added later with a plain ``DateTime`` would reintroduce the bug."""
    from myai_core.db.base import Base

    plain = [
        f"{table.name}.{column.name}"
        for table in Base.metadata.tables.values()
        for column in table.columns
        if is_timestamp_column(column) and not isinstance(column.type, UTCDateTime)
    ]
    assert plain == [], f"these columns will read back naive: {plain}"


def test_list_responses_carry_a_zone(client: TestClient) -> None:
    """The regression, end to end, on the endpoints the tester checked."""
    client.post("/api/profile", json={"name": "Nova"})
    client.post("/api/memory", json={"content": "remember the milk", "category": "fact"})
    client.post("/api/projects", json={"name": "Welsh"})
    client.post("/api/chat/conversations", json={})

    checked = 0
    for path in ("/api/audit", "/api/memory", "/api/projects", "/api/chat/conversations"):
        response = client.get(path)
        assert response.status_code == 200, path
        stamps = _timestamps(response.json(), path)
        assert stamps, f"{path} returned no timestamps to check"
        for where, value in stamps:
            assert ZONED.search(value), f"{where} has no zone: {value!r}"
            checked += 1
    assert checked > 0
