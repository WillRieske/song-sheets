"""The file-safety layer of spec section 7.2: every write into a song or service folder.

Three rules hold for every file this module writes:

- It is written under a temporary name in the same folder and renamed into place only when
  complete, so a stopped run never leaves half a file under the final name.
- A file that is already there is replaced only through :func:`replace_with_backup`, which
  the commands call only with ``--overwrite`` (and ``sheets meta``). It checks for a lock
  file, then copies the original into ``_backups`` under a dated name, then writes.
- A lock file beside a file, LibreOffice's (``.~lock.<name>#``) or Word's (``~$...``),
  stops every write to it. This module never deletes or opens a lock file.

Step 2 of section 7.2, comparing the existing file with the new one and printing how they
differ, needs rendering, so the command does it before calling :func:`replace_with_backup`.
This module treats only byte-for-byte equal contents as the same.

A small record of SHA-256 hashes, kept in ``_backups``, says what a command last wrote, so
a later run can tell a hand edit from an old build.

Windows only, like the rest of the toolkit: :func:`write_new` relies on
:meth:`pathlib.Path.rename` refusing a name that exists, which it does on Windows.
"""

from __future__ import annotations

import contextlib
import ctypes
import enum
import hashlib
import itertools
import json
import logging
import os
import re
import stat
import tempfile
import time
from collections.abc import Callable, Iterable, Iterator
from ctypes import wintypes
from dataclasses import dataclass
from datetime import datetime
from io import BufferedWriter
from pathlib import Path, PurePath

_log = logging.getLogger(__name__)

BACKUPS_FOLDER: str = "_backups"
"""The folder, inside a song or service folder, that holds dated backups. It is on
``profile.NEVER_READ_FOLDERS``, so no command takes a backup for a chart."""

LOCK_PREFIX: str = ".~lock."
"""LibreOffice's lock file for ``<name>`` is ``.~lock.<name>#``, beside it."""

LOCK_SUFFIX: str = "#"
"""The end of a LibreOffice lock file's name."""

WORD_LOCK_PREFIX: str = "~$"
"""The start of Word's owner file, which marks a document open in Word."""

TEMP_PREFIX: str = "~songsheets-"
"""The start of every temporary file this module writes."""

TEMP_SUFFIX: str = ".tmp"
"""The end of every temporary file this module writes: no command reads a ``.tmp`` file, so
one left by a killed process is never taken for a sheet."""

MAX_NAME_TRIES: int = 1000
"""The most names tried for one backup or one proposed name before giving up, so a folder
that refuses every name cannot keep a command looping."""

RENAME_TRIES: int = 5
"""How many times a rename into place is tried while Windows reports a file in use (a virus
scanner, the search indexer or cloud sync holding it for a moment)."""

RENAME_WAIT: float = 0.5
"""Seconds to wait between those tries: four waits, about 2 seconds in all."""

NEW_NOTE: str = "new"
"""The note ``build`` adds to a taken name when it proposes another one:
``<Song> - G (new).docx``."""

_WINDOWS_DEVICE_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{number}" for number in range(1, 10)}
    | {f"LPT{number}" for number in range(1, 10)}
)
"""Names Windows keeps for devices, whatever ending follows them."""

_NOT_IN_A_WINDOWS_NAME = frozenset('<>:"|?*')
"""Characters Windows does not allow in a file name (slashes are checked first, as folders)."""


class FileSafetyError(Exception):
    """A write was refused or could not be finished; the file it was for is unchanged."""


@dataclass(frozen=True)
class LockFile:
    """A LibreOffice or Word lock file found beside a file this module was asked to write.

    ``modified`` is the lock file's modified time, in local time. The lock's contents name
    the user (and, for LibreOffice, the computer), so they are never read.
    """

    path: Path
    target: Path
    modified: datetime


class FileLockedError(FileSafetyError):
    """One or more files are open in another program, so nothing was written."""

    def __init__(self, locks: tuple[LockFile, ...]) -> None:
        """Keep the locks found and describe each one, a line apiece."""
        super().__init__("\n".join(lock_message(lock) for lock in locks))
        self.locks = locks


