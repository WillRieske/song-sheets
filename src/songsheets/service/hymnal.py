"""Which hymnals a service uses, and a song's numbers in them (design section 4.4).

A service may sing from several hymnals, each with a code in song sources and an acronym
printed for it. Hymnal numbers are printed only when a hymnal is chosen. The choice is the
first of: the command line, the service description, the church's defaults file, nothing.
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
    "Hymnal",
    "HymnalError",
    "check_code",
    "check_codes",
    "choose",
    "song_number",
    "song_numbers",
]

_CODE = re.compile(r"[A-Za-z][A-Za-z0-9]{0,11}")


class HymnalError(ValueError):
    """A hymnal setting or a song's hymnal line that cannot be used; the message says why."""


@dataclass(frozen=True)
class Hymnal:
    """A hymnal: its code in song sources and the acronym printed for it, both in capitals."""

    code: str
    acronym: str

    def is_named(self, word: str) -> bool:
        """Say whether ``word`` is the code or the acronym, in any letter case."""
        return word.upper() in (self.code, self.acronym)


@dataclass(frozen=True)
class Choice:
    """The hymnals a service uses, in the order written; none of them for no numbers.

    ``source`` says where the choice came from, in words the command prints.
    """

    hymnals: tuple[Hymnal, ...]
    source: str

    @property
    def names(self) -> str:
        """The acronyms as a person writes them, ``TWC, GS``, or ``none``."""
        return ", ".join(hymnal.acronym for hymnal in self.hymnals) or NONE

    def named(self, word: str) -> Hymnal | None:
        """Return the hymnal whose code or acronym is ``word``, or None."""
        return next((hymnal for hymnal in self.hymnals if hymnal.is_named(word)), None)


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


def check_codes(value: str, where: str) -> tuple[str, ...]:
    """Return the hymnals of a comma-separated list in capitals.

    Raises:
        HymnalError: A place between commas is empty or holds two words, or one of them is not
            a hymnal code (:func:`check_code`), or one is written twice.

    """
    parts = [part.strip() for part in value.split(",")]
    if len(parts) > 1 and "" in parts:
        raise HymnalError(f"{where}: {value!r} has an empty place in its list of hymnals")
    if any(len(part.split()) > 1 for part in parts):
        raise HymnalError(
            f"{where}: {value!r} must separate its hymnals with commas, such as TWC, GS"
        )
    codes = tuple(check_code(part, where) for part in parts)
    _refuse_twice(codes, where)
    return codes


def _refuse_twice(codes: tuple[str, ...], where: str) -> None:
    """Refuse a list that names one hymnal twice."""
    twice = next((code for code in codes if codes.count(code) > 1), None)
    if twice is not None:
        raise HymnalError(f"{where}: the hymnal {twice} is named twice")


def _listed(value: str, where: str, acronyms: tuple[Hymnal, ...]) -> tuple[Hymnal, ...]:
    """Return the hymnals a list names, by code or acronym; one not in ``acronyms`` is both."""
    hymnals = tuple(
        next((hymnal for hymnal in acronyms if hymnal.is_named(word)), Hymnal(word, word))
        for word in check_codes(value, where)
    )
    _refuse_twice(tuple(hymnal.code for hymnal in hymnals), where)
    return hymnals


def choose(
    *,
    flag: str | None,
    no_flag: bool,
    described: str | None,
    default: str | None,
    default_source: str,
    acronyms: tuple[Hymnal, ...] = (),
) -> Choice:
    """Choose a service's hymnals from the first place that says anything.

    The order: ``--hymnal <codes>`` or ``--no-hymnal`` on the command line; a ``hymnal:``
    line in the service description (``described``); the church's defaults file
    (``default``, its ``hymnal`` value, which came from ``default_source``); and when none
    says anything, no hymnal, so no numbers are printed. Each place may list several
    hymnals, separated by commas, by code or by acronym. ``acronyms`` are the church's
    ``hymnal-acronym`` lines (:mod:`songsheets.service.defaults`), which a listed code or
    acronym is matched against. The caller reads the defaults file.

    Raises:
        HymnalError: Both flags were given, or the list that decides is not hymnal codes
            (``--hymnal none`` is refused: use ``--no-hymnal``). A list in a place that an
            earlier place overrides is not checked.

    """
    if flag is not None and no_flag:
        raise HymnalError("--hymnal and --no-hymnal cannot both be given")
    if no_flag:
        return Choice((), "--no-hymnal")
    if flag is not None:
        if flag.strip().lower() == NONE:
            raise HymnalError(
                f"--hymnal {flag.strip()}: use --no-hymnal to print no hymnal numbers"
            )
        return Choice(_listed(flag, "--hymnal", acronyms), "--hymnal")
    for value, source in ((described, "the service description"), (default, default_source)):
        if value is not None:
            if value.strip().lower() == NONE:
                return Choice((), source)
            return Choice(_listed(value, source, acronyms), source)
    return Choice((), "no hymnal is set")


def song_numbers(song: Song) -> tuple[tuple[str, str], ...]:
    """Return ``(code, number)`` of each ``{meta: hymnal ...}`` line outside a section.

    A line stands wherever it is written; ChordPro keeps one inside a verse as a line of the
    verse, so that one is not found. The code and number are as written.

    Raises:
        HymnalError: A hymnal line is not ``hymnal <code> <number>``.

    """
    found: list[tuple[str, str]] = []
    for extra in song.extras:
        try:
            line = parse_hymnal_line(extra.text)
        except ChordProError as error:
            raise HymnalError(str(error)) from error
        if line is not None:
            found.append(line)
    return tuple(found)


def song_number(song: Song, hymnal: Hymnal) -> str | None:
    """Return the song's number in ``hymnal``, from its ``{meta: hymnal ...}`` lines.

    A song source holds one such line per hymnal the song is in:
    ``{meta: hymnal TWC 133}``. The line may hold the hymnal's code or its acronym, in any
    letter case.

    Raises:
        HymnalError: A hymnal line is not ``hymnal <code> <number>``, the line for ``hymnal``
            has a number that is not a whole number, or two lines are for ``hymnal``.

    """
    ours = [(code, number) for code, number in song_numbers(song) if hymnal.is_named(code)]
    if len(ours) > 1:
        raise HymnalError(f"a second {{meta: hymnal ...}} line for {hymnal.code}")
    if not ours:
        return None
    code, number = ours[0]
    if not (number.isascii() and number.isdigit()):
        raise HymnalError(f"{{meta: hymnal {code} {number}}}: the number must be a whole number")
    return number
