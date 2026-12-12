# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.
"""Process entry point: pick a loopback port, write the discovery file, run uvicorn."""

from __future__ import annotations

import argparse
import json
import logging
import os
import socket
import stat
import sys
import threading
import time
from pathlib import Path
from typing import IO, Protocol

import uvicorn

from myai_core import __version__
from myai_core.api.app import create_app
from myai_core.config import CoreSettings
from myai_core.paths import AppPaths, resolve_app_paths
from myai_core.single_instance import AlreadyRunningError, DataDirectoryLock
from myai_core.skills.sandbox import SANDBOX_FLAG, harness_main

EXIT_ALREADY_RUNNING = 3
"""Exit code the shell can tell apart from a crash."""

log = logging.getLogger("myai_core.server")


def _port_is_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((host, port))
        except OSError:
            return False
    return True


def choose_port(host: str, preferred: int) -> int:
    if _port_is_free(host, preferred):
        return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def write_discovery_file(paths: AppPaths, host: str, port: int) -> None:
    """Tell local clients (desktop shell, CLI) where the service is.

    Contains no secret: the token lives in its own owner-only file. A client must read
    both, so a process that can read this file but not the token still cannot call the
    API.
    """
    payload = {
        "host": host,
        "port": port,
        "pid": os.getpid(),
        "version": __version__,
        "api_base": f"http://{host}:{port}/api",
    }
    tmp = paths.discovery_file.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp.replace(paths.discovery_file)


def remove_discovery_file(paths: AppPaths) -> None:
    paths.discovery_file.unlink(missing_ok=True)


READY_PREFIX = "MYAI_CORE_READY "
"""A supervising process (the desktop shell) reads this single stdout line to learn where
the service listens and where its data directory is, instead of re-implementing the
platform data-dir convention in another language."""


def ready_line(paths: AppPaths, host: str, port: int) -> str:
    payload = {
        "api_base": f"http://{host}:{port}/api",
        "base_url": f"http://{host}:{port}",
        "data_dir": str(paths.data_dir),
        "token_file": str(paths.token_file),
        "pid": os.getpid(),
        "version": __version__,
    }
    return READY_PREFIX + json.dumps(payload)


def main(argv: list[str] | None = None) -> None:
    args_in = sys.argv[1:] if argv is None else argv
    if args_in[:1] == [SANDBOX_FLAG]:
        # Frozen builds re-execute themselves to grade benchmark code (skills/sandbox.py).
        raise SystemExit(harness_main())
    parser = argparse.ArgumentParser(prog="myai-core", description="MyAI Academy local service")
    parser.add_argument(
        "--data-dir", type=Path, default=None, help="Override the app data directory."
    )
    parser.add_argument("--port", type=int, default=None, help="Preferred loopback port.")
    parser.add_argument("--log-level", default=None)
    parser.add_argument("--version", action="version", version=f"myai-core {__version__}")
    args = parser.parse_args(argv)

    overrides: dict[str, object] = {}
    if args.port is not None:
        overrides["port"] = args.port
    if args.log_level:
        overrides["log_level"] = args.log_level
    settings = CoreSettings(**overrides)  # type: ignore[arg-type]
    paths = resolve_app_paths(args.data_dir).ensure()

    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    # Claim the data directory before anything is written to it. A second service on the
    # same folder shares its database, its Knowledge index and its storage root, and
    # rewrites the discovery file so the app talks to the newcomer while the first copy
    # keeps running, unseen, on the port the app has just stopped using.
    lock = DataDirectoryLock(paths.data_dir)
    try:
        lock.acquire()
    except AlreadyRunningError as error:
        # basicConfig above already points logging at stderr, which is where the shell
        # reads the service's output from, so logging it is enough to be seen.
        log.error("%s", error)
        raise SystemExit(EXIT_ALREADY_RUNNING) from error

    port = choose_port(settings.host, settings.port)
    app = create_app(settings, paths)
    write_discovery_file(paths, settings.host, port)
    log.info("Listening on http://%s:%d (loopback only)", settings.host, port)
    server = uvicorn.Server(
        uvicorn.Config(
            app, host=settings.host, port=port, log_level=settings.log_level, access_log=False
        )
    )
    announcer = threading.Thread(
        target=announce_when_started,
        args=(server, ready_line(paths, settings.host, port)),
        name="myai-core-announce",
        daemon=True,
    )
    announcer.start()

    if stdin_is_a_pipe():
        threading.Thread(
            target=exit_when_stdin_closes,
            args=(server,),
            name="myai-core-parent-watch",
            daemon=True,
        ).start()

    try:
        server.run()
    finally:
        remove_discovery_file(paths)
        lock.release()


class _Startable(Protocol):
    started: bool
    should_exit: bool


def stdin_is_a_pipe(stream: IO[str] | None = None) -> bool:
    """Whether stdin is a pipe from a parent that will close it when it goes.

    Deliberately narrow. The watchdog below stops the service the moment stdin reaches
    end-of-file, which is right when the parent is the desktop shell and wrong almost
    everywhere else: redirected from `/dev/null` — a character device — EOF arrives
    instantly and the service would exit before it finished starting; from a terminal,
    a stray Ctrl-D would stop it. A FIFO is the one case that actually means "somebody is
    holding the other end of this, and when they let go I should stop".
    """
    stream = sys.stdin if stream is None else stream
    try:
        return stat.S_ISFIFO(os.fstat(stream.fileno()).st_mode)
    except (OSError, ValueError, AttributeError):
        # No stdin at all (a GUI launch on Windows, a closed descriptor). Nothing to watch.
        return False


def exit_when_stdin_closes(server: _Startable, stream: IO[str] | None = None) -> None:
    """Stop the server once the parent closes our stdin.

    This is how the service avoids outliving the app that started it. PyInstaller's
    `--onefile` build is really two processes — a bootloader and the Python child it
    unpacks — and the shell only has a handle on the first, so killing it leaves the child
    running: still holding the port, the SQLite file and its unpacked temp directory, and
    still answering requests. The next launch then fails to bind, for reasons that look
    nothing like the cause.

    Reading stdin sidesteps the process tree entirely. The pipe reaches end-of-file when
    the shell lets go of its end, whichever half of the pair is still alive to notice.
    """
    stream = sys.stdin if stream is None else stream
    try:
        stream.read()
    except Exception as error:
        # A broken pipe is this watchdog's signal, not a fault: the parent going away
        # mid-read is exactly the case we are waiting for. Anything else that can break a
        # read on an inherited descriptor means the same thing - we can no longer tell
        # whether the parent is alive, so the safe reading is that it is not.
        log.debug("Reading stdin failed (%s). Treating it as the parent going away.", error)
    log.info("stdin closed: the process that started this service has gone. Stopping.")
    server.should_exit = True


def announce_when_started(
    server: _Startable, line: str, *, timeout: float = 60.0, poll: float = 0.05
) -> bool:
    """Print ``line`` once the socket is actually accepting connections.

    uvicorn runs the ASGI lifespan (our migrations) *before* binding, so announcing
    earlier would let a fast client connect and be refused. Returns whether the line
    was printed.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if server.should_exit:
            return False
        if server.started:
            print(line, flush=True)  # noqa: T201 - protocol, not logging
            return True
        time.sleep(poll)
    return False


if __name__ == "__main__":
    main()
