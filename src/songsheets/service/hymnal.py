"""Which hymnals a service uses, and a song's numbers in them (design section 4.4).

A service may sing from several hymnals, each with a code in song sources and an acronym
printed for it. Hymnal numbers are printed only when a hymnal is chosen. The choice is the
first of: the command line, the service description, the church's defaults file, nothing.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from songsheets.chordpro import ChordProError, Song, parse_hymnal_line

DEFAULTS_NAME = "service-defaults.txt"
"""A church's defaults file, kept in the church's own folder, above its service folders."""
NONE = "none"
"""The value that says: print no hymnal numbers."""

__all__ = [
    "DEFAULTS_NAME",
    "NONE",
    "Choice",
    "Defaults",
    "Hymnal",
    "HymnalError",
    "check_code",
    "check_codes",
    "choose",
    "find_defaults",
    "read_defaults",
    "song_number",
    "song_numbers",
]

_CODE = re.compile(r"[A-Za-z][A-Za-z0-9]{0,11}")
_SETTING = re.compile(r"^\s*([A-Za-z-]+)\s*:\s*(.*?)\s*$")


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

    ``source`` says where the choice came from, in words the command prints. ``notes`` say
    why the church's acronyms were not read, when they were not.
    """

    hymnals: tuple[Hymnal, ...]
    source: str
    notes: tuple[str, ...] = ()

    @property
    def names(self) -> str:
        """The acronyms as a person writes them, ``TWC, GS``, or ``none``."""
        return ", ".join(hymnal.acronym for hymnal in self.hymnals) or NONE

    def named(self, word: str) -> Hymnal | None:
        """Return the hymnal whose code or acronym is ``word``, or None."""
        return next((hymnal for hymnal in self.hymnals if hymnal.is_named(word)), None)


@dataclass(frozen=True)
class Defaults:
    """What a church's defaults file says: its ``hymnal`` value, and its printed acronyms."""

    hymnal: str | None = None
    acronyms: tuple[Hymnal, ...] = ()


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


def read_defaults(path: Path) -> Defaults:
    """Return what a defaults file says.

    The file is plain text, UTF-8: one ``name: value`` per line, blank lines and lines
    starting with ``#`` ignored. ``hymnal`` lists the church's hymnals; each
    ``hymnal-acronym: GSC GS`` gives the acronym printed for one hymnal code.

    Raises:
        HymnalError: A line is not ``name: value``, names a setting this command does not
            know, sets ``hymnal`` a second time, or is an acronym line that is not two codes or
            uses a word another acronym line has; the message gives the line's number.
        OSError: The file cannot be read.
        UnicodeDecodeError: The file is not UTF-8 text.

    """
    listed: str | None = None
    acronyms: list[Hymnal] = []
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        where = f"{path}, line {number}"
        setting = _SETTING.match(line)
        name = "" if setting is None else setting.group(1).lower()
        if setting is None or name not in ("hymnal", "hymnal-acronym"):
            raise HymnalError(f"{where}: not a setting this command knows: {line.strip()}")
        if name == "hymnal-acronym":
            acronyms.append(_acronym(setting.group(2), where, acronyms))
            continue
        if listed is not None:
            raise HymnalError(f"{where}: hymnal is set twice")
        listed = setting.group(2)
    return Defaults(listed, tuple(acronyms))


def _acronym(value: str, where: str, earlier: Sequence[Hymnal]) -> Hymnal:
    """Read ``GSC GS``: a hymnal's code, then the acronym printed for it."""
    words = value.split()
    if len(words) != 2:
        raise HymnalError(
            f"{where}: hymnal-acronym takes a hymnal's code and then the acronym to print, "
            "such as hymnal-acronym: GSC GS"
        )
    code, acronym = (check_code(word, where) for word in words)
    for word in (code, acronym):
        if any(hymnal.is_named(word) for hymnal in earlier):
            raise HymnalError(f"{where}: {word} is already on another hymnal-acronym line")
    return Hymnal(code, acronym)


def _read(path: Path) -> Defaults:
    """Return what the defaults file says; a file that cannot be read is a ``HymnalError``."""
    try:
        return read_defaults(path)
    except UnicodeDecodeError as error:
        raise HymnalError(f"{path} cannot be read as UTF-8 text") from error
    except OSError as error:
        raise HymnalError(f"{path} cannot be read: {error}") from error


def _acronyms_for(folder: Path) -> tuple[tuple[Hymnal, ...], tuple[str, ...]]:
    """Return the church's acronyms and no note, or none and why the file was not used.

    The hymnals were chosen elsewhere, so a faulty defaults file does not stop the run.
    """
    path = find_defaults(folder)
    if path is None:
        return (), ()
    try:
        return _read(path).acronyms, ()
    except HymnalError as error:
        return (), (f"the church's hymnal acronyms were not read: {error}",)


def choose(*, flag: str | None, no_flag: bool, described: str | None, folder: Path) -> Choice:
    """Choose a service's hymnals from the first place that says anything.

    The order: ``--hymnal <codes>`` or ``--no-hymnal`` on the command line; a ``hymnal:``
    line in the service description (``described``); the nearest defaults file at or above
    ``folder``; and when none says anything, no hymnal, so no numbers are printed. Each place
    may list several hymnals, separated by commas, by code or by acronym.

    Raises:
        HymnalError: Both flags were given, or a list is not hymnal codes (``--hymnal none``
            is refused: use ``--no-hymnal``), or the defaults file decides and cannot be read
            as UTF-8 text. The defaults file is read for acronyms when an earlier place decides,
            but then a fault in it only adds a note. Only the nearest one is read.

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
        acronyms, notes = _acronyms_for(folder)
        return Choice(_listed(flag, "--hymnal", acronyms), "--hymnal", notes)
    if described is not None:
        source = "the service description"
        if described.strip().lower() == NONE:
            return Choice((), source)
        acronyms, notes = _acronyms_for(folder)
        return Choice(_listed(described, source, acronyms), source, notes)
    path = find_defaults(folder)
    if path is not None:
        defaults = _read(path)
        if defaults.hymnal is not None:
            none = defaults.hymnal.strip().lower() == NONE
            hymnals = () if none else _listed(defaults.hymnal, str(path), defaults.acronyms)
            return Choice(hymnals, str(path))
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