def lock_path(target: Path) -> Path:
    """Return the path of LibreOffice's lock file for ``target``, ``.~lock.<name>#``."""
    return target.with_name(f"{LOCK_PREFIX}{target.name}{LOCK_SUFFIX}")


def _is_word_lock_for(lock_name: str, target_name: str) -> bool:
    """Return whether ``lock_name`` may be Word's owner file for a file called ``target_name``.

    Word names it ``~$`` and the document's name, dropping the name's first character when
    the part before the ending is 7 characters long and its first two when it is 8 or more
    (``Lorem Ipsum - G.docx`` gives ``~$rem Ipsum - G.docx``). So a ``~$`` name counts when
    the rest of it is the end of ``target_name`` and at most two characters shorter. Letter
    case is ignored, as Windows ignores it.
    """
    if not lock_name.startswith(WORD_LOCK_PREFIX):
        return False
    rest = lock_name[len(WORD_LOCK_PREFIX) :].casefold()
    name = target_name.casefold()
    return rest != "" and len(rest) >= len(name) - 2 and name.endswith(rest)


def _word_lock_path(target: Path) -> Path | None:
    """Return Word's owner file for ``target`` in its folder, or None when there is none.

    A missing folder holds no lock. Only names are compared; no file is opened.

    Raises:
        OSError: the folder exists but cannot be listed.

    """
    try:
        entries = sorted(target.parent.iterdir())
    except FileNotFoundError:
        return None
    for entry in entries:
        if entry.name.casefold() != target.name.casefold() and _is_word_lock_for(
            entry.name, target.name
        ):
            return entry
    return None


def find_lock(target: Path) -> LockFile | None:
    """Return the lock file beside ``target``, or None when there is none.

    LibreOffice's lock (:func:`lock_path`) is looked for first, then Word's owner file: any
    ``~$`` file in the same folder whose name after ``~$`` is the end of ``target``'s name
    and at most two characters shorter, letter case ignored (Word drops up to two leading
    characters of a long name). A lock file is only looked at, never opened or deleted:
    its contents name the user.

    Raises:
        OSError: the folder cannot be read, so whether a lock exists is unknown.

    """
    for lock in (lock_path(target), _word_lock_path(target)):
        if lock is None:
            continue
        try:
            modified = lock.stat().st_mtime
        except FileNotFoundError:
            continue
        return LockFile(path=lock, target=target, modified=datetime.fromtimestamp(modified))
    return None


def lock_message(lock: LockFile) -> str:
    """Return what the user is told about ``lock``: the file, the lock's date and the fix.

    Word's owner file is hidden, so for a Word lock the message also says how to see it.
    """
    message = (
        f"{lock.target.name} is open in another program: its lock file {lock.path.name} is "
        f"dated {lock.modified:%Y-%m-%d %H:%M}. If no program has it open, a crash left the "
        f"lock behind; delete {lock.path.name} to clear it."
    )
    if lock.path.name.startswith(WORD_LOCK_PREFIX):
        message += (
            " It is a hidden file: turn on Hidden items in File Explorer's View menu to see it."
        )
    return message


def ensure_unlocked(targets: Iterable[Path]) -> None:
    """Check every target for a lock file before anything is written.

    ``service`` passes every file it would write, so one lock stops the whole run.

    Raises:
        FileLockedError: at least one target has a lock file; every lock found is listed.

    """
    locks = tuple(lock for target in targets if (lock := find_lock(target)) is not None)
    if locks:
        raise FileLockedError(locks)


class TargetExistsError(FileSafetyError):
    """The file to write already exists; it was left as it was."""


class WriteError(FileSafetyError):
    """The file could not be written; the original, if any, is unchanged."""


def _flush_to_disk(handle: BufferedWriter) -> None:
    """Push ``handle``'s bytes to the disk before the file is renamed or kept."""
    handle.flush()
    os.fsync(handle.fileno())


def _remove_quietly(path: Path) -> None:
    """Delete ``path`` if it is there; a failure is ignored so the first error is the one seen.

    Only ever called on a file this module made in the same run.
    """
    with contextlib.suppress(OSError):
        path.unlink()


def _pause(seconds: float) -> None:
    """Wait ``seconds`` between rename tries; the tests replace this so none of them sleeps."""
    time.sleep(seconds)


