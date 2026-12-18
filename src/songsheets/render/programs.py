"""Find the external programs `render` runs, and say where it looked when one is missing."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .errors import ProgramMissingError

__all__ = ["GHOSTSCRIPT", "LIBREOFFICE", "ONLYOFFICE", "POWERSHELL", "Program", "find_program"]


@dataclass(frozen=True)
class Program:
    """An external program and the places it may be installed.

    When ``env_var`` is set in the environment it must hold the program's full, absolute
    path (one pair of surrounding quotes is allowed), and nothing else is tried; a relative
    path is refused. Otherwise each of
    ``path_names`` is looked up in the absolute folders of ``PATH`` (never the current
    folder), then each ``(folder, glob pattern)`` of ``install_folders`` is tried; with
    ``install_first`` the install folders come before ``PATH``, for a program that must be
    the one Windows ships. When a pattern matches more than one file, the one under the
    highest-numbered version folder wins.
    """

    name: str
    env_var: str | None
    path_names: tuple[str, ...]
    install_folders: tuple[tuple[Path, str], ...]
    hint: str
    install_first: bool = False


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

ONLYOFFICE = Program(
    name="OnlyOffice",
    env_var="SONGSHEETS_X2T",
    path_names=("x2t.exe",),
    install_folders=(
        (Path("C:/Program Files/ONLYOFFICE/DesktopEditors/converter"), "x2t.exe"),
        (Path("C:/Program Files (x86)/ONLYOFFICE/DesktopEditors/converter"), "x2t.exe"),
    ),
    hint="Install OnlyOffice Desktop Editors, or set SONGSHEETS_X2T to its x2t.exe.",
)

POWERSHELL = Program(
    name="Windows PowerShell",
    env_var=None,
    path_names=("powershell.exe",),
    install_folders=(
        (
            Path(os.environ.get("SYSTEMROOT", "C:/Windows")) / "System32/WindowsPowerShell/v1.0",
            "powershell.exe",
        ),
    ),
    hint="Windows PowerShell ships with Windows; Word is driven through it.",
    install_first=True,
)


def _version_key(path: Path, root: Path) -> tuple[int, ...]:
    """Return the numbers in the name of the folder directly under ``root`` that holds ``path``."""
    first = path.relative_to(root).parts[0]
    return tuple(int(number) for number in re.findall(r"\d+", first))


def _unquoted(value: str) -> str:
    """Return ``value`` without one pair of surrounding quotes (``"`` or ``'``)."""
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1].strip()
    return value


def _on_path(name: str, search_path: str) -> Path | None:
    """Return the first file called ``name`` in an absolute folder of ``search_path``.

    ``shutil.which`` is not used: on Windows it looks in the current folder first, so a
    ``powershell.exe`` planted in the folder the tool runs from would be run.
    """
    for entry in search_path.split(os.pathsep):
        folder = Path(_unquoted(entry.strip()))
        if not entry.strip() or not folder.is_absolute():
            continue
        candidate = folder / name
        if candidate.is_file():
            return candidate
    return None


def _installed(program: Program, looked: list[str]) -> Path | None:
    """Return the newest file in ``program``'s install folders, adding each place to ``looked``."""
    for root, pattern in program.install_folders:
        looked.append(str(root / pattern))
        matches = [path for path in root.glob(pattern) if path.is_file()]
        if matches:
            return max(matches, key=lambda path: _version_key(path, root))
    return None


def find_program(
    program: Program,
    *,
    environ: Mapping[str, str] | None = None,
    search_path: str | None = None,
) -> Path:
    """Return the path of ``program``, or raise `ProgramMissingError` naming every place looked.

    ``environ`` defaults to the process environment and ``search_path`` to ``PATH``; tests
    pass their own. Relative ``PATH`` entries are ignored.
    """
    env: Mapping[str, str] = os.environ if environ is None else environ
    if program.env_var is not None:
        value = _unquoted(env.get(program.env_var, "").strip())
        if value:
            given = Path(value)
            # A relative path would be looked up from the current folder, like a bare name.
            if not given.is_absolute():
                problem = "which is not an absolute path"
            elif not given.is_file():
                problem = "which is not a file"
            else:
                return given
            raise ProgramMissingError(
                program.name, [f"{program.env_var}={value}, {problem}"], program.hint
            )
    looked: list[str] = []
    if program.install_first and (installed := _installed(program, looked)) is not None:
        return installed
    path = os.environ.get("PATH", "") if search_path is None else search_path
    for name in program.path_names:
        looked.append(f"PATH, for {name}")
        if (found := _on_path(name, path)) is not None:
            return found
    if not program.install_first and (installed := _installed(program, looked)) is not None:
        return installed
    raise ProgramMissingError(program.name, looked, program.hint)
