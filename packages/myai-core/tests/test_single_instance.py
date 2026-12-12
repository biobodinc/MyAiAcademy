# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.
"""Two services on one data directory share a database and fight over the discovery file.

The second one to start wins the app's attention while the first keeps running unseen, so
the second must refuse to start instead.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from myai_core.server import EXIT_ALREADY_RUNNING
from myai_core.single_instance import (
    LOCK_FILE_NAME,
    AlreadyRunningError,
    DataDirectoryLock,
)


def test_a_second_lock_on_the_same_directory_is_refused(tmp_path: Path) -> None:
    with DataDirectoryLock(tmp_path):
        with pytest.raises(AlreadyRunningError) as caught:
            DataDirectoryLock(tmp_path).acquire()
        assert str(tmp_path) in str(caught.value)


def test_releasing_lets_the_next_one_in(tmp_path: Path) -> None:
    """A clean shutdown must not leave the person locked out of their own data."""
    with DataDirectoryLock(tmp_path):
        pass
    with DataDirectoryLock(tmp_path):  # no exception
        pass


def test_a_different_directory_is_not_blocked(tmp_path: Path) -> None:
    with DataDirectoryLock(tmp_path / "one"), DataDirectoryLock(tmp_path / "two"):
        pass


def test_the_lock_file_records_the_holder_for_a_human_to_read(tmp_path: Path) -> None:
    with DataDirectoryLock(tmp_path) as lock:
        assert lock.path.name == LOCK_FILE_NAME
        assert lock.path.read_text().strip() == str(os.getpid())


def test_a_killed_service_does_not_lock_the_directory_forever(tmp_path: Path) -> None:
    """The regression that a pid file would reintroduce.

    The lock is held by the operating system against an open descriptor, so a kill -9,
    a crash or a power cut releases it. A pid written into a file does not.
    """
    src = Path(__file__).resolve().parents[1] / "src"
    code = (
        "import sys, time, pathlib;"
        f"sys.path.insert(0, {str(src)!r});"
        "from myai_core.single_instance import DataDirectoryLock;"
        f"DataDirectoryLock(pathlib.Path({str(tmp_path)!r})).acquire();"
        "print('held', flush=True);"
        "time.sleep(60)"
    )
    holder = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout is not None
        assert holder.stdout.readline().strip() == "held"
        with pytest.raises(AlreadyRunningError):
            DataDirectoryLock(tmp_path).acquire()
        holder.kill()
        holder.wait(timeout=10)
    finally:
        if holder.poll() is None:  # pragma: no cover - only on an unexpected failure
            holder.kill()
            holder.wait(timeout=10)

    for _ in range(50):  # the kernel drops the lock as the process is reaped
        try:
            with DataDirectoryLock(tmp_path):
                return
        except AlreadyRunningError:  # pragma: no cover - timing only
            time.sleep(0.1)
    pytest.fail("the lock outlived the process that held it")


def test_the_exit_code_tells_this_apart_from_a_crash() -> None:
    assert EXIT_ALREADY_RUNNING not in (0, 1, 2)