def _rename_patiently(
    move: Callable[[Path], object],
    destination: Path,
    before_try: Callable[[], None] | None = None,
) -> None:
    """Call ``move(destination)``, trying again while Windows reports a file in use.

    ``move`` is a temporary file's bound ``rename`` or ``replace``. A sharing violation or
    "access denied" (``PermissionError``) usually means another program has a file open for
    a moment, so up to :data:`RENAME_TRIES` tries are made, :data:`RENAME_WAIT` seconds
    apart. Any other error, ``FileExistsError`` included, ends it at once.

    ``before_try``, when given, is called immediately before every try, the first included;
    whatever it raises ends the call, with no further try.

    Raises:
        OSError: the last try failed, or the rename failed for another reason.

    """
    for _ in range(RENAME_TRIES - 1):
        if before_try is not None:
            before_try()
        try:
            move(destination)
        except PermissionError:
            _pause(RENAME_WAIT)
        else:
            return
    if before_try is not None:
        before_try()
    move(destination)


def _write_temp(folder: Path, data: bytes) -> Path:
    """Write ``data`` to a new temporary file in ``folder`` and return its path.

    The file is removed again if writing fails.

    Raises:
        OSError: the file could not be made or written.

    """
    descriptor, name = tempfile.mkstemp(prefix=TEMP_PREFIX, suffix=TEMP_SUFFIX, dir=folder)
    temp = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            _flush_to_disk(handle)
    except BaseException:
        _remove_quietly(temp)
        raise
    return temp


def _exists_message(target: Path) -> str:
    """Return the message for a name that is already taken."""
    return f"{target.name} already exists; nothing was written over it"


def write_new(target: Path, data: bytes) -> None:
    """Write ``data`` as the new file ``target``, which must not exist yet.

    The bytes go to a temporary file in the same folder and are renamed to ``target`` only
    when complete, so a stopped run leaves no file of that name and no temporary file. The
    rename is tried again while Windows reports a file in use (:func:`_rename_patiently`).
    The folder is not made: a missing folder is a :class:`WriteError`.

    Raises:
        FileLockedError: a lock file sits beside ``target``.
        TargetExistsError: ``target`` exists; it is left as it was.
        WriteError: the file could not be written; nothing is left behind.

    """
    ensure_unlocked([target])
    if target.exists():
        raise TargetExistsError(_exists_message(target))
    try:
        temp = _write_temp(target.parent, data)
    except OSError as error:
        raise WriteError(f"could not write {target.name}: {error}") from error
    try:
        _rename_patiently(temp.rename, target)
    except FileExistsError as error:
        _remove_quietly(temp)
        raise TargetExistsError(_exists_message(target)) from error
    except OSError as error:
        _remove_quietly(temp)
        raise WriteError(f"could not write {target.name}: {error}") from error
    except BaseException:
        _remove_quietly(temp)
        raise


class BackupError(FileSafetyError):
    """The backup could not be made; nothing was written and the original is unchanged."""


@dataclass(frozen=True)
class _Backup:
    """A backup this run made, and whether this run also made its ``_backups`` folder."""

    path: Path
    made_folder: bool


def backup_names(name: str, now: datetime) -> Iterator[str]:
    """Yield the names a backup of ``name`` made at ``now`` may take, in the order tried.

    The date alone first, ``<stem> 2026-12-05<suffix>``; then the date and the time to the
    minute, ``<stem> 2026-12-05 1432<suffix>`` (no colon, which Windows does not allow in a
    name); then that with a count, `` (2)``, `` (3)`` and on.
    """
    path = PurePath(name)
    day = f"{path.stem} {now:%Y-%m-%d}"
    minute = f"{day} {now:%H%M}"
    yield f"{day}{path.suffix}"
    yield f"{minute}{path.suffix}"
    for count in itertools.count(2):
        yield f"{minute} ({count}){path.suffix}"


def _backup_failed(original: Path, reason: object) -> str:
    """Return the message for a backup that could not be made."""
    return (
        f"could not back up {original.name} into {BACKUPS_FOLDER}, so nothing was written: {reason}"
    )


