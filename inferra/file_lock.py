"""The lock that Inferra's app and its project command share, so two programs never change one file at once.

Each holder locks byte 0 of the file .inferra.lock: the project folder's for a project file, the data folder's
for giving new project codes. The operating system frees the lock when its holder's process ends, even after
a crash, so a lock never needs clearing. The lock file itself is never deleted, because deleting it while
another program opens it could let two holders in.
"""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

LOCK_NAME = ".inferra.lock"
DATA_FOLDER = "The data folder"  # what a lock on the data folder guards, as its timeout message names it
WAIT_SECONDS = 10.0  # how long a writer waits for the other program before it gives up
TRY_SECONDS = 0.1  # how often a waiting writer tries the lock again
_FLAGS = os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0)

if os.name == "nt":
    import msvcrt

    def _try_lock(descriptor: int) -> bool:
        """Lock byte 0 without waiting; False when another handle holds it, in this process or another."""
        os.lseek(descriptor, 0, os.SEEK_SET)
        try:
            msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True

    def _unlock(descriptor: int) -> None:
        """Let go of byte 0."""
        os.lseek(descriptor, 0, os.SEEK_SET)
        msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def _try_lock(descriptor: int) -> bool:
        """Lock the file without waiting; False when another handle holds it.

        flock, not lockf, so two handles in one process also exclude each other.
        """
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return False
        return True

    def _unlock(descriptor: int) -> None:
        """Let go of the file."""
        fcntl.flock(descriptor, fcntl.LOCK_UN)


class LockTimeout(TimeoutError):
    """Another program held the lock for longer than the writer waits."""


@contextmanager
def held(folder: Path, what: str, wait: float = WAIT_SECONDS) -> Iterator[None]:
    """Hold the lock in folder while the block runs, waiting up to wait seconds for another holder.

    what names the thing being changed, such as the project's name, for the message of LockTimeout, which is
    raised when the wait runs out. Raises OSError when the lock file cannot be made.
    """
    with held_file(Path(folder) / LOCK_NAME, what, wait):
        yield


@contextmanager
def held_file(path: Path, what: str, wait: float = WAIT_SECONDS) -> Iterator[None]:
    """Hold the lock of the file at path, made when missing, while the block runs; as held, for any lock file."""
    descriptor = os.open(Path(path), _FLAGS, 0o644)
    try:
        deadline = time.monotonic() + wait
        while not _try_lock(descriptor):
            if time.monotonic() >= deadline:
                raise LockTimeout(f"{what} is being changed by another program. Try again in a moment.")
            time.sleep(TRY_SECONDS)
        try:
            yield
        finally:
            _unlock(descriptor)
    finally:
        os.close(descriptor)
