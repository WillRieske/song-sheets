"""A stand-in program for the render tests.

It writes its own process id to ``--pid-file`` (the real interpreter's id, not that of the
virtual environment's launcher), may start a child copy of itself that sleeps ten minutes
and wait for that child's id to reach ``--child-pid-file``, prints ``--stdout`` and
``--stderr``, sleeps ``--seconds`` and exits with ``--exit-code``.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path


def _write_pid(path: Path) -> None:
    """Write this process's id to ``path`` in one step, so a reader never sees half of it."""
    partial = path.with_name(path.name + ".partial")
    partial.write_text(str(os.getpid()), encoding="ascii")
    partial.replace(path)


def main() -> int:
    """Run the stand-in and return its exit code."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=float, default=0.0)
    parser.add_argument("--exit-code", type=int, default=0)
    parser.add_argument("--stdout", default="")
    parser.add_argument("--stderr", default="")
    parser.add_argument("--pid-file", type=Path)
    parser.add_argument("--child-pid-file", type=Path)
    args = parser.parse_args()
    if args.pid_file is not None:
        _write_pid(args.pid_file)
    if args.child_pid_file is not None:
        subprocess.Popen(
            [sys.executable, __file__, "--seconds", "600", "--pid-file", str(args.child_pid_file)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + 30
        while not args.child_pid_file.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
    sys.stdout.write(args.stdout)
    sys.stderr.write(args.stderr)
    sys.stdout.flush()
    sys.stderr.flush()
    time.sleep(args.seconds)
    return int(args.exit_code)


if __name__ == "__main__":
    sys.exit(main())