def _remove_folder_if_made(folder: Path, made: bool) -> None:
    """Remove ``folder`` if this run made it and it is empty; anything else is left alone."""
    if made:
        with contextlib.suppress(OSError):
            folder.rmdir()


def _discard_backup(backup: _Backup) -> None:
    """Remove a backup this run made, and its ``_backups`` folder if this run made that too."""
    _remove_quietly(backup.path)
    _remove_folder_if_made(backup.path.parent, backup.made_folder)


def _store_backup(original: Path, data: bytes, now: datetime) -> _Backup:
    """Write ``data`` as a new backup of ``original`` in the ``_backups`` folder beside it.

    The bytes go to a temporary file in ``_backups`` first, which is then renamed to each name
    from :func:`backup_names` in turn. ``Path.rename`` refuses a name that exists, so an
    existing backup is never replaced, and a stopped run never leaves half a backup under a
    dated name. A rename refused because a file is in use is tried again
    (:func:`_rename_patiently`). On failure, the temporary file and a folder this call made
    are removed, whether it failed or the run was interrupted.

    Raises:
        BackupError: the folder or the copy could not be made.

    """
    folder = original.parent / BACKUPS_FOLDER
    made_folder = False
    try:
        try:
            folder.mkdir()
            made_folder = True
        except FileExistsError:
            pass
        temp = _write_temp(folder, data)
    except OSError as error:
        _remove_folder_if_made(folder, made_folder)
        raise BackupError(_backup_failed(original, error)) from error
    except BaseException:
        _remove_folder_if_made(folder, made_folder)
        raise
    for name in itertools.islice(backup_names(original.name, now), MAX_NAME_TRIES):
        backup = folder / name
        try:
            _rename_patiently(temp.rename, backup)
        except FileExistsError:
            continue
        except OSError as error:
            _remove_quietly(temp)
            _remove_folder_if_made(folder, made_folder)
            raise BackupError(_backup_failed(original, error)) from error
        except BaseException:
            _remove_quietly(temp)
            _remove_folder_if_made(folder, made_folder)
            raise
        return _Backup(path=backup, made_folder=made_folder)
    _remove_quietly(temp)
    _remove_folder_if_made(folder, made_folder)
    raise BackupError(_backup_failed(original, f"{MAX_NAME_TRIES} backup names are taken"))


def make_backup(original: Path, *, now: datetime | None = None) -> Path:
    """Copy ``original`` into the ``_backups`` folder beside it and return the copy's path.

    The folder is made if it is not there. The name is dated (:func:`backup_names`); a
    backup is never replaced. ``now`` defaults to the current local time.

    Raises:
        BackupError: the original could not be read, or the copy could not be made; nothing
            is left behind.

    """
    try:
        data = original.read_bytes()
    except OSError as error:
        raise BackupError(_backup_failed(original, error)) from error
    return _store_backup(original, data, datetime.now() if now is None else now).path


class _TargetChangedError(Exception):
    """The file being replaced was changed or deleted by another program after it was read."""


def _stat_signature(info: os.stat_result) -> tuple[int, int]:
    """Return a file's size and modified time in nanoseconds, the pair that shows a change."""
    return (info.st_size, info.st_mtime_ns)


def _unchanged_check(target: Path, signature: tuple[int, int]) -> Callable[[], None]:
    """Return a check that raises :class:`_TargetChangedError` unless ``target`` is as read.

    The check stats ``target`` again and compares its size and modified time with
    ``signature``; a file that has vanished counts as changed.
    """

    def check() -> None:
        try:
            now = _stat_signature(target.stat())
        except FileNotFoundError as error:
            raise _TargetChangedError from error
        if now != signature:
            raise _TargetChangedError

    return check


_KEPT_ATTRIBUTES: int = stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM
"""The only attributes a replaced file keeps: Hidden and System. Read-only is refused up
front and no other attribute is copied."""


_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_SET_FILE_ATTRIBUTES = _kernel32.SetFileAttributesW
_SET_FILE_ATTRIBUTES.argtypes = (wintypes.LPCWSTR, wintypes.DWORD)
_SET_FILE_ATTRIBUTES.restype = wintypes.BOOL


