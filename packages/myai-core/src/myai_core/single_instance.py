# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.
"""One service per data directory.

Two copies of the service on one data folder corrupt each other's work: they share a
SQLite file, a Knowledge index and a storage root, and the second one to start rewrites
``local-api.json`` so the app talks to it instead - leaving the first running, invisible,
still holding its port. The desktop shell stops a second *app* from starting
(``tauri-plugin-single-instance``), but the service is also launched directly, by the CLI
and in development, so the guarantee has to live here as well.

The lock is advisory and held by the operating system against an open file descriptor, so
it is released however the process dies, including a kill, a crash or a power cut. That
matters more than it sounds: a lock recorded *in* a file, as a pid, outlives the crash
that stranded it and locks the person out of their own app.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from types import TracebackType

log = logging.getLogger(__name__)

LOCK_FILE_NAME = "service.lock"


class AlreadyRunningError(RuntimeError):
    """Another service already holds this data directory."""


class DataDirectoryLock:
    """An exclusive, non-blocking lock on one data directory.

    Used as a context manager. The file descriptor is deliberately kept open for the
    whole life of the service: closing it is what releases the lock.
    """

    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / LOCK_FILE_NAME
        self._fd: int | None = None

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            _lock(fd)
        except OSError as error:
            os.close(fd)
            raise AlreadyRunningError(
                f"Another MyAI service is already using {self.path.parent}. "
                "Close the running copy of MyAI Academy first, or start this one with "
                "--data-dir pointing somewhere else."
            ) from error
        self._fd = fd
        os.truncate(fd, 0)
        os.write(fd, f"{os.getpid()}\n".encode())
        # The pid is written for a human reading the file, never read back to decide
        # whether the lock is held: a stale pid can belong to an unrelated process.
        os.fsync(fd)

    def release(self) -> None:
        if self._fd is None:
            return
        fd, self._fd = self._fd, None
        try:
            _unlock(fd)
        except OSError as error:  # pragma: no cover - the close below releases it anyway
            log.debug("Unlocking %s failed (%s); closing it releases the lock.", self.path, error)
        os.close(fd)

    def __enter__(self) -> DataDirectoryLock:
        self.acquire()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.release()


if sys.platform == "win32":  # pragma: no cover - exercised on Windows only

    def _lock(fd: int) -> None:
        import msvcrt

        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)

    def _unlock(fd: int) -> None:
        import msvcrt

        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

else:

    def _lock(fd: int) -> None:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock(fd: int) -> None:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_UN)
