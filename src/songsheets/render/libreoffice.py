"""LibreOffice, the reference renderer (decision D4): .docx to PDF, and .doc to .docx."""

from __future__ import annotations

import contextlib
import shutil
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from .errors import RenderFailedError
from .process import copy_to_new_file, output_tail, run_limited, work_folder
from .programs import LIBREOFFICE, find_program

__all__ = ["LIBREOFFICE_TIMEOUT_S", "LibreOfficeProfile", "convert", "libreoffice_profile"]

LIBREOFFICE_TIMEOUT_S = 150.0
"""The prototype's limit (``Render-Docx.ps1``). A conversion with a fresh profile took
14.5 s on 2026-12-08, one with a warm profile 2.5 s."""

_SOURCES = frozenset({".docx", ".doc"})
_TARGETS = frozenset({"pdf", "docx", "doc"})


@dataclass(frozen=True)
class LibreOfficeProfile:
    """A LibreOffice user profile that several conversions share, to save ~12 s on each.

    Make one with `libreoffice_profile`. Conversions that share it take turns on ``lock``,
    because two LibreOffice processes on one profile get in each other's way. Time spent
    waiting for the lock does not count toward a conversion's ``timeout_s``.
    """

    folder: Path
    lock: threading.Lock = field(default_factory=threading.Lock, compare=False, repr=False)


@contextlib.contextmanager
def libreoffice_profile() -> Iterator[LibreOfficeProfile]:
    """Yield a profile in a temporary folder; the folder is removed when the block ends."""
    with work_folder() as folder:
        yield LibreOfficeProfile(folder / "profile")


def convert(
    source: Path,
    out_dir: Path,
    extension: str,
    *,
    profile: LibreOfficeProfile | None = None,
    timeout_s: float = LIBREOFFICE_TIMEOUT_S,
) -> Path:
    """Convert ``source`` with LibreOffice and return ``out_dir / <source stem>.<extension>``.

    ``source`` is a ``.docx`` or ``.doc`` (any case); ``extension`` is ``"pdf"``,
    ``"docx"`` or ``"doc"``, not the source's own kind. LibreOffice works on a copy in a
    temporary folder, so nothing is written next to ``source``. Raises `FileExistsError`
    when the target exists (before LibreOffice runs), `ProgramMissingError`,
    `RenderTimeoutError`, or `RenderFailedError` when LibreOffice wrote nothing.
    Without ``profile`` the call builds and removes a profile of its own; a ``profile``
    whose `libreoffice_profile` block has ended raises `ValueError`. Time spent waiting for
    a shared profile's lock does not count toward ``timeout_s``. If removing the work folder
    fails after the result was copied, the failure is logged (``work-folder-left``) and the
    target is returned.
    """
    suffix = source.suffix.lower()
    if suffix not in _SOURCES:
        raise ValueError(f"LibreOffice converts .docx and .doc files here, not {source.name}")
    if extension not in _TARGETS or f".{extension}" == suffix:
        raise ValueError(f"cannot convert {source.name} to .{extension}")
    if not source.is_file():
        raise FileNotFoundError(f"{source} does not exist")
    if not out_dir.is_dir():
        raise NotADirectoryError(f"{out_dir} is not a folder")
    target = out_dir / f"{source.stem}.{extension}"
    if target.exists():
        raise FileExistsError(f"{target} already exists; render never replaces a file")
    if profile is not None and not profile.folder.parent.is_dir():
        raise ValueError(f"the LibreOffice profile at {profile.folder} was already removed")
    soffice = find_program(LIBREOFFICE)
    with work_folder(quiet_removal=True) as work, contextlib.ExitStack() as turn:
        if profile is None:
            profile = LibreOfficeProfile(work / "profile")
        else:
            turn.enter_context(profile.lock)
            # The block that made the profile may have ended while this call waited.
            if not profile.folder.parent.is_dir():
                raise ValueError(f"the LibreOffice profile at {profile.folder} was already removed")
        copy = work / f"input{suffix}"
        shutil.copyfile(source, copy)
        out = work / "out"
        out.mkdir()
        # LibreOffice's own temporary files (lu*.tmp), left behind when it is stopped.
        temp = work / "temp"
        temp.mkdir()
        finished = run_limited(
            LIBREOFFICE.name,
            [
                str(soffice),
                f"-env:UserInstallation={profile.folder.as_uri()}",
                "--headless",
                "--norestore",
                "--convert-to",
                extension,
                "--outdir",
                str(out),
                str(copy),
            ],
            timeout_s=timeout_s,
            temp_dir=temp,
        )
        produced = out / f"input.{extension}"
        if not produced.is_file():
            raise RenderFailedError(
                LIBREOFFICE.name,
                0,
                f"wrote no .{extension} file for {source.name}: "
                f"{output_tail(finished.stdout, finished.stderr)}",
            )
        copy_to_new_file(produced, target)
    return target