def _set_attributes(path: Path, attributes: int) -> None:
    """Set ``path``'s Windows file attributes to exactly ``attributes``.

    Raises:
        OSError: Windows refused; the error code is the call's last error.

    """
    if not _SET_FILE_ATTRIBUTES(str(path), attributes):
        raise ctypes.WinError(ctypes.get_last_error())


def _keep_attributes(target: Path, old_attributes: int) -> None:
    """Give the new ``target`` the Hidden and System bits the file it replaced had.

    The new file's other attributes are kept. This is best effort: the file is already
    written correctly, so a failure only logs a warning and raises nothing.
    """
    wanted = old_attributes & _KEPT_ATTRIBUTES
    if not wanted:
        return
    try:
        _set_attributes(target, target.stat().st_file_attributes | wanted)
    except OSError as error:
        _log.warning(
            "attributes not copied file=%s wanted=%#x error=%s", target.name, wanted, error
        )


def _read_only_reason(target: Path) -> str | None:
    """Return why ``target`` is refused for being read-only, or None when it is not."""
    try:
        attributes = target.stat().st_file_attributes
    except OSError:
        return None
    if attributes & stat.FILE_ATTRIBUTE_READONLY:
        return (
            f"{target.name} is read-only, so nothing was written; clear Read-only in the "
            "file's Properties to replace it"
        )
    return None


def _backups_reason(target: Path) -> str | None:
    """Return why no backup of ``target`` can go in ``_backups``, or None when one can."""
    backups = target.parent / BACKUPS_FOLDER
    try:
        unusable = backups.exists() and not backups.is_dir()
    except OSError:
        return None
    if unusable:
        return _backup_failed(target, f"{BACKUPS_FOLDER} is here but is not a folder")
    return None


def refusal(target: Path) -> str | None:
    """Return why replacing ``target`` would be refused before anything is written, or None.

    These are the refusals :func:`replace_with_backup` makes from the file's state alone, so
    a command can find them for every file before it replaces the first: ``target`` is
    read-only (set on purpose to protect a finished copy), or the ``_backups`` folder beside it
    is a file. A lock file, a change since the file was judged and a failure while writing can
    only be found at the write. A missing or unreadable ``target`` gives None;
    :func:`replace_with_backup` reports that itself.
    """
    return _read_only_reason(target) or _backups_reason(target)


