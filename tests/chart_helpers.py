"""Build small house-format Word charts in code for the importer tests (Lorem Ipsum only).

Each function returns one ``docx_io.Line`` formatted as the rules document says (2.1 to 2.7);
:func:`chart` joins them into a ``Document``. :func:`chords` places each chord over a letter
of the lyric with whole bold spaces and at most one fine space, as a hand-made chart does, so
every chord starts within 0.8 pt of its letter.
"""

from __future__ import annotations

from collections.abc import Mapping

from songsheets.chordpro import Section, Song
from songsheets.docx_io import Document, Line, PageSetup, Paragraph, Run
from songsheets.metrics import Face, text_width
from songsheets.placement import Widths, fill_gap
from songsheets.profile import ALLOWANCE, FINE_SPACE_SIZES_PT

__all__ = [
    "authors",
    "ccli",
    "chart",
    "chord_line",
    "chords",
    "label",
    "lyric",
    "note",
    "roadmap",
    "section",
    "sections_of",
    "spacer",
    "title",
]

BODY = 12.0
CUE = 11.0
COPYRIGHT_SIGN = chr(0xA9)
SPACED_HYPHEN = text_width(" - ", BODY)
"""The width of a spaced hyphen on a 12 pt lyric line in millipoints (10668), which
``placement.Widths`` needs; ``chords`` never uses it, as it adds no hyphens."""


def sections_of(song: Song) -> list[Section]:
    """Return the sections of ``song``, leaving out its song-level lines."""
    return [item for item in song.body if isinstance(item, Section)]


def section(song: Song, index: int = 0) -> Section:
    """Return the ``index``-th section of ``song``, so a test need not narrow the body's type."""
    return sections_of(song)[index]


def title(text: str) -> Line:
    """Return a title line: bold 16 pt, then a bold 14 pt break."""
    return Line(runs=(Run(text, 16, bold=True),), break_size=14, break_bold=True)


def authors(text: str) -> Line:
    """Return an authors line: italic 10 pt."""
    return Line(runs=(Run(text, 10, italic=True),), break_size=12)


def roadmap(text: str, tempo: str | None = None, key: str | None = None) -> Line:
    """Return a road map line: bold road map, then the tempo and a ``Key:`` field if given."""
    runs = [Run(text, BODY, bold=True)]
    if tempo is not None:
        runs.append(Run(f"    {tempo} bpm", BODY))
    if key is not None:
        runs += [Run("       ", BODY), Run("Key: ", BODY, bold=True)]
        if key:
            runs.append(Run(key, BODY, bold=True))
    return Line(runs=tuple(runs), break_size=7)


def spacer() -> Line:
    """Return an empty 7 pt spacer line."""
    return Line(runs=(), break_size=7)


def label(text: str, cue: str = "") -> Line:
    """Return a label line: the bold label, then two bold spaces and a bold italic cue."""
    runs = [Run(text, BODY, bold=True)]
    if cue:
        runs += [Run("  ", BODY, bold=True), Run(cue, CUE, bold=True, italic=True)]
    return Line(runs=tuple(runs), break_size=BODY, break_bold=True)


def lyric(text: str, cue: str = "") -> Line:
    """Return a lyric line in regular 12 pt, with two spaces and a bold italic cue if given."""
    runs = [Run(f"{text}  " if cue else text, BODY)]
    if cue:
        runs.append(Run(cue, CUE, bold=True, italic=True))
    return Line(runs=tuple(runs), break_size=BODY)


def chord_line(text: str) -> Line:
    """Return a chord line typed as one bold run (a chord-only line, or chords placed by eye)."""
    return Line(runs=(Run(text, BODY, bold=True),), break_size=BODY, break_bold=True)


def _widths() -> Widths:
    """Return the 12 pt bold spacing widths."""
    fine = tuple((size, text_width(" ", size, Face.BOLD)) for size in FINE_SPACE_SIZES_PT)
    return Widths(space=text_width(" ", BODY, Face.BOLD), fine=fine, hyphen=SPACED_HYPHEN)


def chords(words: str, marks: Mapping[int, str]) -> Line:
    """Return a chord line that puts ``marks[i]`` over letter ``i`` of the lyric ``words``.

    A mark whose index is past the end of ``words`` sits that many regular spaces after it.

    Raises:
        ValueError: a mark cannot start within the allowance (0.8 pt) of its letter, because
            the marks before it leave no room; space the marks further apart.

    """
    widths = _widths()
    space = text_width(" ", BODY)
    runs: list[Run] = []
    x = 0
    for index, name in sorted(marks.items()):
        if index <= len(words):
            wanted = text_width(words[:index], BODY) if index else 0
        else:
            wanted = text_width(words, BODY) + (index - len(words)) * space
        gap = fill_gap(wanted - x, widths, min_spaces=1 if runs else 0)
        off = x + gap.width(widths) - wanted
        if abs(off) > ALLOWANCE:
            raise ValueError(
                f"mark {name!r} would start {off} millipoints from letter {index}; "
                f"the allowance is {ALLOWANCE}"
            )
        if gap.spaces:
            runs.append(Run(" " * gap.spaces, BODY, bold=True))
        if gap.fine_pt is not None:
            runs.append(Run(" ", gap.fine_pt, bold=True))
        runs.append(Run(name, BODY, bold=True))
        x += gap.width(widths) + text_width(name, BODY, Face.BOLD)
    return Line(runs=tuple(runs), break_size=BODY, break_bold=True)


def note(head: str, rest: str = "", bold_chords: str = "", after: str = "") -> Line:
    """Return a one-line note (rules document 2.7).

    A bold italic head (``intro:``), italic words, bold chords, then italic words again.
    """
    runs = [Run(head, BODY, bold=True, italic=True)]
    if rest:
        runs.append(Run(f" {rest}", BODY, italic=True))
    if bold_chords:
        runs.append(Run(f"  {bold_chords}", BODY, bold=True))
    if after:
        runs.append(Run(f" {after}", BODY, italic=True))
    return Line(runs=tuple(runs), break_size=BODY)


def ccli(text: str = "") -> Line:
    """Return a 6 pt CCLI line; the default is the Lorem samples' shape."""
    line = text or (
        f"CCLI Song # 0000000 {COPYRIGHT_SIGN} 0000 Lorem Ipsum Publishing CCLI License # 00000"
    )
    return Line(runs=(Run(line, 6),), break_size=6)


def chart(*lines: Line, column_break_at: int | None = None) -> Document:
    """Return a document of ``lines``; ``column_break_at`` starts a new column at that line."""
    paragraphs: tuple[Paragraph, ...]
    if column_break_at is None:
        paragraphs = (Paragraph(lines=lines),)
    else:
        paragraphs = (
            Paragraph(lines=lines[:column_break_at]),
            Paragraph(lines=lines[column_break_at:], column_break_before=True),
        )
    return Document(paragraphs=paragraphs, page=PageSetup())
