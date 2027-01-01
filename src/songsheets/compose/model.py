"""What every builder in :mod:`songsheets.compose` returns, takes and raises."""

import enum
import re
from dataclasses import dataclass

from songsheets.docx_io import Document, Footer, PageSetup, Paragraph
from songsheets.profile import SheetProfile


class ComposeError(ValueError):
    """A song source that cannot be built as the sheet asked for; the message says why."""


TOO_WIDE = "wider than the column and is not cut"
"""The end of both notes about a printed line that is wider than its column."""


CHECK_THE_LAYOUT = "check the layout"
"""The end of every note of column fitting that asks the user to look at the layout."""


def is_layout_note(note: str) -> bool:
    """Whether ``note`` is about the layout of a printed line, not about the song source.

    The notes that a lyric line or a chord line is wider than its column, and the notes of
    column fitting that end in ``check the layout``.
    """
    return note.endswith((TOO_WIDE, CHECK_THE_LAYOUT))


_OUTSIDE = re.compile(r"^item (\d+) outside the sections")


def outside_the_sections(number: int) -> str:
    """Return how a note or error names the ``number``th line outside the sections, from 1."""
    return f"item {number} outside the sections"


def renumbered(note: str, numbers: tuple[int, ...]) -> str:
    """Return ``note`` with a leading :func:`outside_the_sections` naming ``numbers`` instead.

    ``numbers[n - 1]`` is the number to give the line the note calls ``n``. A note that names
    no such line, or a line ``numbers`` does not hold, is returned as it is.
    """
    found = _OUTSIDE.match(note)
    if found is None or not 1 <= int(found[1]) <= len(numbers):
        return note
    return outside_the_sections(numbers[int(found[1]) - 1]) + note[found.end() :]


@dataclass(frozen=True)
class Built:
    """A built sheet and what the build has to tell the user.

    ``notes`` holds one line per thing left out, guessed, dropped or not placed within the
    allowance (spec decision D10, D27 and section 5 rule 3). A note quotes no more than the
    first two words of any line (spec section 7.1).
    """

    document: Document
    notes: tuple[str, ...]


@dataclass(frozen=True)
class FolderChart:
    """The section labels of one chord chart in the song's folder, read by the caller.

    The lyrics sheets use these to say where a road map token's section can be found when the
    song source lacks it (spec section 4.1, "A token that is not in the table", step 2).
    ``name`` is the chart's file name. The caller lists the charts most recently saved first.
    """

    name: str
    labels: tuple[str, ...]


@dataclass(frozen=True)
class PacketOptions:
    """What a chart gains when it is printed inside a combined chords file (rules 3A)."""

    hymnal: str | None = None
    """The hymnal number, printed after the title: ``Lorem  (140)`` (3A item 6a).

    The number may have the hymnal's acronym in front of it: ``GS 517`` prints ``(GS 517)``.
    """
    cues: tuple[str, ...] = ()
    """Cues for the road map line, such as ``capo 3 (Bb)``, printed in bold italic."""
    minor: tuple[bool, ...] = ()
    """One flag per key asked for: a minor one prints its key-change cue as the relative
    minor of the chart key (``modulate to F#m``). Empty prints the chart key."""


class BlockKind(enum.Enum):
    """What one item of a combined file is."""

    DATE = "date"
    SECTION = "section"
    READING = "reading"
    HYMN = "hymn"
    SONG = "song"


@dataclass(frozen=True)
class OutlineBlock:  # not ``Block``: ``compose.roadmap`` has a ``Block`` already
    """One item of a combined file: its kind, a name for reports, and its paragraphs.

    ``name`` is a title, a heading or a reference, never words of a song or reading.
    """

    kind: BlockKind
    name: str
    paragraphs: tuple[Paragraph, ...]


@dataclass(frozen=True)
class Outline:
    """A combined file as its blocks in order, with what its document needs besides."""

    blocks: tuple[OutlineBlock, ...]
    page: PageSetup
    footer: Footer | None
    default_size: float
    sheet: SheetProfile
    notes: tuple[str, ...] = ()
    """What building the blocks has to tell the user: notes on the date line and on headings."""

    def document(self) -> Document:
        """Return the file: every block's paragraphs, in order."""
        paragraphs = tuple(p for block in self.blocks for p in block.paragraphs)
        return Document(paragraphs, self.page, footer=self.footer, default_size=self.default_size)