def replace_with_backup(
    target: Path,
    data: bytes,
    *,
    now: datetime | None = None,
    expected: bytes | None = None,
) -> Path | None:
    """Replace ``target`` with ``data`` after a dated backup, in the order of spec section 7.2.

    1. A lock file beside ``target`` stops it.
    2. If ``target`` already holds exactly ``data``, nothing is written, no backup is made,
       and None is returned. (A command that compares Word sheets by rendering them does
       that before calling this.) If ``expected`` is given and ``target`` holds other bytes,
       it changed since the caller judged it: that is refused, before any backup or write.
       A read-only ``target``, or a ``_backups`` that is a file, is refused here (:func:`refusal`),
       before any backup.
    3. ``target`` is copied into ``_backups`` (:func:`make_backup`'s names).
    4. ``data`` is written under a temporary name and renamed over ``target``; while Windows
       reports ``target`` in use, the rename is tried again (:func:`_rename_patiently`).

    If the file it replaced was Hidden or System, the new file is made so too, on the
    best-effort basis of :func:`_keep_attributes`: a failure to set them is logged as a
    warning and does not fail the replace. No other attribute is copied.

    The size and modified time of ``target`` are noted before it is read, and checked again
    right after the read and immediately before every try at step 4. If another program
    changed it during the read, nothing is written and no backup is made. If it changed or
    was deleted later, nothing is written: the temporary file is removed, ``target`` is
    left as that program wrote it, and the backup just made is kept as a copy of the file
    as it was read.

    If step 4 fails or the run is interrupted before ``target`` is replaced, the backup just
    made is removed, so a stopped run leaves nothing behind and ``target`` is unchanged. ``now``
    defaults to the current local time.

    Returns:
        The backup's path, or None when nothing was written.

    Raises:
        FileLockedError: a lock file sits beside ``target``; no backup is made.
        FileSafetyError: ``target`` does not exist (a missing file is written with
            :func:`write_new`).
        BackupError: the backup could not be made, or ``_backups`` is a file
            (:func:`refusal`); nothing is written.
        WriteError: Nothing was written, for one of these causes:

            - ``expected`` was given and ``target`` no longer holds those bytes (no backup is
              made).
            - ``target`` is read-only (:func:`refusal`; no backup is made).
            - ``target`` could not be read or replaced (it may be open in an editor); it is
              unchanged and no backup is left.
            - ``target`` changed while it was being read (no backup is made) or while it was
              being replaced (the backup is kept); either way it is as the other program left
              it.

    """
    ensure_unlocked([target])
    try:
        # Stat before reading: a change during the read then shows up as a mismatch later.
        info = target.stat()
        existing = target.read_bytes()
        # Stat again: bytes read while the file was changing may not be the earlier version.
        _unchanged_check(target, _stat_signature(info))()
    except _TargetChangedError as error:
        raise WriteError(
            f"{target.name} changed while it was being replaced; nothing was written. "
            "Run the command again."
        ) from error
    except FileNotFoundError as error:
        raise FileSafetyError(
            f"{target.name} does not exist, so there is nothing to replace"
        ) from error
    except OSError as error:
        raise WriteError(
            f"could not read {target.name}; it may be open in an editor: {error}"
        ) from error
    if existing == data:
        return None
    if expected is not None and existing != expected:
        raise WriteError(
            f"{target.name} changed after it was checked; nothing was written. "
            "Run the command again."
        )
    if (reason := _read_only_reason(target)) is not None:
        raise WriteError(reason)
    if (reason := _backups_reason(target)) is not None:
        raise BackupError(reason)
    backup = _store_backup(target, existing, datetime.now() if now is None else now)
    try:
        temp = _write_temp(target.parent, data)
    except OSError as error:
        _discard_backup(backup)
        raise WriteError(
            f"could not write the new {target.name}: {error}. It is unchanged, and the "
            "backup just made was removed."
        ) from error
    except BaseException:
        _discard_backup(backup)
        raise
    try:
        _rename_patiently(temp.replace, target, _unchanged_check(target, _stat_signature(info)))
    except _TargetChangedError as error:
        _remove_quietly(temp)
        raise WriteError(
            f"{target.name} changed while it was being replaced; nothing was written. A "
            f"copy of the file as it was read is in {BACKUPS_FOLDER}. Run the command again."
        ) from error
    except OSError as error:
        _remove_quietly(temp)
        _discard_backup(backup)
        raise WriteError(
            f"could not replace {target.name}; it may be open in an editor ({error}). It is "
            "unchanged, and the backup just made was removed."
        ) from error
    except BaseException:
        # An interrupt can arrive just after the replace worked. The temporary file being
        # gone is then the only proof the target was replaced, and the backup must stay.
        if temp.exists():
            _remove_quietly(temp)
            _discard_backup(backup)
        raise
    _keep_attributes(target, info.st_file_attributes)
    return backup.path


class AsNameError(FileSafetyError):
    """The name given to ``--as`` was refused; nothing was written."""


@dataclass(frozen=True)
class ProposedName:
    """The name ``build`` proposes when the usual name is taken, and what to warn with it.

    ``warning`` is None for the plain ``(new)`` name. From ``(new 2)`` on it is a sentence,
    ready to print after the name, that says how many ``(new)`` copies of the file the
    folder already holds and asks the user to tidy up their names. It names only files.
    """

    name: str
    warning: str | None


def name_problem(name: str) -> str | None:
    """Return why ``name`` cannot be the name of a file Windows can hold unchanged, or None.

    This covers the characters, a leading or trailing space, the prefixes this tool keeps for
    lock and temporary files, and the names Windows keeps for devices. It says nothing about
    the suffix or whether the file exists.
    """
    if "/" in name or "\\" in name:
        return "give a file name only, without a folder"
    if any(ord(character) < 32 or character in _NOT_IN_A_WINDOWS_NAME for character in name):
        return (
            "the name holds a character Windows does not allow "
            '(< > : " | ? * or a control character)'
        )
    if name != name.strip():
        return "the name starts or ends with a space"
    if name.startswith(LOCK_PREFIX):
        return "names starting .~lock. are lock files"
    if name.startswith(WORD_LOCK_PREFIX):
        return f"names starting {WORD_LOCK_PREFIX} are Word's lock files"
    if name.startswith(TEMP_PREFIX):
        return f"names starting {TEMP_PREFIX} are kept for temporary files"
    if name.split(".")[0].rstrip().upper() in _WINDOWS_DEVICE_NAMES:
        return "the name is one Windows keeps for a device"
    return None


