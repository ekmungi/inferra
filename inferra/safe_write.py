"""Writing a file whole through a fresh temporary file beside it, which never follows a link placed there.

A reader sees the old file or the new one, never half of either. The temporary file is "<name>.part"; a
stale one is removed first (removing a link removes the link itself, never what it points to), and the new
one is made exclusively, so Inferra never writes through a file or link that someone else put at that name.
On Windows a program reading the file can refuse the final rename for a moment, so a refused rename is tried
again a few times before the write fails, leaving the old file whole.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

PART = ".part"  # the suffix of a file Inferra is still writing; the move's journal recovery looks for it
RENAME_TRIES = 5  # how often a rename that another program refuses is tried
RENAME_PAUSE = 0.1  # seconds between those tries
_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)


def write_file_safely(path: Path, data: bytes) -> None:
    """Write data to path whole, through a fresh "<name>.part" beside it that never stays behind.

    Raises OSError when the disk refuses, PermissionError when the rename is refused RENAME_TRIES times, and
    FileExistsError when something appears at the temporary name between its removal and its making.
    """
    path = Path(path)
    temporary = path.with_name(path.name + PART)
    temporary.unlink(missing_ok=True)
    try:
        descriptor = os.open(temporary, _FLAGS, 0o644)
        try:
            handle = os.fdopen(descriptor, "wb")
        except BaseException:
            os.close(descriptor)
            raise
        with handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        _rename(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _rename(temporary: Path, path: Path) -> None:
    """Move the finished temporary file onto path, trying again while another program refuses the rename."""
    for attempt in range(1, RENAME_TRIES + 1):
        try:
            os.replace(temporary, path)
            return
        except PermissionError:
            if attempt == RENAME_TRIES:
                raise
            time.sleep(RENAME_PAUSE)


def write_text_safely(path: Path, text: str) -> None:
    """Write text to path whole, as UTF-8, in the way write_file_safely writes bytes."""
    write_file_safely(path, text.encode("utf-8"))
