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

Windows only, like the rest of the toolkit: :func:`write_new` relies on
:meth:`pathlib.Path.rename` refusing a name that exists, which it does on Windows.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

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
