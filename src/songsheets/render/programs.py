"""Find the external programs `render` runs, and say where it looked when one is missing."""

from __future__ import annotations

import os
import re
import shutil
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .errors import ProgramMissingError

__all__ = ["GHOSTSCRIPT", "LIBREOFFICE", "POWERSHELL", "Program", "find_program"]


@dataclass(frozen=True)
class Program:
    """An external program and the places it may be installed.

    When ``env_var`` is set in the environment it must hold the program's full path, and
    nothing else is tried. Otherwise each of ``path_names`` is looked up on ``PATH``, then
    each ``(folder, glob pattern)`` of ``install_folders`` is tried. When a pattern matches
    more than one file, the one under the highest-numbered version folder wins.
    """

    name: str
    env_var: str | None
    path_names: tuple[str, ...]
    install_folders: tuple[tuple[Path, str], ...]
    hint: str


LIBREOFFICE = Program(
    name="LibreOffice",
    env_var="SONGSHEETS_SOFFICE",
    # soffice.com is the console launcher: it waits for the conversion and passes on what
    # LibreOffice prints. soffice.exe is a GUI program that returns at once.
    path_names=("soffice.com",),
    install_folders=(
        (Path("C:/Program Files/LibreOffice/program"), "soffice.com"),
        (Path("C:/Program Files (x86)/LibreOffice/program"), "soffice.com"),
    ),
    hint=(
        "Install LibreOffice from libreoffice.org, or set SONGSHEETS_SOFFICE to the full "
        "path of soffice.com."
    ),
)

GHOSTSCRIPT = Program(
    name="Ghostscript",
    env_var="SONGSHEETS_GHOSTSCRIPT",
    path_names=("gswin64c.exe",),
    install_folders=((Path("C:/Program Files/gs"), "gs*/bin/gswin64c.exe"),),
    hint=(
        "Install Ghostscript from ghostscript.com, or set SONGSHEETS_GHOSTSCRIPT to the full "
        "path of gswin64c.exe."
    ),
)

POWERSHELL = Program(
    name="Windows PowerShell",
    env_var=None,
    path_names=("powershell.exe",),
    install_folders=((Path("C:/Windows/System32/WindowsPowerShell/v1.0"), "powershell.exe"),),
    hint="Windows PowerShell ships with Windows; Word is driven through it.",
)


def _version_key(path: Path, root: Path) -> tuple[int, ...]:
    """Return the numbers in the name of the folder directly under ``root`` that holds ``path``."""
    first = path.relative_to(root).parts[0]
    return tuple(int(number) for number in re.findall(r"\d+", first))


def find_program(
    program: Program,
    *,
    environ: Mapping[str, str] | None = None,
    search_path: str | None = None,
) -> Path:
    """Return the path of ``program``, or raise `ProgramMissingError` naming every place looked.

    ``environ`` defaults to the process environment and ``search_path`` to ``PATH``; tests
    pass their own.
    """
    env: Mapping[str, str] = os.environ if environ is None else environ
    if program.env_var is not None:
        value = env.get(program.env_var, "").strip()
        if value:
            given = Path(value)
            if given.is_file():
                return given
            raise ProgramMissingError(
                program.name, [f"{program.env_var}={value}, which is not a file"], program.hint
            )
    looked: list[str] = []
    for name in program.path_names:
        looked.append(f"PATH, for {name}")
        found = shutil.which(name, path=search_path)
        if found is not None:
            return Path(found)
    for root, pattern in program.install_folders:
        looked.append(str(root / pattern))
        matches = [path for path in root.glob(pattern) if path.is_file()]
        if matches:
            return max(matches, key=lambda path: _version_key(path, root))
    raise ProgramMissingError(program.name, looked, program.hint)
