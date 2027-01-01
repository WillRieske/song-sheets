"""A church's defaults file: the settings every one of its services shares (spec section 5.1).

The file is plain text, UTF-8, kept in the church's own folder, above its service folders:
one ``name: value`` per line, blank lines and lines starting with ``#`` ignored. The names
are ``hymnal`` (the hymnal codes, comma-separated, or ``none``), ``church`` (the church's
name) and ``hymnal-acronym`` (``GSC GS``: a hymnal's code, then the acronym printed for it;
one line per hymnal, and the only name that may appear more than once).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from songsheets.service.hymnal import Hymnal, HymnalError, check_code

DEFAULTS_NAME = "service-defaults.txt"
"""A church's defaults file, kept in the church's own folder, above its service folders."""

__all__ = ["DEFAULTS_NAME", "Defaults", "DefaultsError", "find", "read"]

_SETTING = re.compile(r"^\s*([A-Za-z-]+)\s*:\s*(.*?)\s*$")
_NAMES = ("hymnal", "church", "hymnal-acronym")


class DefaultsError(ValueError):
    """A defaults file that cannot be used; the message gives its path and the line."""


@dataclass(frozen=True)
class Defaults:
    """The settings a defaults file holds; a setting the file does not give is None."""

    hymnal: str | None = None
    church: str | None = None
    acronyms: tuple[Hymnal, ...] = ()


def find(folder: Path) -> Path | None:
    """Return the nearest defaults file: in ``folder``, or in the closest folder above it.

    A relative ``folder`` is made absolute first (``.absolute()``, never ``.resolve()``: that
    can turn a mapped drive into a network path), so ``Path(".")`` from inside the service
    folder still finds a file above it.
    """
    folder = folder.absolute()
    for place in (folder, *folder.parents):
        path = place / DEFAULTS_NAME
        if path.is_file():
            return path
    return None


def read(path: Path) -> Defaults:
    """Return the settings of a defaults file.

    Raises:
        DefaultsError: A line is not ``name: value``, names a setting this command does not
            know, gives a setting twice (other than ``hymnal-acronym``) or with no value, or
            is an acronym line that is not two codes or uses a word another acronym line has;
            the message gives the path and the line's number.
        OSError: The file cannot be read.
        UnicodeDecodeError: The file is not UTF-8 text.

    """
    found: dict[str, str] = {}
    acronyms: list[Hymnal] = []
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        setting = _SETTING.match(line)
        name = setting.group(1).lower() if setting is not None else ""
        if setting is None or name not in _NAMES:
            raise DefaultsError(
                f"{path}, line {number}: not a setting this command knows: {line.strip()}"
            )
        where = f"{path}, line {number}"
        if name != "hymnal-acronym" and name in found:
            raise DefaultsError(f"{where}: {name} is set twice")
        if not setting.group(2):
            raise DefaultsError(f"{where}: {name} has no value")
        if name == "hymnal-acronym":
            acronyms.append(_acronym(setting.group(2), where, acronyms))
        else:
            found[name] = setting.group(2)
    return Defaults(found.get("hymnal"), found.get("church"), tuple(acronyms))


def _acronym(value: str, where: str, earlier: list[Hymnal]) -> Hymnal:
    """Read ``GSC GS``: a hymnal's code, then the acronym printed for it."""
    words = value.split()
    if len(words) != 2:
        raise DefaultsError(
            f"{where}: hymnal-acronym takes a hymnal's code and then the acronym to print, "
            "such as hymnal-acronym: GSC GS"
        )
    try:
        code, acronym = (check_code(word, where) for word in words)
    except HymnalError as error:
        raise DefaultsError(str(error)) from error
    for word in (code, acronym):
        if any(hymnal.is_named(word) for hymnal in earlier):
            raise DefaultsError(f"{where}: {word} is already on another hymnal-acronym line")
    return Hymnal(code, acronym)
