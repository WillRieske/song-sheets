"""Run one external program with a time limit, inside a job object, and leave nothing behind.

A Windows job object made with JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE ends every process in it
when its last handle closes. `run_limited` puts the program in a new job right after
starting it; processes the program starts join the same job by themselves. The job's
handle is closed when `run_limited` returns or raises, and Windows closes it if this
Python process dies, so neither a timed-out program nor a helper it left running
survives. Known gap: a process the program starts in the instant between `Popen`
returning and the program joining the job is not in it.
"""

from __future__ import annotations

import contextlib
import ctypes
import enum
import logging
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator, Sequence
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

from .errors import RenderFailedError, RenderTimeoutError

if sys.platform != "win32":
    raise ImportError("songsheets.render runs on Windows only (spec section 10)")

__all__ = [
    "Finished",
    "Job",
    "StopResult",
    "copy_to_new_file",
    "output_tail",
    "pid_alive",
    "run_limited",
    "stop_process",
    "terminate_process",
    "work_folder",
]

_log = logging.getLogger("songsheets.render")

_JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
_PROCESS_TERMINATE = 0x0001
_PROCESS_SET_QUOTA = 0x0100
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_SYNCHRONIZE = 0x0010_0000
_WAIT_OBJECT_0 = 0
_WAIT_TIMEOUT = 0x102
_ERROR_ACCESS_DENIED = 5
_KILL_WAIT_S = 10.0
_OUTPUT_TAIL_LINES = 20
_WORK_PREFIX = "songsheets-render-"
_REMOVE_RETRY_S = 5.0


class _IoCounters(ctypes.Structure):
    _fields_ = [
        ("ReadOperationCount", ctypes.c_ulonglong),
        ("WriteOperationCount", ctypes.c_ulonglong),
        ("OtherOperationCount", ctypes.c_ulonglong),
        ("ReadTransferCount", ctypes.c_ulonglong),
        ("WriteTransferCount", ctypes.c_ulonglong),
        ("OtherTransferCount", ctypes.c_ulonglong),
    ]


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _BasicLimits),
        ("IoInfo", _IoCounters),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateJobObjectW.restype = wintypes.HANDLE
_kernel32.CreateJobObjectW.argtypes = (wintypes.LPVOID, wintypes.LPCWSTR)
_kernel32.SetInformationJobObject.restype = wintypes.BOOL
_kernel32.SetInformationJobObject.argtypes = (
    wintypes.HANDLE,
    ctypes.c_int,
    wintypes.LPVOID,
    wintypes.DWORD,
)
_kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
_kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
_kernel32.TerminateJobObject.restype = wintypes.BOOL
_kernel32.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
_kernel32.OpenProcess.restype = wintypes.HANDLE
_kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
_kernel32.TerminateProcess.restype = wintypes.BOOL
_kernel32.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
_kernel32.WaitForSingleObject.restype = wintypes.DWORD
_kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
_kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
_kernel32.QueryFullProcessImageNameW.argtypes = (
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
)
_kernel32.GetProcessTimes.restype = wintypes.BOOL
_kernel32.GetProcessTimes.argtypes = (
    wintypes.HANDLE,
    ctypes.POINTER(wintypes.FILETIME),
    ctypes.POINTER(wintypes.FILETIME),
    ctypes.POINTER(wintypes.FILETIME),
    ctypes.POINTER(wintypes.FILETIME),
)
_kernel32.CloseHandle.restype = wintypes.BOOL
_kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)


class Job:
    """A job object whose processes all end when it is closed."""

    def __init__(self) -> None:
        handle = _kernel32.CreateJobObjectW(None, None)
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        info = _ExtendedLimits()
        info.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not _kernel32.SetInformationJobObject(
            handle,
            _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
            ctypes.byref(info),
            ctypes.sizeof(info),
        ):
            error = ctypes.get_last_error()
            _kernel32.CloseHandle(handle)
            raise ctypes.WinError(error)
        self._handle: int | None = handle

    def add(self, pid: int) -> None:
        """Put process ``pid`` in the job; raise OSError if Windows refuses."""
        process = _kernel32.OpenProcess(_PROCESS_SET_QUOTA | _PROCESS_TERMINATE, False, pid)
        if not process:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if not _kernel32.AssignProcessToJobObject(self._handle, process):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            _kernel32.CloseHandle(process)

    def terminate(self) -> None:
        """End every process in the job now."""
        if self._handle is not None:
            _kernel32.TerminateJobObject(self._handle, 1)

    def close(self) -> None:
        """Close the job, which ends whatever is still in it."""
        if self._handle is not None:
            _kernel32.CloseHandle(self._handle)
            self._handle = None


@dataclass(frozen=True)
class Finished:
    """What a program that finished in time with exit code 0 printed, and how long it took."""

    stdout: str
    stderr: str
    seconds: float


