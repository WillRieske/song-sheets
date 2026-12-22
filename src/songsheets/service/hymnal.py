"""Which hymnal a service uses, and a song's number in it (design section 4.4).

Hymnal numbers are printed only when a hymnal is chosen. The choice is the first of: the
command line, the service description, the church's defaults file, nothing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from songsheets.chordpro import Song

DEFAULTS_NAME = "service-defaults.txt"
"""A church's defaults file, kept in the church's own folder, above its service folders."""
NONE = "none"
"""The value that says: print no hymnal numbers."""

__all__ = [
    "DEFAULTS_NAME",
    "NONE",
    "Choice",
    "HymnalError",
    "check_code",
    "choose",
    "find_defaults",
    "read_defaults",
    "song_number",
]

_CODE = re.compile(r"[A-Za-z][A-Za-z0-9]{0,11}")
_SETTING = re.compile(r"^\s*([A-Za-z-]+)\s*:\s*(.*?)\s*$")
_SONG_LINE = re.compile(r"^\{\s*meta\s*:\s*hymnal(?:\s+([^}]*?))?\s*\}$", re.IGNORECASE)


class HymnalError(ValueError):
    """A hymnal setting or a song's hymnal line that cannot be used; the message says why."""


@dataclass(frozen=True)
class Choice:
    """The hymnal a service uses: its code in capitals, or None for no numbers.

    ``source`` says where the choice came from, in words the command prints.
    """

    code: str | None
    source: str


def check_code(value: str, where: str) -> str:
    """Return a hymnal code in capitals; refuse ``none`` and anything that is not a short word.

    A code is a letter, then up to eleven letters and digits: it names a file, so it can
    hold no path separator, colon or space. ``where`` says whose code it is, for the message.

    Raises:
        HymnalError: ``value`` is not such a word, or is ``none`` (which is not a code).

    """
    text = value.strip()
    if text.lower() == NONE:
        raise HymnalError(f"{where}: {value!r} is not a hymnal code")
    if not _CODE.fullmatch(text):
        raise HymnalError(
            f"{where}: the hymnal code {value!r} must be a short word of letters and digits, "
            f"such as TWC, or {NONE!r}"
        )
    return text.upper()


def _checked(value: str, where: str, *, allow_none: bool = True) -> str | None:
    """Return a hymnal code in capitals, or None for ``none``; refuse anything else.

    ``allow_none`` is False for the command line, where ``--no-hymnal`` is the way to say it.
    """
    text = value.strip()
    if text.lower() == NONE:
        if not allow_none:
            raise HymnalError(f"{where} {text}: use --no-hymnal to print no hymnal numbers")
        return None
    return check_code(value, where)


def find_defaults(folder: Path) -> Path | None:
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


def read_defaults(path: Path) -> str | None:
    """Return the ``hymnal`` value of a defaults file, or None when it has no such line.

    The file is plain text, UTF-8: one ``name: value`` per line, blank lines and lines
    starting with ``#`` ignored. ``hymnal`` is the only name known today.

    Raises:
        HymnalError: A line is not ``name: value``, names a setting this command does not
            know, or sets ``hymnal`` a second time; the message gives the line's number.
        OSError: The file cannot be read.
        UnicodeDecodeError: The file is not UTF-8 text.

    """
    found: str | None = None
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        setting = _SETTING.match(line)
        if setting is None or setting.group(1).lower() != "hymnal":
            raise HymnalError(
                f"{path}, line {number}: not a setting this command knows: {line.strip()}"
            )
        if found is not None:
            raise HymnalError(f"{path}, line {number}: hymnal is set twice")
        found = setting.group(2)
    return found


def choose(*, flag: str | None, no_flag: bool, described: str | None, folder: Path) -> Choice:
    """Choose a service's hymnal from the first place that says anything.

    The order: ``--hymnal <code>`` or ``--no-hymnal`` on the command line; a ``hymnal:``
    line in the service description (``described``); the nearest defaults file at or above
    ``folder``; and when none says anything, no hymnal, so no numbers are printed.

    Raises:
        HymnalError: Both flags were given, or a code is not a short word (``--hymnal none``
            is refused: use ``--no-hymnal``), or the defaults file cannot be read as UTF-8
            text. The defaults file is read only when no earlier place decides, and only the
            nearest one is read.

    """
    if flag is not None and no_flag:
        raise HymnalError("--hymnal and --no-hymnal cannot both be given")
    if no_flag:
        return Choice(None, "--no-hymnal")
    if flag is not None:
        return Choice(_checked(flag, "--hymnal", allow_none=False), "--hymnal")
    if described is not None:
        return Choice(_checked(described, "the service description"), "the service description")
    path = find_defaults(folder)
    if path is not None:
        try:
            value = read_defaults(path)
        except UnicodeDecodeError as error:
            raise HymnalError(f"{path} cannot be read as UTF-8 text") from error
        except OSError as error:
            raise HymnalError(f"{path} cannot be read: {error}") from error
        if value is not None:
            return Choice(_checked(value, str(path)), str(path))
    return Choice(None, "no hymnal is set")


def song_number(song: Song, code: str) -> str | None:
    """Return the song's number in the hymnal ``code``, from its ``{meta: hymnal ...}`` lines.

    A song source holds one such line per hymnal the song is in:
    ``{meta: hymnal TWC 133}``. The code is compared without regard to letter case. Every such
    line outside a section is found, wherever it stands; ChordPro keeps one inside a verse as a
    line of the verse, so it is not.

    Raises:
        HymnalError: A hymnal line is not ``hymnal <code> <number>``, the line for ``code``
            has a number that is not a whole number, or two lines are for ``code``.

    """
    number: str | None = None
    for extra in song.extras:
        found = _SONG_LINE.match(extra.text.strip())
        if found is None:
            continue
        parts = (found.group(1) or "").split()
        if len(parts) != 2:
            raise HymnalError(f"{extra.text.strip()}: write it as {{meta: hymnal CODE number}}")
        if parts[0].upper() != code.upper():
            continue
        if number is not None:
            raise HymnalError(f"a second {{meta: hymnal ...}} line for {code.upper()}")
        if not (parts[1].isascii() and parts[1].isdigit()):
            raise HymnalError(
                f"{{meta: hymnal {parts[0]} {parts[1]}}}: the number must be a whole number"
            )
        number = parts[1]
    return number
