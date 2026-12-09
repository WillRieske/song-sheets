"""Word as an optional second opinion on a layout (decision D4), run with a time limit.

Word is driven through COM by ``word_export.ps1`` in Windows PowerShell. COM starts
WINWORD.EXE itself, outside the job object `run_limited` uses, so the job cannot stop it.
The Word ``New-Object`` returns is always a new one (a probe on 2026-12-08 found that it
does not attach to a Word started beforehand but starts another), so the script always
quits it when it is done, unless that Word holds a document this run did not open (Office
can hand a document the user opens to a running hidden Word): then it leaves it running,
makes it visible with its alerts back on so the document can be seen and saved, and
writes ``keep`` to its pid file (or exits `WORD_KEPT_EXIT` when it cannot), and nothing
here stops it.

Before it opens anything, the script also writes to that file the id and start time of
the Word it started, when it can name it: the single new, windowless Word with
``/Automation`` as a whole argument on its command line. `word_to_pdf` stops that process
if it still runs once the script has ended or been stopped (after a short grace, since
Word may still be quitting; none after a time limit), and only if its start time still
matches, so a reused id is never stopped. When ``New-Object`` itself failed and no new
windowless ``/Automation`` Word is running, the script writes ``none``, and nothing is
looked for; when one is, it leaves the file empty.

If the script left no id (Word hung inside ``New-Object``, the run was interrupted, or
it could not name exactly one Word because another program started a COM Word at the
same moment), the stray Word is looked for with the same rule: a candidate was not
running when the run began, has no window title, and has ``/Automation`` as a whole
argument. COM starts Word as ``WINWORD.EXE /Automation -Embedding``, a Word the user
opens has a window and no such switch, and one that ran before is left alone. A stray is
stopped only when the script did not get to run its ``finally`` (a time limit or an
interrupt, when our Word may be hung), and only when it is the one candidate. Several are
all left running, since another program may be automating Word at the same moment. Once
the script has finished, with any exit code, it has already quit or kept its own Word, so
a candidate is most likely another program's (or another render's) and is never stopped:
the candidates get the grace to end, and those still running are reported.

A Word of this run that may still be running is never silent: after a time limit its id
goes into the `RenderTimeoutError` (or, when it could not be looked for, the reason);
after a successful export a `WordLeftRunningWarning` is issued (the PDF is good, so it
is not an error); for a kept Word it asks the user to save their document and close
Word. Each Word stopped or not stopped is logged (``word-stopped``, ``word-not-stopped``).
Word automation hung three times on 2026-11-21 (spec section 6); a probe on 2026-12-08
showed a script error leaving Word running too.
"""

from __future__ import annotations

import enum
import logging
import re
import shutil
import time
import warnings
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from .errors import (
    ProgramMissingError,
    RenderFailedError,
    RenderTimeoutError,
    WordLeftRunningWarning,
)
from .process import (
    StopResult,
    copy_to_new_file,
    pid_alive,
    run_limited,
    stop_process,
    work_folder,
)
from .programs import POWERSHELL, find_program

