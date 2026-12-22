"""What an import gives back: the song, the kind of file it came from, and what it noticed.

Every note names a place by section label and line number and never quotes the file's words
(spec section 7.1): the words are the user's, and a note may be printed.
"""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass, field, replace

from songsheets.chordpro import ChordProError, Line, Section, Song, read, write
from songsheets.importers.labels import is_house_label


class SongImportError(ValueError):
    """A file that cannot be imported. The message names the place, never the words there."""


class NoteKind(enum.Enum):
    """Why a note was made."""

    GUESSED = "guessed"
    CHANGED = "changed"
    LEFT_OUT = "left out"


@dataclass(frozen=True)
class Note:
    """One thing the import guessed, changed or left out."""

    kind: NoteKind
    text: str

    def __str__(self) -> str:
        """Return the note as printed: ``guessed: Verse 1, line 4: ...``."""
        return f"{self.kind.value}: {self.text}"


class SourceKind(enum.Enum):
    """The kind of file a song source was read from."""

    HOUSE_CHART = "house chart"
    LOOSE_CHART = "loosely formatted Word chart"
    TEXT_CHART = "chords-over-words text"
    SLIDE_SHEET = "slide lyrics sheet"
    CONGREGATION_SHEET = "congregation lyrics sheet"


@dataclass(frozen=True)
class Imported:
    """A song source read from one file.

    ``numbers`` says the chart was written in numbers. ``key_origin`` says where ``{key}``
    came from (``None`` for a words-only source). ``left_behind`` counts what the Word file
    held that a song source cannot (pictures, comments, highlights: ``docx_io`` keys). ``tabs``
    is counted there even when the tabs were read as spaces and named in a note.
    """

    song: Song
    kind: SourceKind
    numbers: bool = False
    key_origin: str | None = None
    notes: tuple[Note, ...] = ()
    left_behind: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class ImportOptions:
    """What the caller knows that the file does not say.

    ``numbers_key`` is the reference key for a numbers chart (decision D20: the key of the
    folder's most recently saved plain keyed chart); ``None`` gives C. ``ccli_license`` is the
    church's license number, to report a CCLI line that names another; ``None`` skips that. It is
    left out of the repr, so a printed option never holds the number. ``sheet_kind`` is the kind
    of lyrics sheet the file's name gives (a slide or congregation sheet); ``None`` leaves the
    kind to the guess. ``song_name`` is the name of the song's folder: a chart whose title has the
    same letters takes that spelling, and a text file's remark in parentheses gives way to it;
    ``None`` leaves the title as written.
    """

    numbers_key: str | None = None
    ccli_license: str | None = field(default=None, repr=False)
    sheet_kind: SourceKind | None = None
    song_name: str | None = None

    def __post_init__(self) -> None:
        """Refuse a ``sheet_kind`` that is not a kind of lyrics sheet."""
        allowed = (None, SourceKind.SLIDE_SHEET, SourceKind.CONGREGATION_SHEET)
        if self.sheet_kind not in allowed:
            raise ValueError(f"sheet_kind must be a kind of lyrics sheet, not {self.sheet_kind}")


class NoteList:
    """Collects notes in the order they are made."""

    def __init__(self) -> None:
        """Start with no notes."""
        self._notes: list[Note] = []

    def guessed(self, text: str) -> None:
        """Note something the import guessed."""
        self._notes.append(Note(NoteKind.GUESSED, text))

    def changed(self, text: str) -> None:
        """Note something the import wrote differently from the file."""
        self._notes.append(Note(NoteKind.CHANGED, text))

    def left_out(self, text: str) -> None:
        """Note something the import did not carry into the song source."""
        self._notes.append(Note(NoteKind.LEFT_OUT, text))

    def all(self) -> tuple[Note, ...]:
        """Return every note so far."""
        return tuple(self._notes)


_TO_PARENTHESES = str.maketrans("[]{}", "()()")
_CHANGED = "brackets or braces were changed to parentheses"


def has_brackets(text: str) -> bool:
    """Return whether ``text`` holds a square bracket or a curly brace."""
    return any(char in text for char in "[]{}")


def parenthesized(text: str) -> str:
    """Return ``text`` with square brackets and curly braces written as parentheses."""
    return text.translate(_TO_PARENTHESES)


def note_parenthesized(notes: NoteList, place: str) -> None:
    """Note that the brackets or braces on one line or field were changed to parentheses."""
    notes.changed(f"{place}: {_CHANGED}")


