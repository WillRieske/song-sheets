"""Helpers for the render tests: stand-in programs, process ids, fixture paths."""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import time
from collections.abc import Iterator, Sequence
from pathlib import Path

from songsheets.render.process import Job, pid_alive

__all__ = [
    "FAKE_WORD",
    "FIXTURES",
    "KEYED_SAMPLE",
    "SLEEPER",
    "STAND_INS",
    "contained",
    "stop_if_running",
    "wait_for_gone",
    "wait_for_pid",
]

STAND_INS = Path(__file__).resolve().parent / "stand_ins"
SLEEPER = STAND_INS / "sleeper.py"
FAKE_WORD = STAND_INS / "fake_word.py"
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
KEYED_SAMPLE = FIXTURES / "lorem-sample-keyed.docx"


def wait_for_pid(pid_file: Path, timeout_s: float = 30.0) -> int:
    """Return the process id a stand-in wrote to ``pid_file``, waiting for it to appear."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        with contextlib.suppress(FileNotFoundError, ValueError):
            return int(pid_file.read_text(encoding="ascii"))
        time.sleep(0.05)
    raise AssertionError(f"no process id in {pid_file} after {timeout_s} seconds")


def wait_for_gone(pid: int, timeout_s: float = 10.0) -> bool:
    """Return True once process ``pid`` has ended; False if it still runs after ``timeout_s``."""
    deadline = time.monotonic() + timeout_s
    while pid_alive(pid):
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)
    return True


def stop_if_running(pid_file: Path) -> None:
    """Clean up: end the stand-in whose id is in ``pid_file``, if there is one and it runs.

    On Windows ``os.kill`` with SIGTERM calls TerminateProcess.
    """
    with contextlib.suppress(FileNotFoundError, ValueError):
        pid = int(pid_file.read_text(encoding="ascii"))
        if pid_alive(pid):
            with contextlib.suppress(OSError):
                os.kill(pid, signal.SIGTERM)


@contextlib.contextmanager
def contained(args: Sequence[str]) -> Iterator[subprocess.Popen[bytes]]:
    """Start ``args`` inside a kill-on-close job this test holds, and yield the process.

    When the block ends, closing the job ends the process and everything it started. If the
    test process dies first (a crash, a stopped run), Windows closes the job's handle and
    ends them too, so a ten-minute stand-in never outlives the test run.
    """
    job = Job()
    process = subprocess.Popen(list(args))
    try:
        job.add(process.pid)
        yield process
    finally:
        job.close()
        if process.poll() is None:
            process.kill()
        process.wait(timeout=30)
