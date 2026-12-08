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

BACKUPS_FOLDER: str = "_backups"
"""The folder, inside a song or service folder, that holds dated backups. It is on
``profile.NEVER_READ_FOLDERS``, so no command takes a backup for a chart."""

LOCK_PREFIX: str = ".~lock."
"""LibreOffice's lock file for ``<name>`` is ``.~lock.<name>#``, beside it."""

LOCK_SUFFIX: str = "#"
"""The end of a LibreOffice lock file's name."""

TEMP_PREFIX: str = "~songsheets-"
"""The start of every temporary file this module writes."""

TEMP_SUFFIX: str = ".tmp"
"""The end of every temporary file this module writes: no command reads a ``.tmp`` file, so
one left by a killed process is never taken for a sheet."""


class FileSafetyError(Exception):
    """A write was refused or could not be finished; the file it was for is unchanged."""
