"""Which hymnal a service uses, and a song's number in it (design section 4.4).

Hymnal numbers are printed only when a hymnal is chosen. The choice is the first of: the
command line, the service description, the church's defaults file, nothing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from songsheets.chordpro import ChordProError, Song, parse_hymnal_line

NONE = "none"
"""The value that says: print no hymnal numbers."""

__all__ = [
    "NONE",
    "Choice",
    "HymnalError",
    "check_code",
    "choose",
    "song_number",
]

_CODE = re.compile(r"[A-Za-z][A-Za-z0-9]{0,11}")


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


def choose(
    *,
    flag: str | None,
    no_flag: bool,
    described: str | None,
    default: str | None,
    default_source: str,
) -> Choice:
    """Choose a service's hymnal from the first place that says anything.

    The order: ``--hymnal <code>`` or ``--no-hymnal`` on the command line; a ``hymnal:``
    line in the service description (``described``); the church's defaults file
    (``default``, its ``hymnal`` value, which came from ``default_source``); and when none
    says anything, no hymnal, so no numbers are printed. The caller reads the defaults file.

    Raises:
        HymnalError: Both flags were given, or the code that decides is not a short word
            (``--hymnal none`` is refused: use ``--no-hymnal``). A code in a place that an
            earlier place overrides is not checked.

    """
    if flag is not None and no_flag:
        raise HymnalError("--hymnal and --no-hymnal cannot both be given")
    if no_flag:
        return Choice(None, "--no-hymnal")
    if flag is not None:
        return Choice(_checked(flag, "--hymnal", allow_none=False), "--hymnal")
    if described is not None:
        return Choice(_checked(described, "the service description"), "the service description")
    if default is not None:
        return Choice(_checked(default, default_source), default_source)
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
        try:
            found = parse_hymnal_line(extra.text)
        except ChordProError as error:
            raise HymnalError(str(error)) from error
        if found is None:
            continue
        parts = found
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
