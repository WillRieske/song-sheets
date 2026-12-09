"""Word as an optional second opinion on a layout (decision D4), run with a time limit.

Word is driven through COM by ``word_export.ps1`` in Windows PowerShell. COM starts
WINWORD.EXE itself, outside the job object `run_limited` uses, so the job cannot stop it.
The script writes the id of the Word it started to a file before it opens anything, and
`word_to_pdf` stops that process if it still runs once the script has ended or been
stopped (after a short grace, since Word may still be quitting). The id cannot be known
any earlier: a probe on 2026-12-08 found that ``New-Object`` does not attach to a Word
started beforehand but starts another.

If the script left no such file, whatever the reason (Word hung inside ``New-Object``,
``New-Object`` failed after starting Word, or the run was interrupted), the stray Word is
looked for. A candidate was not running when the run
began, has no window title, and has ``/Automation`` in its command line: COM starts Word
as ``WINWORD.EXE /Automation -Embedding``, a Word the user opens has a window and no
``/Automation``, and one that ran before is left alone. Exactly one candidate is stopped.
Several are all left running, since another program may be automating Word at the same
moment, and their ids go into the `RenderTimeoutError`. The script itself writes
an id only for the single new windowless ``/Automation`` Word, and an empty file when it
cannot name exactly one (another program may have started a COM Word at the same moment,
or the process listing failed); an empty file is searched for strays like a missing one.
Word automation hung three
times on 2026-11-21 (spec section 6); a probe on 2026-12-08 showed a script error leaving
Word running too.
"""

from __future__ import annotations

import logging
import re
import shutil
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from .errors import ProgramMissingError, RenderFailedError, RenderTimeoutError
from .process import copy_to_new_file, run_limited, terminate_process, work_folder
from .programs import POWERSHELL, find_program

__all__ = [
    "WORD",
    "WORD_MISSING_EXIT",
    "WORD_SCRIPT",
    "WORD_TIMEOUT_S",
    "ProcessInfo",
    "WordHost",
    "default_word_host",
    "parse_process_list",
    "pick_stray",
    "read_pid_file",
    "stray_pids",
    "word_to_pdf",
]

WORD = "Microsoft Word"
WORD_TIMEOUT_S = 120.0
"""The prototype's limit (``Export-WordPdf.ps1``). An export took about 8 s on 2026-12-08."""
WORD_SCRIPT = Path(__file__).with_name("word_export.ps1")
WORD_MISSING_EXIT = 3
"""The script's exit code when Word cannot be started."""

_log = logging.getLogger("songsheets.render")
_WORD_HINT = "Word is optional (decision D4): render with LibreOffice, the default."
_WORD_QUIT_GRACE_S = 10.0
_LIST_TIMEOUT_S = 60.0
_IMAGE = re.compile(r"[A-Za-z0-9_]+\.exe", re.IGNORECASE)
_AUTOMATION = re.compile(r"(?i)(^|\s)/automation(\s|$)")
"""The switch COM puts on the command line of a Word it starts, as a whole argument in any
case, so a path such as ``/sites/Automation/`` does not match. ``word_export.ps1`` uses the
same pattern."""


@dataclass(frozen=True)
class ProcessInfo:
    """A running process: its window title (empty when hidden) and its command line.

    The command line is empty when Windows does not give it (another user's process).
    """

    title: str
    command_line: str


@dataclass(frozen=True)
class WordHost:
    """How Word is driven: the command that runs the export script, and Word's program name.

    The command is given ``-Docx``, ``-Pdf`` and ``-PidFile`` after its own arguments.
    Tests use a stand-in that never starts Word.
    """

    command: tuple[str, ...]
    image_name: str = "WINWORD.EXE"


def default_word_host() -> WordHost:
    """Return the host that runs ``word_export.ps1`` in Windows PowerShell."""
    powershell = find_program(POWERSHELL)
    return WordHost(
        command=(
            str(powershell),
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(WORD_SCRIPT),
        )
    )


def read_pid_file(path: Path) -> tuple[int, ...] | None:
    """Return the process ids in the script's pid file; None when it is missing or damaged."""
    try:
        text = path.read_text(encoding="ascii").strip()
    except (FileNotFoundError, UnicodeDecodeError):
        return None
    if not text:
        return ()
    parts = [part.strip() for part in text.split(",")]
    if not all(part.isdigit() for part in parts):
        return None
    return tuple(int(part) for part in parts)


def parse_process_list(text: str) -> dict[int, ProcessInfo]:
    """Return process id to title and command line from ``<id><TAB><title><TAB><command line>``.

    A missing title or command line reads as empty.
    """
    processes: dict[int, ProcessInfo] = {}
    for line in text.splitlines():
        pid, _, rest = line.partition("\t")
        title, _, command_line = rest.partition("\t")
        if pid.strip().isdigit():
            processes[int(pid)] = ProcessInfo(title.strip(), command_line.strip())
    return processes


def stray_pids(before: Mapping[int, ProcessInfo], after: Mapping[int, ProcessInfo]) -> list[int]:
    """Return the ids in ``after`` that may be a Word this run's COM call started, sorted.

    Each was not in ``before``, has no window title, and has ``/Automation`` (any case) as a
    whole argument in its command line.
    """
    return sorted(
        pid
        for pid, info in after.items()
        if pid not in before and not info.title and _AUTOMATION.search(info.command_line)
    )


def pick_stray(candidates: Sequence[int]) -> int | None:
    """Return the one candidate to stop; None when there are none or more than one.

    With more than one, another program may be automating Word at the same moment, and
    stopping its Word would be worse than leaving ours, so none is stopped.
    """
    return candidates[0] if len(candidates) == 1 else None