class AsNameExistsError(AsNameError):
    """An ``--as`` name that is already a file in the folder."""


def _as_name_problem(name: str, suffix: str) -> str | None:
    """Return why ``name`` cannot be an ``--as`` name ending in ``suffix``, or None."""
    if "/" in name or "\\" in name:
        return "give a file name only, without a folder"
    if not name.lower().endswith(suffix.lower()) or len(name) <= len(suffix):
        return f"the name must end in {suffix}"
    return name_problem(name)


def check_as_name(name: str, *, folder: Path, suffix: str, allow_existing: bool = False) -> Path:
    """Return the path ``--as <name>`` names in ``folder``, or refuse the name.

    The name must be a bare file name (no folder), end in ``suffix`` (``.docx`` for
    ``build``, ``.cho`` for ``import``; letter case ignored), be a name Windows can hold
    unchanged, and not exist in ``folder``. ``--as`` never replaces a file on its own: a caller
    that judges an existing file itself (``build --overwrite`` for a sheet it wrote) passes
    ``allow_existing`` and takes over that judging.

    Raises:
        AsNameExistsError: the name exists; the message says so and no more, for the caller to
            add what it does about it.
        AsNameError: the name is refused for another reason; the message starts ``--as``.

    """
    problem = _as_name_problem(name, suffix)
    if problem is not None:
        raise AsNameError(f"--as {name!r}: {problem}")
    target = folder / name
    if target.exists() and not allow_existing:
        raise AsNameExistsError(f"--as {name!r}: {name} already exists in {folder.name}")
    return target


def _count_new_copies(target: Path) -> int:
    """Count the files beside ``target`` named ``<stem> (new)`` or ``<stem> (new <number>)``.

    The ending must be ``target``'s; letter case is ignored, as Windows ignores it. A folder
    with such a name is not counted.

    Raises:
        OSError: the folder cannot be listed.

    """
    pattern = re.compile(
        rf"{re.escape(target.stem)} \({re.escape(NEW_NOTE)}(?: [0-9]+)?\)"
        rf"{re.escape(target.suffix)}",
        re.IGNORECASE,
    )
    return sum(
        1 for entry in target.parent.iterdir() if pattern.fullmatch(entry.name) and entry.is_file()
    )


def _new_copies_warning(target: Path, copies: int) -> str:
    """Return the warning printed with a proposed ``(new 2)`` or higher name."""
    if copies == 1:
        counted = f"1 ({NEW_NOTE}) copy of {target.name} already exists"
    else:
        counted = f"{copies} ({NEW_NOTE}) copies of {target.name} already exist"
    return f"{counted} in this folder; consider tidying up the file names."


def proposed_name(target: Path) -> ProposedName:
    """Return the name ``build`` proposes when ``target`` is taken, with any warning.

    The usual name with a space and ``(new)`` before the file type,
    ``<Song> - G (new).docx``. If that is taken too, ``(new 2)``, ``(new 3)`` and on: the
    first name not in the folder, so ``--as`` accepts it. From ``(new 2)`` on, the result
    also carries a warning naming how many ``(new)`` copies of ``target`` the folder holds
    (:class:`ProposedName`).

    Raises:
        FileSafetyError: :data:`MAX_NAME_TRIES` names are all taken.
        OSError: the folder cannot be listed.

    """
    for count in range(1, MAX_NAME_TRIES + 1):
        note = NEW_NOTE if count == 1 else f"{NEW_NOTE} {count}"
        name = f"{target.stem} ({note}){target.suffix}"
        if not (target.parent / name).exists():
            warning = None if count == 1 else _new_copies_warning(target, _count_new_copies(target))
            return ProposedName(name=name, warning=warning)
    raise FileSafetyError(
        f"no free name for a new copy of {target.name}: {MAX_NAME_TRIES} names are taken"
    )


