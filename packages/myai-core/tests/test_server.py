# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.
import json
import os
import socket
import threading
from pathlib import Path

import pytest

from myai_core.paths import AppPaths
from myai_core.security.local_token import load_or_create_token
from myai_core.server import (
    READY_PREFIX,
    announce_when_started,
    choose_port,
    exit_when_stdin_closes,
    ready_line,
    remove_discovery_file,
    stdin_is_a_pipe,
    write_discovery_file,
)


def test_choose_port_falls_back_when_busy() -> None:
    with socket.socket() as blocker:
        blocker.bind(("127.0.0.1", 0))
        busy = blocker.getsockname()[1]
        chosen = choose_port("127.0.0.1", busy)
        assert chosen != busy
        assert 1024 <= chosen <= 65535


def test_discovery_file_has_no_secret(tmp_path: Path) -> None:
    paths = AppPaths(tmp_path).ensure()
    write_discovery_file(paths, "127.0.0.1", 41337)
    data = json.loads(paths.discovery_file.read_text(encoding="utf-8"))
    assert data["api_base"] == "http://127.0.0.1:41337/api"
    assert "token" not in json.dumps(data).lower()
    remove_discovery_file(paths)
    assert not paths.discovery_file.exists()


def test_ready_line_is_parseable_and_secret_free(tmp_path: Path) -> None:
    paths = AppPaths(tmp_path).ensure()
    token = load_or_create_token(paths.token_file)
    line = ready_line(paths, "127.0.0.1", 41337)
    assert line.startswith(READY_PREFIX)
    payload = json.loads(line[len(READY_PREFIX) :])
    assert payload["base_url"] == "http://127.0.0.1:41337"
    assert payload["data_dir"] == str(paths.data_dir)
    assert payload["token_file"].endswith("local-api.token")
    assert token not in line  # the shell reads the token from the file, never from stdout


class _FakeServer:
    def __init__(self, *, started_after: int) -> None:
        self.started = False
        self.should_exit = False
        self._polls = started_after

    def __getattribute__(self, name: str) -> object:
        if name == "started":
            polls = object.__getattribute__(self, "_polls")
            if polls <= 0:
                return True
            object.__setattr__(self, "_polls", polls - 1)
            return False
        return object.__getattribute__(self, name)


def test_announce_waits_for_bind(capsys: pytest.CaptureFixture[str]) -> None:
    server = _FakeServer(started_after=3)
    assert announce_when_started(server, "READY", poll=0.001)
    assert capsys.readouterr().out.strip() == "READY"


def test_announce_gives_up_on_exit_or_timeout(capsys: pytest.CaptureFixture[str]) -> None:
    exiting = _FakeServer(started_after=10**6)
    exiting.should_exit = True
    assert not announce_when_started(exiting, "READY", poll=0.001)
    never = _FakeServer(started_after=10**6)
    assert not announce_when_started(never, "READY", timeout=0.02, poll=0.001)
    assert capsys.readouterr().out == ""


def test_a_pipe_is_recognised_and_other_kinds_of_stdin_are_not() -> None:
    """Only a pipe means "a parent is holding the other end of this"."""
    read_fd, write_fd = os.pipe()
    with (
        os.fdopen(read_fd) as pipe,
        os.fdopen(write_fd, "w"),
        Path(os.devnull).open() as devnull,
    ):
        assert stdin_is_a_pipe(pipe)
        # The one that matters: `< /dev/null` is a character device at end-of-file from the
        # very first read, so arming the watchdog on it would stop the service immediately.
        assert not stdin_is_a_pipe(devnull)


def test_a_file_is_not_mistaken_for_a_pipe(tmp_path: Path) -> None:
    path = tmp_path / "input.txt"
    path.write_text("")
    with path.open() as handle:
        assert not stdin_is_a_pipe(handle)


def test_no_usable_stdin_leaves_the_watchdog_disarmed() -> None:
    """A GUI launch can hand us a closed or absent descriptor. That is not a parent."""

    class Closed:
        def fileno(self) -> int:
            raise ValueError("I/O operation on closed file")

    class Nothing:
        pass

    assert not stdin_is_a_pipe(Closed())  # type: ignore[arg-type]
    assert not stdin_is_a_pipe(Nothing())  # type: ignore[arg-type]


def test_the_server_keeps_running_until_the_pipe_closes() -> None:
    """The whole point: still running while the parent holds the pipe, stopped once it lets go.

    A test that only closed the pipe first would pass even if the helper never read at all.
    """
    server = _FakeServer(started_after=0)
    read_fd, write_fd = os.pipe()
    with os.fdopen(read_fd) as pipe:
        watcher = threading.Thread(target=exit_when_stdin_closes, args=(server, pipe), daemon=True)
        with os.fdopen(write_fd, "w") as writer:
            watcher.start()
            writer.write("the shell writes nothing down it, but it is holding the other end\n")
            writer.flush()
            watcher.join(timeout=0.2)
            assert watcher.is_alive(), "stopped the service while the parent was still running"
            assert not server.should_exit
        # Leaving the block closes the write end, which is what the app exiting looks like.
        watcher.join(timeout=5)
        assert not watcher.is_alive()
        assert server.should_exit


def test_a_broken_pipe_stops_the_server_too() -> None:
    """Losing the ability to read the pipe means the same thing as the pipe ending."""
    server = _FakeServer(started_after=0)
    read_fd, write_fd = os.pipe()
    os.close(write_fd)
    with os.fdopen(read_fd) as pipe:
        pass
    exit_when_stdin_closes(server, pipe)
    assert server.should_exit
