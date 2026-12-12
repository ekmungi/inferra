"""`inferra open` starting a real Inferra on Windows, and that Inferra staying up after the command ends.

Windows ends a process with the program that started it only through a job object (a group of processes that
Windows can end together) whose last handle closes. These tests start the command inside such a job, as a launcher
or a terminal may, and close the job once the command has answered. Each test starts a real Inferra on a free port
with temporary folders, so it takes as long as Inferra's start, and stops that Inferra by its process id.
"""

import ctypes
import json
import os
import signal
import subprocess
import sys
import time
from ctypes import wintypes

import pytest

from handover_kit import make_handover
from inferra.open_command import probe
from test_open_command import free_port

pytestmark = pytest.mark.skipif(os.name != "nt", reason="the command starts Inferra on Windows only")

KILL_ON_JOB_CLOSE, BREAKAWAY_OK = 0x2000, 0x800
EXTENDED_LIMITS = 9  # JobObjectExtendedLimitInformation


class _Basic(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]


class _Extended(ctypes.Structure):
    _fields_ = [("Basic", _Basic), ("Io", ctypes.c_ulonglong * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t)]


def _kernel32():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    return kernel32


def _job(flags: int):
    """A new job that ends its processes when its handle closes, with the given limits."""
    kernel32 = _kernel32()
    job = kernel32.CreateJobObjectW(None, None)
    info = _Extended()
    info.Basic.LimitFlags = flags
    assert job and kernel32.SetInformationJobObject(job, EXTENDED_LIMITS, ctypes.byref(info), ctypes.sizeof(info))
    return job


def _stop(port: int) -> None:
    """Stop the Inferra on the port by its process id, and wait until the port is free."""
    found = probe(port)
    if found.pid:
        os.kill(found.pid, signal.SIGTERM)
    deadline = time.monotonic() + 30
    while probe(port).state != "none" and time.monotonic() < deadline:
        time.sleep(0.5)


def _open_in_job(tmp_path, flags: int | None):
    """Run `inferra open` on a new hand-over folder, inside a job with the flags when given; close the job after
    the answer. The port, the exit code and the answer."""
    port = free_port()
    make_handover(tmp_path / "artifacts")
    (tmp_path / "models").mkdir()
    command = [sys.executable, "-m", "inferra", "open", str(tmp_path / "artifacts"), "--data", str(tmp_path / "data"),
               "--models", str(tmp_path / "models"), "--port", str(port), "--link-only"]
    job = _job(flags) if flags is not None else None
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=tmp_path)
    try:
        if job is not None:
            assert _kernel32().AssignProcessToJobObject(job, int(process._handle))
        out, err = process.communicate(timeout=240)
    finally:
        if job is not None:
            _kernel32().CloseHandle(job)  # ends every process still in the job
    assert out, err.decode("utf-8", "replace")[-2000:]
    return port, process.returncode, json.loads(out.decode("utf-8"))


@pytest.mark.parametrize("flags", [None, KILL_ON_JOB_CLOSE | BREAKAWAY_OK], ids=["no job", "job that allows leaving"])
def test_the_started_inferra_keeps_running_after_the_command_and_its_job_end(tmp_path, flags):
    port, code, answer = _open_in_job(tmp_path, flags)
    try:
        assert (code, answer["outcome"], answer["started"], answer["update"]) == (0, "ready", True, "created")
        time.sleep(1)
        running = probe(port)
        assert running.state == "inferra" and running.pid and running.pid != os.getpid()
        assert running.data == str((tmp_path / "data").resolve())
    finally:
        _stop(port)


def test_a_job_that_forbids_leaving_ends_the_started_inferra_with_it(tmp_path):
    """The limit of the start: a caller whose job ends its processes and lets none leave takes Inferra with it."""
    port, code, answer = _open_in_job(tmp_path, KILL_ON_JOB_CLOSE)
    try:
        assert (code, answer["started"]) == (0, True)
        deadline = time.monotonic() + 15
        while probe(port).state != "none" and time.monotonic() < deadline:
            time.sleep(0.5)
        assert probe(port).state == "none"
    finally:
        _stop(port)
