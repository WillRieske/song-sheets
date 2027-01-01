"""Sizes, page setup and placement constants: the one place they live.

Every number here is copied from the house format (``docs/song-sheet-formatting-rules.md``) and a
test reads both and fails when they differ. Widths are integers in millipoints (thousandths
of a point); font sizes are in points (Word's half-point sizes are written as floats); page
lengths are in twentieths of a point, as Word stores them.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ALLOWANCE: int = 800
"""How far a chord may sit from its syllable, in millipoints (0.8 pt). A miss of exactly 800
gets no fine space."""

MIN_CHORD_GAP_SPACES: int = 2
"""Two chords are normally at least this many whole body-size spaces apart."""

TIGHT_CHORD_GAP_SPACES: int = 1
"""In a crowded line two chords may be this close, never closer."""

FINE_SPACE_SIZES_PT: tuple[float, ...] = (2, 4, 6, 8, 10)
"""Sizes of the one smaller bold space that may come before a chord."""

SUPERSCRIPT_WIDTH_PERCENT: int = 65
"""A superscript character is this percent of its full-size width."""

SPACED_HYPHEN: str = " - "
"""A hyphen between syllables that spreads a word so each chord sits over its syllable."""

CCLI_LICENSE_ENV: str = "SONGSHEETS_CCLI_LICENSE"
"""The environment variable that holds the church's CCLI license number. The number names
the church, so it is a local setting and never written into the repository."""

SONGS_ENV: str = "SONGSHEETS_SONGS"
"""The user environment variable that holds the Songs folder's path (spec section 10)."""

CONTAINER_FOLDERS: tuple[str, ...] = ("Christmas songs", "Psalms")
"""Folders directly inside ``Songs`` that hold song folders and are not song folders."""

MASHUP_PREFIX: str = "mashup"
"""A folder whose name starts with this (any case) is a mashup, a song of its own."""

NEVER_READ_FOLDERS: tuple[str, ...] = ("__MACOSX", "thumbnail", "CCLI docs", "_backups")
"""Folders inside a song folder that no command looks into."""

MIN_LEAD_IN_INDENT_SPACES: int = 2
"""Fewest regular spaces a line with a lead-in chord is indented by (rules document 2.3, lyric
line item 4, says only "a few spaces"; placement uses this as the least that works)."""

TWIPS_TO_MILLIPOINTS: int = 50
"""One twentieth of a point is 50 millipoints."""

LABELS: tuple[str, ...] = (
    "Verse 1",
    "Verse 2",
    "Chorus",
    "Bridge",
    "Intro",
    "Ending",
    "Instrumental",
    "Interlude",
    "Pre-Chorus",
    "Outro",
    "Tag",
    "Refrain",
    "Reading",
)
"""Section labels of the rules document (2.3), in its order. It is the document's list of
spellings (it has ``Verse 1`` and ``Verse 2`` and no ``Verse 3``), not a closed set of labels."""

ROADMAP_TOKENS: dict[str, str] = {
    "V": "Verse",
    "C": "Chorus",
    "P": "Pre-Chorus",
    "B": "Bridge",
    "I": "Intro",
    "E": "Ending",
    "O": "Outro",
    "R": "Reading",
}
"""Road map initials (rules document 2.2) to the kind of section they stand for.

Each value names the kind, not the labels: the spec's table lets ``I`` mean intro or
instrumental, ``C`` also a refrain, ``P`` also a prechorus. Do not match labels against it."""


@dataclass(frozen=True, kw_only=True)
class ChordStyle:
    """The size of each part of a chord on one kind of sheet, in points.

    ``chords.piece_look`` maps a piece's role to these numbers. Every piece is bold. A field
    named for an accidental, a number or the words is a superscript; ``word_superscript`` says
    whether the words (``sus``, ``maj``, ``add``, ``dim``, ``aug``) are.

    Attributes:
        root_pt: The root's letter or number, the slash and ``N.C.``.
        root_accidental_pt: The root's sharp or flat, superscript.
        set_apart_pt: A root accidental that would be read with the alteration after it,
            superscript.
        minor_pt: The minor ``m``.
        word_pt: ``sus``, ``maj``, ``add``, ``dim`` and ``aug``.
        word_superscript: Whether those words are superscript.
        number_pt: An alteration's digits, superscript.
        bass_pt: The bass's letter or number.
        bass_accidental_pt: The bass's sharp or flat, superscript.

    """

    root_pt: float
    root_accidental_pt: float
    set_apart_pt: float
    minor_pt: float
    word_pt: float
    word_superscript: bool
    number_pt: float
    bass_pt: float
    bass_accidental_pt: float

    def formats(self) -> frozenset[tuple[float, bool]]:
        """Return every (size, superscript) pair a chord in this style can have."""
        return frozenset(
            {
                (self.root_pt, False),
                (self.minor_pt, False),
                (self.bass_pt, False),
                (self.word_pt, self.word_superscript),
                (self.root_accidental_pt, True),
                (self.set_apart_pt, True),
                (self.number_pt, True),
                (self.bass_accidental_pt, True),
            }
        )