__all__ = [
    "WORD",
    "WORD_KEPT_EXIT",
    "WORD_MISSING_EXIT",
    "WORD_SCRIPT",
    "WORD_TIMEOUT_S",
    "PidFile",
    "PidFileKind",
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
WORD_KEPT_EXIT = 4
"""The script's exit code when it left Word running (it holds a document this run did not
open) but could not write ``keep`` to its pid file. Word is then kept, never stopped."""

_log = logging.getLogger("songsheets.render")
_WORD_HINT = "Word is optional (decision D4): render with LibreOffice, the default."
_WORD_QUIT_GRACE_S = 10.0
_LIST_TIMEOUT_S = 60.0
_IMAGE = re.compile(r"[A-Za-z0-9_]+\.exe", re.IGNORECASE)
_AUTOMATION = re.compile(r"(?i)(^|\s)/automation(\s|$)")
"""The switch COM puts on the command line of a Word it starts, as a whole argument in any
case, so a path such as ``/sites/Automation/`` does not match. ``word_export.ps1`` uses the
same pattern."""
_POLL_S = 0.2
_FROM_PID_FILE = "pid file"
_FROM_STRAY_SEARCH = "stray search"
_KEPT = "it holds a document this run did not open, so it was left running"
_UNTOLD = "it could not be told apart from a Word another program started"
_NOT_LISTED = "the Words running before it could not be listed, so it was not looked for"
_SEARCH_FAILED = "the search for it failed"
_MAY_STILL_RUN = frozenset({StopResult.FAILED, StopResult.START_UNKNOWN})
"""What `stop_process` returns when the Word it was asked about may still be running."""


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


class PidFileKind(enum.Enum):
    """What the script's pid file says about the Word it started."""

    NAMED = "named"
    """The id of the Word it started, and maybe that Word's start time."""
    UNNAMED = "unnamed"
    """Empty: no single new, windowless ``/Automation`` Word could be named."""
    NO_WORD = "none"
    """``New-Object`` failed, so no Word was started."""
    KEPT = "keep"
    """Word holds a document this run did not open, so the script left it running."""


@dataclass(frozen=True)
class PidFile:
    """What the script wrote to its pid file.

    ``pid`` and ``created`` (the start time as a UTC FILETIME) are given only when known,
    for `PidFileKind.NAMED` and `PidFileKind.KEPT`.
    """

    kind: PidFileKind
    pid: int | None = None
    created: int | None = None


def read_pid_file(path: Path) -> PidFile | None:
    """Return what the script's pid file says; None when the file is missing or damaged.

    The file holds ``<id>`` or ``<id> <start time>``, nothing, ``none``, or ``keep``
    followed by what the file held before (an id and start time, or nothing).
    """
    try:
        words = path.read_text(encoding="ascii").split()
    except (FileNotFoundError, UnicodeDecodeError):
        return None
    if not words:
        return PidFile(PidFileKind.UNNAMED)
    if words == [PidFileKind.NO_WORD.value]:
        return PidFile(PidFileKind.NO_WORD)
    kind = PidFileKind.NAMED
    if words[0] == PidFileKind.KEPT.value:
        kind = PidFileKind.KEPT
        words = words[1:]
    if len(words) > 2 or (kind is PidFileKind.NAMED and not words):
        return None
    if not all(part.isdigit() for part in words):
        return None
    pid = int(words[0]) if words else None
    created = int(words[1]) if len(words) > 1 else None
    return PidFile(kind, pid, created)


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


@dataclass(frozen=True)
class _LeftRunning:
    """Words this run may have left running: their ids (empty when not known), and why.

    ``kept`` is True when the script left Word running on purpose (it holds a document
    this run did not open).
    """

    pids: tuple[int, ...]
    reason: str
    kept: bool = False


def _stop_one(
    pid: int, image_name: str, *, grace_s: float, created: int | None, source: str
) -> str | None:
    """Stop one Word of this run and log what happened (``word-stopped``/``word-not-stopped``).

    ``source`` says how the id was found. Return why it may still be running, or None when
    it is not: stopped, ended, or its id now belongs to another process.
    """
    result = stop_process(pid, image_name, grace_s=grace_s, created=created)
    if result is StopResult.STOPPED:
        _log.info("word-stopped", extra={"pid": pid, "source": source})
        return None
    reason = str(result.value)
    extra = {"pid": pid, "source": source, "reason": reason}
    if result in _MAY_STILL_RUN:
        _log.warning("word-not-stopped", extra=extra)
        return reason
    _log.info("word-not-stopped", extra=extra)
    return None


def _still_running(pids: Sequence[int], seconds: float) -> tuple[int, ...]:
    """Return those of ``pids`` still running after waiting up to ``seconds`` for them to end."""
    deadline = time.monotonic() + seconds
    while True:
        alive = tuple(pid for pid in pids if pid_alive(pid))
        if not alive or time.monotonic() >= deadline:
            return alive
        time.sleep(_POLL_S)


def _stop_word(
    pid_file: Path,
    before: Mapping[int, ProcessInfo] | None,
    image_name: str,
    *,
    timed_out: bool,
    script_finished: bool,
    kept: bool = False,
) -> _LeftRunning | None:
    """Stop the Word this run started, if it still runs (see the module docstring).

    ``script_finished`` is False only after a time limit or an interrupt, when the script
    may not have run its ``finally``. Only then is a stray the search finds stopped: once
    the script has finished, it has quit or kept its own Word, so a candidate is waited for
    and reported, never stopped. ``kept`` is True when the script exited with
    `WORD_KEPT_EXIT`: Word is kept as for ``keep`` in the pid file. Return what may have
    been left running, or None; after a time limit that includes a Word that could not be
    looked for. Never raises an `Exception`: this runs while another error may be on its
    way out, and a failure to look for a stray must not replace it.
    """
    try:
        written = read_pid_file(pid_file)
    except OSError as error:
        _log.warning("word-pid-file-unreadable", extra={"error": repr(error)})
        written = None  # unknown, like a missing file
    # After a time limit or an interrupt the script was stopped before it could Quit, and
    # Word will not quit by itself, so waiting for it would only delay the stop.
    grace_s = 0.0 if (timed_out or not script_finished) else _WORD_QUIT_GRACE_S
    if kept or (written is not None and written.kind is PidFileKind.KEPT):
        pid = None if written is None else written.pid
        _log.warning(
            "word-not-stopped",
            extra={"pid": pid, "source": _FROM_PID_FILE, "reason": _KEPT},
        )
        return _LeftRunning(() if pid is None else (pid,), _KEPT, kept=True)
    if written is not None and written.kind is PidFileKind.NO_WORD:
        return None  # New-Object failed: no Word was started, so none is looked for
    if written is not None and written.pid is not None:
        reason = _stop_one(
            written.pid,
            image_name,
            grace_s=grace_s,
            created=written.created,
            source=_FROM_PID_FILE,
        )
        return None if reason is None else _LeftRunning((written.pid,), reason)
    # No file, a damaged one, or an empty one (the script could name no single Word).
    if before is None:
        # No list of the Words that ran before: a stray cannot be told. A Word of ours
        # that the script did not get to quit may still run, so say so.
        return None if script_finished else _LeftRunning((), _NOT_LISTED)
    try:
        candidates = stray_pids(before, _running(image_name))
        # Once the script has finished, its own Word was quit (or kept) and has usually
        # ended, so a lone candidate is most likely another program's or another run's.
        stray = None if script_finished else pick_stray(candidates)
        if stray is not None:
            reason = _stop_one(
                stray, image_name, grace_s=grace_s, created=None, source=_FROM_STRAY_SEARCH
            )
            return None if reason is None else _LeftRunning((stray,), reason)
        # Ours, if among them, was quit by the script and may still be ending.
        left = _still_running(candidates, grace_s)
    except Exception as error:
        _log.warning(
            "word-stray-search-failed", extra={"image_name": image_name, "error": repr(error)}
        )
        return None if script_finished else _LeftRunning((), _SEARCH_FAILED)
    for pid in left:
        _log.warning(
            "word-not-stopped",
            extra={"pid": pid, "source": _FROM_STRAY_SEARCH, "reason": _UNTOLD},
        )
    return _LeftRunning(left, _UNTOLD) if left else None


def _note_left_running(error: RenderFailedError, left: _LeftRunning | None) -> None:
    """Add a note to ``error`` naming the Word this run may have left running, if any."""
    if left is not None:
        warning = WordLeftRunningWarning(left.pids, left.reason, kept=left.kept)
        error.add_note(str(warning))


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
    `RenderTimeoutError`, or `RenderFailedError`. The script quits the Word it started;
    on every path (success, failure, time limit, or an exception such as a keyboard
    interrupt) that Word is then stopped if it still runs and its id and start time are
    known from the script's pid file. When the script named no Word, the new hidden
    ``/Automation`` Words are looked for. That search cannot tell this run's Word from one
    that another program started through COM during the same run, so a candidate is
    stopped only after a time limit or an interrupt (the script did not reach its
    ``finally``), and `pick_stray` requires exactly one; with several, or once the script
    has finished, none is stopped and those still running are reported. A Word that holds a
    document this run did not open is never stopped. A Word of this run that may still be
    running is named in the `RenderTimeoutError` after a time limit, in a note on the
    `RenderFailedError` after a script failure, and in a `WordLeftRunningWarning` after a
    successful export.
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
    # A work folder Windows still holds once the PDF is copied out is logged, not raised.
    with work_folder(quiet_removal=True) as work:
        copy = work / f"input{docx.suffix.lower()}"
        shutil.copyfile(docx, copy)
        pdf = work / "output.pdf"
        pid_file = work / "word.pid"
        timeout: RenderTimeoutError | None = None
        failure: RenderFailedError | None = None
        kept_exit: RenderFailedError | None = None
        # Stays False after a time limit or an interrupt: the script may not have run its
        # finally, so a hung Word of ours may be left and a lone stray may be stopped.
        script_finished = False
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
            script_finished = True
        except RenderTimeoutError as error:
            timeout = error  # raised below, once Word is stopped and what was left is known
        except RenderFailedError as error:
            script_finished = True  # it ended by itself (or never started)
            if error.exit_code == WORD_MISSING_EXIT:
                raise ProgramMissingError(
                    WORD, ["the Word.Application COM class"], _WORD_HINT
                ) from error
            if error.exit_code != WORD_KEPT_EXIT:
                failure = error  # raised below, once what was left running is known
            else:
                kept_exit = error  # Word was kept; the PDF may still be good (checked below)
        finally:
            left = _stop_word(
                pid_file,
                before,
                word_host.image_name,
                timed_out=timeout is not None,
                script_finished=script_finished,
                kept=kept_exit is not None,
            )
        if timeout is not None:
            if left is not None:
                raise RenderTimeoutError(
                    timeout.program,
                    timeout.seconds,
                    left_running=left.pids,
                    left_reason=left.reason,
                    kept=left.kept,
                ) from timeout
            raise timeout
        if failure is not None:
            _note_left_running(failure, left)
            raise failure
        if not pdf.is_file() or not pdf.read_bytes().startswith(b"%PDF-"):
            if kept_exit is not None:
                _note_left_running(kept_exit, left)
                raise kept_exit
            raise RenderFailedError(WORD, 0, f"wrote no PDF for {docx.name}")
        copy_to_new_file(pdf, target)
    if left is not None:
        warnings.warn(WordLeftRunningWarning(left.pids, left.reason, kept=left.kept), stacklevel=2)
    return target
