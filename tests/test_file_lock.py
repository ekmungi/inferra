"""The lock that the app and the project command share: one holder at a time, freed when its holder ends."""

import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from inferra.file_lock import LOCK_NAME, LockTimeout, held

HOLD = """
import sys, time
from pathlib import Path
from inferra.file_lock import held
with held(Path(sys.argv[1]), "Plates"):
    Path(sys.argv[2]).write_text("ready")
    time.sleep(float(sys.argv[3]))
"""


def holding_child(folder: Path, ready: Path, seconds: float) -> subprocess.Popen:
    """A child process that takes the lock in folder, writes ready, and holds the lock for seconds."""
    child = subprocess.Popen([sys.executable, "-c", HOLD, str(folder), str(ready), str(seconds)])
    deadline = time.monotonic() + 20
    while not ready.exists():
        assert child.poll() is None, "the child ended before it took the lock"
        assert time.monotonic() < deadline, "the child never took the lock"
        time.sleep(0.05)
    return child


def hold_in_thread(folder: Path, seconds: float) -> threading.Thread:
    """A thread that holds the lock in folder for seconds; returned once it holds it."""
    taken = threading.Event()

    def run():
        with held(folder, "Plates"):
            taken.set()
            time.sleep(seconds)

    thread = threading.Thread(target=run)
    thread.start()
    assert taken.wait(5)
    return thread


def test_a_second_holder_waits_until_the_first_lets_go(tmp_path):
    started = time.monotonic()
    thread = hold_in_thread(tmp_path, 0.3)
    with held(tmp_path, "Plates", wait=2):
        assert time.monotonic() - started >= 0.25
    thread.join()
    assert (tmp_path / LOCK_NAME).is_file()  # the lock file is never deleted


def test_a_holder_that_waits_too_long_fails_naming_the_project(tmp_path):
    thread = hold_in_thread(tmp_path, 1.0)
    with pytest.raises(LockTimeout, match="Plates is being changed by another program"):
        with held(tmp_path, "Plates", wait=0.3):
            pass
    thread.join()


def test_another_process_holding_the_lock_blocks_this_one(tmp_path):
    child = holding_child(tmp_path, tmp_path / "ready", 1.5)
    with pytest.raises(LockTimeout):
        with held(tmp_path, "Plates", wait=0.2):
            pass
    child.wait(20)
    with held(tmp_path, "Plates", wait=2):
        pass


def test_the_lock_is_freed_when_its_holder_is_killed(tmp_path):
    child = holding_child(tmp_path, tmp_path / "ready", 60)
    child.kill()
    child.wait(20)
    with held(tmp_path, "Plates", wait=2):
        pass