# ---------- the written record ----------

RECORD_NAME = "written.json"
"""The record's file name, inside the ``_backups`` folder beside the files it covers."""


class Written(enum.Enum):
    """How a file compares with what a command last wrote under its name."""

    NEVER = "never written by a command"
    UNCHANGED = "as it was written"
    EDITED = "changed since it was written"


def _record_path(target: Path) -> Path:
    """Return where the record covering ``target`` is kept."""
    return target.parent / BACKUPS_FOLDER / RECORD_NAME


def _load_record(target: Path) -> dict[str, str]:
    """Return the record covering ``target``.

    The result is empty when there is no record or its contents are not a JSON object.

    Raises:
        OSError: The record exists but cannot be read.

    """
    try:
        loaded = json.loads(_record_path(target).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (ValueError, RecursionError):
        return {}
    if not isinstance(loaded, dict):
        return {}
    return {str(name): str(digest) for name, digest in loaded.items()}


def _read_record(target: Path) -> dict[str, str]:
    """Return the record covering ``target``; empty when there is none or it cannot be read."""
    try:
        return _load_record(target)
    except OSError as error:
        _log.warning(
            "the record of written files beside %s cannot be read, so it is treated as "
            "edited by hand: %s",
            target.name,
            error,
        )
        return {}


def _record_not_saved(path: Path, error: OSError) -> str:
    """Return the message for a record that could not be written."""
    return f"{path}: the record of written files could not be saved: {error}"


def record_written(target: Path, data: bytes) -> None:
    """Note that ``target`` now holds ``data``, written by a command.

    The record is the tool's own file and is rewritten freely (spec section 7.2 covers the
    user's files, not this one). It is written under a temporary name and renamed.

    An entry for the same name in another letter case (the same file on Windows, where a
    replace gives the file its new spelling) is dropped, so the record has one entry per file.

    A record that exists but cannot be read is not overwritten, so one unreadable moment does
    not lose the entries of the other files; a record that holds no valid JSON object is
    replaced.

    Raises:
        WriteError: The record could not be read or written; no temporary file is left. The command
            treats this as "the file was written, but its record was not saved".

    """
    path = _record_path(target)
    try:
        record = _load_record(target)
    except OSError as error:
        raise WriteError(_record_not_saved(path, error)) from error
    # An entry for the same name in another letter case is the same file on Windows: keep one.
    wanted = os.path.normcase(target.name)
    record = {name: digest for name, digest in record.items() if os.path.normcase(name) != wanted}
    record[target.name] = hashlib.sha256(data).hexdigest()
    text = json.dumps(record, indent=2, sort_keys=True) + "\n"
    try:
        path.parent.mkdir(exist_ok=True)
        temporary = _write_temp(path.parent, text.encode("utf-8"))
    except OSError as error:
        raise WriteError(_record_not_saved(path, error)) from error
    try:
        _rename_patiently(temporary.replace, path)
    except OSError as error:
        _remove_quietly(temporary)
        raise WriteError(_record_not_saved(path, error)) from error
    except BaseException:
        _remove_quietly(temporary)
        raise


def is_recorded(target: Path) -> bool:
    """Whether the record beside ``target`` has an entry for its name, as the OS compares names.

    The file itself is not read, so a file that was deleted still counts. A record that cannot
    be read has no entries.
    """
    wanted = os.path.normcase(target.name)
    return any(os.path.normcase(name) == wanted for name in _read_record(target))


def judge_written(target: Path) -> Written:
    """Say whether ``target`` still holds what a command last wrote under its name.

    A file with no entry in the record, or whose record cannot be read, was never written by
    a command as far as the tool can tell, so it is treated as the user's own.

    Raises:
        OSError: ``target`` cannot be read.

    """
    wanted = os.path.normcase(target.name)
    record = _read_record(target)
    digest = next((record[name] for name in record if os.path.normcase(name) == wanted), None)
    if digest is None:
        return Written.NEVER
    if hashlib.sha256(target.read_bytes()).hexdigest() == digest:
        return Written.UNCHANGED
    return Written.EDITED