REGULAR_CHORDS = ChordStyle(
    root_pt=12,
    root_accidental_pt=12,
    set_apart_pt=12,
    minor_pt=12,
    word_pt=10,
    word_superscript=False,
    number_pt=12,
    bass_pt=12,
    bass_accidental_pt=12,
)
"""The chord style of a regular chart or packet (rules document 2.4)."""

LARGE_PRINT_CHORDS = ChordStyle(
    root_pt=14,
    root_accidental_pt=15,
    set_apart_pt=16,
    minor_pt=13,
    word_pt=15,
    word_superscript=True,
    number_pt=15,
    bass_pt=13,
    bass_accidental_pt=14,
)
"""The chord style of a large print chart or packet (rules document 2.4 and 2.6)."""


@dataclass(frozen=True)
class SheetProfile:
    """Every size and page value for one kind of sheet.

    Font sizes are in points; ``None`` means the element does not occur on this sheet. Page
    values are in twentieths of a point (twips).
    """

    name: str
    title_pt: float
    title_break_pt: float
    authors_pt: float
    authors_break_pt: float
    body_pt: float
    spacer_pt: float
    ccli_pt: float
    page_width: int
    page_height: int
    margin_top: int
    margin_bottom: int
    margin_left: int
    margin_right: int
    columns: int
    column_gap: int
    chord_style: ChordStyle | None = None
    """How the parts of a chord are sized; None on a sheet with no chords."""
    cue_pt: float | None = None
    repeat_marker_pt: float | None = None
    repeat_marker_break_pt: float | None = None
    blank_slide_note_pt: float | None = None
    footer_license_pt: float | None = None
    footer_page_number_pt: float | None = None
    translation_pt: float | None = None
    """The size of a reading's translation (``ESV``) in a combined file's reading heading."""
    date_pt: float | None = None
    """The size of the date line that starts a combined file."""
    church_pt: float | None = None
    """The size of the church's name after the date; it steps down with the date to fit."""

    def __post_init__(self) -> None:
        """Reject a profile with no column, which has no column width.

        Raises:
            ValueError: ``columns`` is less than 1.

        """
        if self.columns < 1:
            raise ValueError(f"columns must be at least 1, got {self.columns}")

    @property
    def column_width(self) -> int:
        """Width of one text column in millipoints.

        Page width, less both side margins and the gaps between columns, shared out equally.
        """
        text_width = self.page_width - self.margin_left - self.margin_right
        total = text_width - (self.columns - 1) * self.column_gap
        return total * TWIPS_TO_MILLIPOINTS // self.columns


_LETTER_WIDTH = 12240
_LETTER_HEIGHT = 15840

CHART = SheetProfile(
    name="chart",
    title_pt=16,
    title_break_pt=14,
    authors_pt=10,
    authors_break_pt=12,
    body_pt=12,
    chord_style=REGULAR_CHORDS,
    cue_pt=11,
    spacer_pt=7,
    ccli_pt=6,
    page_width=_LETTER_WIDTH,
    page_height=_LETTER_HEIGHT,
    margin_top=432,
    margin_bottom=288,
    margin_left=288,
    margin_right=288,
    columns=2,
    column_gap=144,
)
"""A numbers or keyed chord chart (rules document 1.1, 2.1, 2.6)."""

CHART_LARGE_PRINT = SheetProfile(
    name="chart-large-print",
    title_pt=18,
    title_break_pt=14,
    authors_pt=10,
    authors_break_pt=12,
    body_pt=14,
    chord_style=LARGE_PRINT_CHORDS,
    cue_pt=12,
    spacer_pt=8,
    ccli_pt=7,
    page_width=_LETTER_WIDTH,
    page_height=_LETTER_HEIGHT,
    margin_top=432,
    margin_bottom=288,
    margin_left=288,
    margin_right=288,
    columns=2,
    column_gap=144,
)
"""A large print chart (rules document 2.6). The break sizes after the title and authors are
not in the table; they stay as on the regular chart."""

SLIDE_LYRICS = SheetProfile(
    name="slide-lyrics",
    title_pt=14,
    title_break_pt=14,
    authors_pt=10,
    authors_break_pt=10,
    body_pt=14,
    repeat_marker_pt=12,
    repeat_marker_break_pt=7,
    blank_slide_note_pt=12,
    spacer_pt=7,
    ccli_pt=6,
    page_width=_LETTER_WIDTH,
    page_height=_LETTER_HEIGHT,
    margin_top=432,
    margin_bottom=288,
    margin_left=288,
    margin_right=288,
    columns=2,
    column_gap=144,
)
"""The slide lyrics sheet (rules document 3.1)."""

