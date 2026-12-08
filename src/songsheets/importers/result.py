"""What an import gives back: the song, the kind of file it came from, and what it noticed.

Every note names a place by section label and line number and never quotes the file's words
(spec section 7.1): the words are the user's, and a note may be printed.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field

from songsheets.chordpro import ChordProError, Song, read, write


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
    held that a song source cannot (pictures, comments, highlights: ``docx_io`` keys).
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
    church's license number, to report a CCLI line that names another; ``None`` skips that.
    """

    numbers_key: str | None = None
    ccli_license: str | None = None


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


def checked_song(song: Song) -> Song:
    """Return ``song`` once it writes as ChordPro and reads back the same.

    Raises:
        SongImportError: ``chordpro.write`` refuses the song, or it reads back changed.

    """
    try:
        again = read(write(song))
    except ChordProError as error:
        raise SongImportError(f"the song source could not be written: {error}") from error
    if again != song:
        raise SongImportError("the song source would not read back as written")
    return song