def _running(image_name: str) -> dict[int, ProcessInfo]:
    """Return id to title and command line of every running process named ``image_name``."""
    if not _IMAGE.fullmatch(image_name):
        raise ValueError(f"not a program file name: {image_name!r}")
    name = image_name[: -len(".exe")]
    # One call: command lines from CIM by id, then one line per process from Get-Process.
    # The WQL filter is in single quotes, with its own quotes doubled, so that no double
    # quote has to pass through the command line.
    script = (
        "$commandLines = @{}; "
        f"Get-CimInstance Win32_Process -Filter 'Name=''{image_name}''' "
        "-ErrorAction SilentlyContinue | "
        "ForEach-Object { $commandLines[[int]$_.ProcessId] = $_.CommandLine }; "
        f"Get-Process -Name {name} -ErrorAction SilentlyContinue | "
        "ForEach-Object { [string]$_.Id + [char]9 + $_.MainWindowTitle + [char]9 + "
        "$commandLines[$_.Id] }; exit 0"
    )
    finished = run_limited(
        POWERSHELL.name,
        [str(find_program(POWERSHELL)), "-NoProfile", "-NonInteractive", "-Command", script],
        timeout_s=_LIST_TIMEOUT_S,
    )
    return parse_process_list(finished.stdout)


def _stop_word(
    pid_file: Path,
    before: Mapping[int, ProcessInfo] | None,
    image_name: str,
    *,
    timed_out: bool,
) -> tuple[int, ...]:
    """Stop the Word this run started, if it still runs (see the module docstring).

    Return the ids of the candidates left running because there was more than one;
    empty otherwise. Never raises an `Exception`: this runs while another error may be
    on its way out, and a failure to look for a stray must not replace it.
    """
    try:
        listed = read_pid_file(pid_file)
    except OSError as error:
        _log.warning("word-pid-file-unreadable", extra={"error": repr(error)})
        listed = None  # unknown, like a missing file
    if listed:
        # The script was stopped before it could Quit, so a timed-out Word gets no grace.
        grace_s = 0.0 if timed_out else _WORD_QUIT_GRACE_S
        for pid in listed:
            terminate_process(pid, image_name, grace_s=grace_s)
        return ()
    # No file, a damaged one, or an empty one (the script could name no single Word).
    if before is None:
        return ()  # no list of the Words that ran before: a stray cannot be told
    try:
        candidates = stray_pids(before, _running(image_name))
        stray = pick_stray(candidates)
        if stray is not None:
            terminate_process(stray, image_name)
            return ()
    except Exception as error:
        _log.warning(
            "word-stray-search-failed", extra={"image_name": image_name, "error": repr(error)}
        )
        return ()
    if candidates:
        _log.warning("word-strays-left", extra={"image_name": image_name, "pids": candidates})
    return tuple(candidates)  # none, or several that cannot be told apart


def word_to_pdf(
    docx: Path,
    out_dir: Path,
    *,
    timeout_s: float = WORD_TIMEOUT_S,
    host: WordHost | None = None,
) -> Path:
    """Export ``docx`` to PDF with Word and return ``out_dir / <docx stem>.pdf``.

    Word opens a copy, read-only, in a temporary folder. Raises `FileExistsError` when the
    target exists (before Word runs), `ProgramMissingError` when Word is not installed,
    `RenderTimeoutError`, or `RenderFailedError`. The Word it started is stopped on every
    path (success, failure, time limit, or an exception such as a keyboard interrupt) when
    its id is known from the script's pid file. When the script left no pid file, the new
    hidden ``/Automation`` Words are looked for. That search cannot tell this run's Word
    from one that another program started through COM during the same run, so `pick_stray`
    requires exactly one candidate; with several, none is stopped, and on a time limit
    they are named in the `RenderTimeoutError`.
    """
    if not docx.is_file():
        raise FileNotFoundError(f"{docx} does not exist")
    if not out_dir.is_dir():
        raise NotADirectoryError(f"{out_dir} is not a folder")
    target = out_dir / f"{docx.stem}.pdf"
    if target.exists():
        raise FileExistsError(f"{target} already exists; render never replaces a file")
    word_host = default_word_host() if host is None else host
    try:
        before: dict[int, ProcessInfo] | None = _running(word_host.image_name)
    except Exception as error:
        _log.warning(
            "word-list-failed", extra={"image_name": word_host.image_name, "error": repr(error)}
        )
        before = None  # unknown: no stray search later, but the export still runs
    with work_folder() as work:
        copy = work / f"input{docx.suffix.lower()}"
        shutil.copyfile(docx, copy)
        pdf = work / "output.pdf"
        pid_file = work / "word.pid"
        timeout: RenderTimeoutError | None = None
        try:
            run_limited(
                WORD,
                [
                    *word_host.command,
                    "-Docx",
                    str(copy),
                    "-Pdf",
                    str(pdf),
                    "-PidFile",
                    str(pid_file),
                ],
                timeout_s=timeout_s,
            )
        except RenderTimeoutError as error:
            timeout = error  # raised below, once Word is stopped and what was left is known
        except RenderFailedError as error:
            if error.exit_code == WORD_MISSING_EXIT:
                raise ProgramMissingError(
                    WORD, ["the Word.Application COM class"], _WORD_HINT
                ) from error
            raise
        finally:
            left_running = _stop_word(
                pid_file, before, word_host.image_name, timed_out=timeout is not None
            )
        if timeout is not None:
            if left_running:
                raise RenderTimeoutError(
                    timeout.program, timeout.seconds, left_running=left_running
                ) from timeout
            raise timeout
        if not pdf.is_file() or not pdf.read_bytes().startswith(b"%PDF-"):
            raise RenderFailedError(WORD, 0, f"wrote no PDF for {docx.name}")
        copy_to_new_file(pdf, target)
    return target
