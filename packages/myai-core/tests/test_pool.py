# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.
"""The connection pool must never be the reason the app stops answering.

Starlette runs sync routes and sync dependencies on a threadpool of 40, and FastAPI
keeps a request's dependencies alive until its response has been fully sent. A route
that waits on something slow while holding a pooled connection - a streaming reply, a
benchmark - therefore pins that connection for the whole wait, and a handful of them
starve every other request. That looked to testers like the entire app freezing.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest
import uvicorn

from myai_core.api.app import create_app
from myai_core.config import CoreSettings
from myai_core.db.base import CONNECTION_POOL_SIZE, make_engine
from myai_core.db.models import InstalledModel
from myai_core.models.provider import ChatMessage, GenerationChunk, GenerationOptions
from myai_core.paths import AppPaths
from myai_core.server import choose_port

STARLETTE_THREADPOOL = 40
"""AnyIO's default worker-thread count, which is what serves sync routes."""


class SlowProvider:
    """Generates for far longer than any request should hold a connection."""

    id = "slow"

    def __init__(self) -> None:
        self._model: str | None = None

    def availability(self) -> tuple[bool, str]:
        return True, "slow test provider"

    def load(self, model_path: Path, config: object) -> None:
        self._model = getattr(config, "model_id", "m")

    def unload(self) -> None:
        self._model = None

    def loaded_model_id(self) -> str | None:
        return self._model

    def backend_name(self) -> str | None:
        return "cpu"

    def generate(
        self, messages: list[ChatMessage], options: GenerationOptions
    ) -> Iterator[GenerationChunk]:
        for i in range(400):
            time.sleep(0.05)
            yield GenerationChunk(text=f"w{i} ")
        yield GenerationChunk(done=True, finish_reason="stop")


def test_the_pool_is_larger_than_the_threadpool_that_draws_on_it(tmp_path: Path) -> None:
    """A pool smaller than the threadpool makes stalls a matter of load alone."""
    paths = AppPaths(tmp_path / "data").ensure()
    pool = make_engine(paths.database_file).pool
    # No public accessor for the overflow allowance.
    capacity = pool.size() + pool._max_overflow
    assert capacity == CONNECTION_POOL_SIZE
    assert capacity > STARLETTE_THREADPOOL


@pytest.fixture
def live(tmp_path: Path) -> Iterator[tuple[httpx.Client, uvicorn.Server, object]]:
    paths = AppPaths(tmp_path / "data").ensure()
    port = choose_port("127.0.0.1", 41910)
    app = create_app(CoreSettings(port=port), paths, token="t", provider=SlowProvider())
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    client = httpx.Client(
        base_url=f"http://127.0.0.1:{port}", headers={"Authorization": "Bearer t"}, timeout=30
    )
    client.post("/api/profile", json={"name": "Nova"})
    client.put("/api/storage/root", json={"root_path": str(tmp_path / "MyAI")})
    model_file = tmp_path / "MyAI" / "Models" / "m.gguf"
    model_file.parent.mkdir(parents=True, exist_ok=True)
    model_file.write_bytes(b"x")
    with app.state.core.session_factory() as session:
        session.add(
            InstalledModel(
                id="m",
                display_name="m",
                family="f",
                file_path=str(model_file),
                size_bytes=1,
                license_id="l",
            )
        )
        session.commit()
    client.post("/api/models/active", json={"model_id": "m"})
    try:
        yield client, server, app.state.core.engine.pool
    finally:
        client.close()
        server.should_exit = True
        thread.join(timeout=5)


def test_sixty_parallel_reads_all_answer_promptly(
    live: tuple[httpx.Client, uvicorn.Server, object],
) -> None:
    """Ordinary reads must not queue behind each other (spec: the UI polls constantly)."""
    client, _server, _pool = live
    paths = ["/api/status", "/api/memory", "/api/preferences", "/api/profile", "/api/skills"]
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=60) as pool:
        sent = [pool.submit(client.get, paths[i % len(paths)]) for i in range(60)]
        codes = [future.result() for future in sent]
    elapsed = time.monotonic() - started
    assert [r.status_code for r in codes] == [200] * 60
    assert elapsed < 5, f"60 parallel reads took {elapsed:.1f}s"


def test_a_reply_in_flight_holds_no_database_connection(
    live: tuple[httpx.Client, uvicorn.Server, object],
) -> None:
    """The regression: streams used to pin a connection each for the whole reply.

    With the pool's 15 connections gone, an ordinary read waited the full 30-second
    ``pool_timeout`` before failing. Replies are slow by nature, so the only safe
    answer is to hold no connection while one is in flight.
    """
    client, _server, pool = live
    base_url = str(client.base_url)
    headers = dict(client.headers)
    streams = 16
    conversations = [
        client.post("/api/chat/conversations", json={}).json()["id"] for _ in range(streams)
    ]
    stop = threading.Event()
    reading = threading.Semaphore(0)

    def hold(conversation_id: str) -> None:
        with httpx.Client(base_url=base_url, headers=headers, timeout=60) as held:
            url = f"/api/chat/conversations/{conversation_id}/messages"
            with held.stream("POST", url, json={"content": "hi"}) as response:
                for line in response.iter_lines():
                    if line.startswith("event: delta"):
                        reading.release()
                        break
                stop.wait(20)  # stay connected, with the reply still generating

    holders = [threading.Thread(target=hold, args=(c,), daemon=True) for c in conversations]
    try:
        for holder in holders:
            holder.start()
        for _ in range(streams):  # every stream has produced at least one token
            assert reading.acquire(timeout=30), "a stream never started generating"

        assert pool.checkedout() == 0, (
            f"{pool.checkedout()} connections pinned while {streams} replies are in flight"
        )
        started = time.monotonic()
        response = client.get("/api/memory")
        elapsed = time.monotonic() - started
        assert response.status_code == 200
        assert elapsed < 2, f"a read waited {elapsed:.1f}s behind the replies"
    finally:
        stop.set()
        for holder in holders:
            holder.join(timeout=10)