def parenthesize_header(song: Song, notes: NoteList) -> Song:
    """Return ``song`` with brackets and braces in its title, authors and copyright changed.

    ChordPro cannot hold them in a header value. Each field changed is noted by its name only.
    """
    values = {name: getattr(song, name) for name in ("title", "composer", "copyright")}
    fixed = {
        name: parenthesized(value) if value is not None and has_brackets(value) else value
        for name, value in values.items()
    }
    for name, value in values.items():
        if fixed[name] != value:
            notes.changed(f"the {name} line held brackets or braces; changed to parentheses")
    return replace(
        song, title=fixed["title"], composer=fixed["composer"], copyright=fixed["copyright"]
    )


def place_of(label: str | None, line: int, *, section: int | None = None) -> str:
    """Return the place a note names: a house label in full, else the line (or section) alone.

    A label the house list does not know may be a line of the song's words, so it is never
    printed. ``section`` is the section's number, for a caller whose ``line`` counts within the
    section rather than in the file: an unknown label is then named ``section 3, line 2``.
    """
    if label is not None and is_house_label(label):
        return f"{label}, line {line}"
    if label is not None and section is not None:
        return f"section {section}, line {line}"
    return f"line {line}"


_HEADER_FIELDS = (
    "title",
    "composer",
    "copyright",
    "ccli",
    "key",
    "tempo",
    "time",
    "roadmap",
    "arrangement",
)


def _kind_of_trouble(texts: list[str]) -> str:
    """Return the kind of character ``texts`` hold that ChordPro cannot, never the text itself."""
    joined = "".join(texts)
    if "[" in joined or "]" in joined:
        return "a square bracket"
    if "{" in joined or "}" in joined:
        return "a curly brace"
    if "\n" in joined or "\r" in joined:
        return "a line break"
    return "text ChordPro cannot hold"


def _line_texts(line: Line) -> list[str]:
    """Return every piece of text a line holds."""
    marks = [mark.text for mark in line.chords]
    if line.lead_in is not None:
        marks.append(line.lead_in.text)
    return [line.lyric, line.text, *line.tokens, *marks]


def _refused(song: Song) -> str:
    """Return where ``write`` refuses ``song`` and the kind of character, never its text."""
    for name in _HEADER_FIELDS:
        value = getattr(song, name)
        if value is not None and not _writes(Song(**{name: value})):
            return f"the {name} line holds {_kind_of_trouble([value])}"
    for number, item in enumerate(song.body, start=1):
        if isinstance(item, Line):
            if not _writes(Song(body=(item,))):
                return f"body item {number} holds {_kind_of_trouble(_line_texts(item))}"
            continue
        bare = Section(item.kind, item.label, (), item.key)
        if not _writes(Song(key=song.key, body=(bare,))):
            return f"section {number} has a label or key with {_kind_of_trouble([item.label])}"
        for line_number, line in enumerate(item.lines, start=1):
            one = Section(item.kind, item.label, (line,), item.key)
            if not _writes(Song(key=song.key, body=(one,))):
                trouble = _kind_of_trouble(_line_texts(line))
                return f"{place_of(item.label, line_number, section=number)} holds {trouble}"
    return "an unknown directive or the song as a whole is not valid ChordPro"


def _writes(song: Song) -> bool:
    """Return whether ``chordpro.write`` accepts ``song``."""
    try:
        write(song)
    except ChordProError:
        return False
    return True


def withhold_license(song: Song, options: ImportOptions, notes: NoteList) -> Song:
    """Return ``song`` without any title, composer or copyright holding the church's license.

    A backstop for a license number that got past the CCLI line reader (spec 7.1a). Each field
    dropped is noted by name only, never with the number.
    """
    number = options.ccli_license
    if not number:
        return song
    found = re.compile(rf"(?<!\d){re.escape(number)}(?!\d)")
    dropped: set[str] = set()
    for name in ("title", "composer", "copyright"):
        value = getattr(song, name)
        if value is not None and found.search(value) is not None:
            dropped.add(name)
            notes.left_out(f"the {name} held the church's CCLI license number; it was not kept")
    return replace(
        song,
        title=None if "title" in dropped else song.title,
        composer=None if "composer" in dropped else song.composer,
        copyright=None if "copyright" in dropped else song.copyright,
    )


def checked_song(song: Song) -> Song:
    """Return ``song`` once it writes as ChordPro and reads back the same.

    Raises:
        SongImportError: ``chordpro.write`` refuses the song, or it reads back changed. The
            message names the place and the kind of character, never the song's words.

    """
    try:
        again = read(write(song))
    except ChordProError:
        raise SongImportError(f"the song source could not be written: {_refused(song)}") from None
    if again != song:
        raise SongImportError("the song source would not read back as written")
    return song