def output_tail(stdout: str, stderr: str) -> str:
    """Return the last 20 non-blank lines a program printed, joined with `` | ``."""
    lines = [line.strip() for line in f"{stdout}\n{stderr}".splitlines() if line.strip()]
    return " | ".join(lines[-_OUTPUT_TAIL_LINES:]) or "no output"


def run_limited(
    program: str,
    args: Sequence[str],
    *,
    timeout_s: float,
    cwd: Path | None = None,
    temp_dir: Path | None = None,
) -> Finished:
    """Run ``args`` (the program file first) and return what it printed.

    ``program`` is the name that errors and log events use ("LibreOffice"). The program
    gets no input and no console window. ``temp_dir``, when given, becomes its ``TMP`` and
    ``TEMP``, so the temporary files it makes (even when it is stopped) are removed with the
    caller's work folder. Raises `RenderTimeoutError` when it runs longer
    than ``timeout_s`` seconds (it and every process it started are stopped first), and
    `RenderFailedError` when it cannot be started or put in the job, or exits with anything
    but 0 (the error holds the exit code and the last lines it printed). When it ends, any
    process it left running is stopped too.

    The time limit covers the program's output pipes as well as the program: one that exits
    0 while a process it started keeps the pipes open is waited for until ``timeout_s`` and
    then reported as timed out. Real ``soffice.com`` and ``gswin64c.exe`` do not do this
    (checked 2026-12-08); a program that does needs its helper to close the pipes, or this
    function needs a bounded drain after the program exits.
    """
    if timeout_s <= 0:
        raise ValueError(f"timeout_s must be more than 0, not {timeout_s}")
    env = None
    if temp_dir is not None:
        env = {**os.environ, "TMP": str(temp_dir), "TEMP": str(temp_dir)}
    job = Job()
    started = time.monotonic()
    try:
        try:
            process = subprocess.Popen(
                list(args),
                cwd=cwd,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except OSError as error:
            raise RenderFailedError(program, None, f"could not be started: {error}") from error
        try:
            job.add(process.pid)
        except OSError as error:
            process.kill()
            _drain(process)
            raise RenderFailedError(
                program, None, f"could not be put in a job object, so it was stopped: {error}"
            ) from error
        try:
            out, err = process.communicate(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            job.terminate()
            _drain(process)
            _log.warning("program-timed-out", extra={"program": program, "timeout_s": timeout_s})
            raise RenderTimeoutError(program, timeout_s) from None
    finally:
        job.close()
    seconds = time.monotonic() - started
    stdout = out.decode("utf-8", errors="replace")
    stderr = err.decode("utf-8", errors="replace")
    _log.info(
        "program-finished",
        extra={"program": program, "exit_code": process.returncode, "seconds": round(seconds, 2)},
    )
    if process.returncode != 0:
        raise RenderFailedError(program, process.returncode, output_tail(stdout, stderr))
    return Finished(stdout, stderr, seconds)


def _drain(process: subprocess.Popen[bytes]) -> None:
    """Collect a stopped process's output for a bounded time, then close its pipes."""
    try:
        process.communicate(timeout=_KILL_WAIT_S)
    except subprocess.TimeoutExpired:
        for pipe in (process.stdout, process.stderr):
            if pipe is not None:
                with contextlib.suppress(OSError):
                    pipe.close()


def _clear_read_only_and_retry(
    function: Callable[[str], object], path: str, _error: object
) -> None:
    """Handle an `rmtree` failure: clear a read-only attribute and try the removal again."""
    Path(path).chmod(stat.S_IWRITE)
    function(path)


def _remove_folder(folder: Path, *, quiet: bool) -> None:
    """Remove ``folder``, retrying for a few seconds while Windows still holds a file open.

    ``quiet`` logs a folder that cannot be removed instead of raising, so the error that is
    already on its way out is the one the caller sees.
    """
    deadline = time.monotonic() + _REMOVE_RETRY_S
    while True:
        try:
            shutil.rmtree(folder, onexc=_clear_read_only_and_retry)
            return
        except FileNotFoundError:
            return
        except OSError:
            if time.monotonic() < deadline:
                time.sleep(0.2)
                continue
            if not quiet:
                raise
            _log.warning("work-folder-left", extra={"folder": str(folder)})
            return


@contextlib.contextmanager
def work_folder(*, quiet_removal: bool = False) -> Iterator[Path]:
    """Yield a new empty folder in the temporary folder, and remove it and its files after.

    A folder Windows will not let go of for five seconds raises `OSError` when the block
    ends normally. With ``quiet_removal`` it is logged (``work-folder-left``) instead, for a
    caller whose block ends by handing back a finished result that an error would hide.
    When the block raises, the folder is removed quietly either way.
    """
    folder = Path(tempfile.mkdtemp(prefix=_WORK_PREFIX))
    try:
        yield folder
    except BaseException:
        _remove_folder(folder, quiet=True)
        raise
    _remove_folder(folder, quiet=quiet_removal)


def copy_to_new_file(source: Path, dest: Path) -> None:
    """Copy ``source`` to ``dest``, which must not exist (`FileExistsError` if it does).

    A copy that fails partway removes what it wrote, so no half file is left.
    """
    with source.open("rb") as reader, dest.open("xb") as writer:
        try:
            shutil.copyfileobj(reader, writer)
        except BaseException:
            writer.close()
            dest.unlink(missing_ok=True)
            raise


def pid_alive(pid: int) -> bool:
    """Return True when a process with id ``pid`` is running."""
    handle = _kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION | _SYNCHRONIZE, False, pid)
    if not handle:
        # Access denied means the process exists but belongs to someone else.
        return bool(ctypes.get_last_error() == _ERROR_ACCESS_DENIED)
    try:
        return bool(_kernel32.WaitForSingleObject(handle, 0) == _WAIT_TIMEOUT)
    finally:
        _kernel32.CloseHandle(handle)


def _image_name(handle: int) -> str:
    """Return the file name of the program a process handle runs, or "" if Windows won't say."""
    size = wintypes.DWORD(32_768)
    buffer = ctypes.create_unicode_buffer(size.value)
    if not _kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
        return ""
    return Path(buffer.value).name


def _created(handle: int) -> int | None:
    """Return when a process handle's process started (a UTC FILETIME), or None if unknown."""
    times = [wintypes.FILETIME() for _ in range(4)]  # creation, exit, kernel, user
    if not _kernel32.GetProcessTimes(handle, *(ctypes.byref(filetime) for filetime in times)):
        return None
    return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime


class StopResult(enum.Enum):
    """What `stop_process` did. Each value is the reason a log event gives."""

    STOPPED = "stopped"
    NOT_RUNNING = "not running, or cannot be opened"
    OTHER_PROGRAM = "its id now runs another program"
    OTHER_PROCESS = "its id now belongs to a process with another start time"
    START_UNKNOWN = "its start time cannot be read"
    ENDED = "it ended by itself"
    FAILED = "Windows refused to stop it"


def stop_process(
    pid: int, image_name: str, *, grace_s: float = 0.0, created: int | None = None
) -> StopResult:
    """Stop process ``pid`` if it still runs and is the process meant, and say what happened.

    The process is the one meant when its program file is named ``image_name`` (compared
    without regard to case) and, when ``created`` is given, it started at that time (a UTC
    FILETIME, as PowerShell's ``StartTime.ToFileTimeUtc()`` gives it). Both are checked on
    the handle that would stop it, so a process id Windows has given to another program or
    another process is never stopped; a start time that cannot be read refuses too. Then it
    waits up to ``grace_s`` seconds for the process to end by itself.
    """
    access = _PROCESS_TERMINATE | _PROCESS_QUERY_LIMITED_INFORMATION | _SYNCHRONIZE
    handle = _kernel32.OpenProcess(access, False, pid)
    if not handle:
        return StopResult.NOT_RUNNING
    try:
        # An ended process no longer gives its program file name, so this is asked first.
        if _kernel32.WaitForSingleObject(handle, 0) == _WAIT_OBJECT_0:
            return StopResult.ENDED
        if _image_name(handle).lower() != image_name.lower():
            return StopResult.OTHER_PROGRAM
        if created is not None:
            started = _created(handle)
            if started is None:
                return StopResult.START_UNKNOWN
            if started != created:
                return StopResult.OTHER_PROCESS
        if _kernel32.WaitForSingleObject(handle, int(max(grace_s, 0.0) * 1000)) == _WAIT_OBJECT_0:
            return StopResult.ENDED
        if not _kernel32.TerminateProcess(handle, 1):
            _log.warning(
                "process-terminate-failed",
                extra={"pid": pid, "image_name": image_name, "error": ctypes.get_last_error()},
            )
            return StopResult.FAILED
        _kernel32.WaitForSingleObject(handle, int(_KILL_WAIT_S * 1000))
        return StopResult.STOPPED
    finally:
        _kernel32.CloseHandle(handle)


def terminate_process(
    pid: int, image_name: str, *, grace_s: float = 0.0, created: int | None = None
) -> bool:
    """Stop process ``pid`` as `stop_process` does; return True only when this call stopped it.

    Waits up to ``grace_s`` seconds for it to end by itself first. A process whose program
    file is not named ``image_name``, or, when ``created`` is given, that did not start at
    that time, is never stopped.
    """
    return stop_process(pid, image_name, grace_s=grace_s, created=created) is StopResult.STOPPED
