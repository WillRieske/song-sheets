"""A stand-in for word_export.ps1 in the render tests; it never starts Word.

It takes the script's arguments (-Docx, -Pdf, -PidFile). SONGSHEETS_TEST_FAKE_WORD picks
what it does:

- ``export``: copy the file named by SONGSHEETS_TEST_FAKE_WORD_PDF to -Pdf, exit 0
- ``nothing``: exit 0 without writing a PDF
- ``missing``: write ``none`` to -PidFile and exit 3, as the script does when Word is not
  installed
- ``hang``: sleep for ten minutes
- ``fail``: exit 1 after writing the pid file, as the script does when a step throws
- ``hang-early``: sleep for ten minutes without writing the pid file (Word hung in New-Object)

In ``export``, ``nothing``, ``hang`` and ``fail`` it first writes SONGSHEETS_TEST_FAKE_WORD_PID
to -PidFile as it is (the id of a process the test started, standing in for WINWORD.EXE,
optionally with a start time or after ``keep``), or nothing when unset.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import time
from pathlib import Path


def main() -> int:
    """Run the stand-in and return its exit code."""
    parser = argparse.ArgumentParser()
    parser.add_argument("-Docx", required=True, type=Path)
    parser.add_argument("-Pdf", required=True, type=Path)
    parser.add_argument("-PidFile", required=True, type=Path)
    args = parser.parse_args()
    mode = os.environ["SONGSHEETS_TEST_FAKE_WORD"]
    if mode == "missing":
        args.PidFile.write_text("none", encoding="ascii")
        sys.stderr.write("Word could not be started: stand-in\n")
        return 3
    if mode == "hang-early":
        time.sleep(600)
        return 0
    args.PidFile.write_text(os.environ.get("SONGSHEETS_TEST_FAKE_WORD_PID", ""), encoding="ascii")
    if mode == "export":
        shutil.copyfile(os.environ["SONGSHEETS_TEST_FAKE_WORD_PDF"], args.Pdf)
    elif mode == "hang":
        time.sleep(600)
    elif mode == "fail":
        sys.stderr.write("stand-in failure\n")
        return 1
    elif mode != "nothing":
        sys.stderr.write(f"unknown mode {mode}\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
