"""Helpers for the render tests: stand-in programs, process ids, fixture paths."""

from __future__ import annotations

import contextlib
import subprocess
import time
from collections.abc import Iterator, Sequence
from pathlib import Path

from songsheets.docx_io import Document, Line, PageSetup, Paragraph, Run
from songsheets.render.process import Job, pid_alive, terminate_process

__all__ = [
    "FAKE_WORD",
    "FIXTURES",
    "FLAT",
    "KEYED_SAMPLE",
    "SLEEPER",
    "STAND_INS",
    "contained",
    "lorem_chart",
    "stop_if_running",
    "wait_for_gone",
    "wait_for_pid",
]

STAND_INS = Path(__file__).resolve().parent / "stand_ins"
SLEEPER = STAND_INS / "sleeper.py"
FAKE_WORD = STAND_INS / "fake_word.py"
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
KEYED_SAMPLE = FIXTURES / "lorem-sample-keyed.docx"
FLAT = chr(0x266D)


def wait_for_pid(pid_file: Path, timeout_s: float = 30.0) -> int:
    """Return the process id a stand-in wrote to ``pid_file``, waiting for it to appear.

    The stand-in moves the finished file into place, and on Windows a file being moved in can
    refuse to open for a moment (``PermissionError``); an empty or unreadable file
    (``ValueError``) and a missing one are waited out the same way, until ``timeout_s``.
    """
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        with contextlib.suppress(FileNotFoundError, PermissionError, ValueError):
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

    The process is stopped only if it runs ``python.exe``, so a process id that Windows has
    reused for another program is never touched. A file that cannot be opened yet (a stand-in
    still moving it into place) counts as no file.
    """
    with contextlib.suppress(FileNotFoundError, PermissionError, ValueError):
        terminate_process(int(pid_file.read_text(encoding="ascii")), "python.exe")


@contextlib.contextmanager
def contained(args: Sequence[str]) -> Iterator[subprocess.Popen[bytes]]:
    """Start ``args`` inside a kill-on-close job this test holds, and yield the process.

    When the block ends, closing the job ends the process and everything it started. If the
    test process dies first (a crash, a stopped run), Windows closes the job's handle and
    ends them too, so a ten-minute stand-in never outlives the test run.
    """
    job = Job()
    try:
        process = subprocess.Popen(list(args))
    except BaseException:
        job.close()
        raise
    try:
        job.add(process.pid)
        yield process
    finally:
        job.close()
        if process.poll() is None:
            process.kill()
        process.wait(timeout=30)


def lorem_chart(paragraph_count: int) -> Document:
    """Return a chart-like document: each paragraph a chord line over a Lorem lyric line.

    The chord line holds a bold A, a superscript 7, a flat sign in Segoe UI Symbol, and the
    characters txtwrite writes as entities. 120 paragraphs fill three pages in LibreOffice
    7.5.4 with the house page setup (measured 2026-12-08).
    """
    chords = Line(
        runs=(
            Run("A", 12, bold=True),
            Run("7", 12, bold=True, superscript=True),
            Run("  B", 12, bold=True),
            Run(FLAT, 12, bold=True, font="Segoe UI Symbol"),
            Run("  C&D <x> \"q\" 'a'", 12, bold=True),
        ),
        break_size=12,
        break_bold=True,
    )
    lyric = Line(runs=(Run("Lorem ipsum dolor sit amet", 12),), break_size=12)
    return Document(
        paragraphs=tuple(Paragraph(lines=(chords, lyric)) for _ in range(paragraph_count)),
        page=PageSetup(),
        default_size=12,
    )