CONGREGATION_LYRICS = SheetProfile(
    name="congregation-lyrics",
    title_pt=14,
    title_break_pt=14,
    authors_pt=10,
    authors_break_pt=12,
    body_pt=14,
    spacer_pt=7,
    ccli_pt=6,
    page_width=_LETTER_WIDTH,
    page_height=_LETTER_HEIGHT,
    margin_top=432,
    margin_bottom=288,
    margin_left=288,
    margin_right=288,
    columns=2,
    column_gap=144,
)
"""The older congregation lyrics sheet (rules document 3.2)."""

PACKET = SheetProfile(
    name="packet",
    title_pt=16,
    title_break_pt=14,
    authors_pt=10,
    authors_break_pt=12,
    body_pt=12,
    chord_style=REGULAR_CHORDS,
    cue_pt=11,
    spacer_pt=7,
    ccli_pt=6,
    footer_license_pt=6,
    footer_page_number_pt=12,
    translation_pt=10,
    date_pt=12,
    church_pt=12,
    page_width=_LETTER_WIDTH,
    page_height=_LETTER_HEIGHT,
    margin_top=432,
    margin_bottom=720,
    margin_left=432,
    margin_right=720,
    columns=2,
    column_gap=144,
)
"""A service chord packet (rules document 3A items 1 and 6, 1.5 footer)."""

PACKET_LARGE_PRINT = SheetProfile(
    name="packet-large-print",
    title_pt=18,
    title_break_pt=14,
    authors_pt=10,
    authors_break_pt=12,
    body_pt=14,
    chord_style=LARGE_PRINT_CHORDS,
    cue_pt=12,
    spacer_pt=8,
    ccli_pt=7,
    footer_license_pt=6,
    footer_page_number_pt=12,
    translation_pt=10,
    date_pt=14,
    church_pt=12,
    page_width=_LETTER_WIDTH,
    page_height=_LETTER_HEIGHT,
    margin_top=432,
    margin_bottom=720,
    margin_left=432,
    margin_right=720,
    columns=2,
    column_gap=144,
)
"""A large print packet (rules document 3A item 10): packet page, large print sizes.

``translation_pt`` stays at the packet's 10 pt and ``date_pt`` is the body size, 14 pt (rules
document 2.6, the rows added 2026-12-18 from the large print packets of 2026-12-06 to
2026-12-20)."""

PACKET_LYRICS = SheetProfile(
    name="packet-lyrics",
    title_pt=14,
    title_break_pt=14,
    authors_pt=10,
    authors_break_pt=10,
    body_pt=14,
    repeat_marker_pt=12,
    repeat_marker_break_pt=7,
    blank_slide_note_pt=12,
    spacer_pt=7,
    ccli_pt=6,
    footer_license_pt=6,
    footer_page_number_pt=12,
    translation_pt=11,
    date_pt=12,
    church_pt=12,
    page_width=_LETTER_WIDTH,
    page_height=_LETTER_HEIGHT,
    margin_top=432,
    margin_bottom=432,
    margin_left=288,
    margin_right=288,
    columns=2,
    column_gap=144,
)
"""A combined lyrics file (rules document 3A item 11): each song's slide lyrics sizes, on a
page of its own (top and bottom 0.3 in, sides 0.2 in) with the 1.5 footer."""


def ccli_license() -> str:
    """Return the church's CCLI license number, printed once per page in a combined file's footer.

    It is read from :data:`CCLI_LICENSE_ENV` on each call.

    Raises:
        ValueError: The variable is not set, or does not hold only digits.

    """
    value = os.environ.get(CCLI_LICENSE_ENV, "").strip()
    if not value:
        raise ValueError(
            f"the CCLI license number is not set: set the user environment variable "
            f"{CCLI_LICENSE_ENV} to it once, from a normal terminal"
        )
    if not value.isascii() or not value.isdigit():
        raise ValueError(f"{CCLI_LICENSE_ENV} must hold only digits, not {value!r}")
    return value


def songs_root() -> Path:
    """Return the Songs folder, under which every song has its own folder.

    It is read from :data:`SONGS_ENV` on each call. The path names the user, so it is a
    local setting and never written into the repository.

    Raises:
        ValueError: The variable is not set, is not a full path, or names something that is
            not a folder.

    """
    value = os.environ.get(SONGS_ENV, "").strip()
    if not value:
        raise ValueError(
            f"the Songs folder is not set: set the user environment variable {SONGS_ENV} "
            "to its path once, from a normal terminal"
        )
    root = Path(value)
    if not root.is_absolute():
        raise ValueError(
            f"{SONGS_ENV} must be a full path, such as C:\\Music\\Songs, not {value!r}: a "
            "relative one would mean a different folder from each place the tool starts"
        )
    if not root.is_dir():
        raise ValueError(f"{SONGS_ENV} names {value}, which is not a folder")
    return root
