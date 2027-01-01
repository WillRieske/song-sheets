"""Helpers for the fit tests: a simulated renderer and builders of the blocks of a file."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from songsheets.compose.header import page_setup
from songsheets.compose.model import BlockKind, Outline, OutlineBlock
from songsheets.docx_io import Document, Footer, Line, Paragraph, Run
from songsheets.fit.landing import FitError, Measured, measured, text_area
from songsheets.profile import PACKET, SheetProfile
from songsheets.render.positions import Char, Page

__all__ = [
    "SimMeasure",
    "date_block",
    "hymn_block",
    "lyrics_song_block",
    "number_and_words_block",
    "outline_of",
    "reading_block",
    "section_block",
    "simulate",
    "song_block",
]

_AFTER = 160
_SINGLE = 240
_MILLIPOINTS = 50
_CHAR_WIDTH = 1000
_LINE_HEIGHT = 1149


def _paragraph(
    lines: Sequence[Line], *, column_break: bool = False, after: int = _AFTER
) -> Paragraph:
    """Return a paragraph of ``lines``, single spaced, with ``after`` twips below it."""
    return Paragraph(
        tuple(lines),
        column_break_before=column_break,
        spacing_after=after,
        line_spacing=_SINGLE,
    )


def _line(*runs: Run, size: float = 12.0) -> Line:
    """Return a line of ``runs`` whose break is regular at ``size``."""
    return Line(tuple(runs), size)


def _blank(size: float = 7.0) -> Line:
    """Return a spacer line at ``size``."""
    return Line((), size)


def date_block() -> OutlineBlock:
    """Return the date block: one paragraph, one line, 8 pt after."""
    return OutlineBlock(
        BlockKind.DATE, "the date", (_paragraph([_line(Run("January 4, 2026", 12.0))]),)
    )


def section_block(
    heading: str, *, text: Sequence[str] = (), note: str | None = None
) -> OutlineBlock:
    """Return a service section as the combined chords file prints it.

    The heading line is the bold heading and a colon, then a reference and the translation;
    each ``text`` item is one regular line, with a bold ``All: `` first when it starts so.
    """
    runs = [Run(f"{heading}:", 12.0, bold=True), Run(" Lorem 1:1 ", 12.0), Run("ESV", 10.0)]
    if note is not None:
        runs.append(Run(f" {note}", 12.0))
    lines = [_line(*runs)]
    for item in text:
        if item.startswith("All: "):
            lines.append(_line(Run("All: ", 12.0, bold=True), Run(item[5:], 12.0)))
        else:
            lines.append(_line(Run(item, 12.0)))
    return OutlineBlock(BlockKind.SECTION, heading, (_paragraph(lines),))


def song_block(
    title: str,
    sections: Sequence[tuple[str, int]],
    *,
    column_break: bool = True,
    ccli: bool = True,
) -> OutlineBlock:
    """Return a song's chord chart as one paragraph.

    ``sections`` is a label and a number of chord-and-lyric line pairs each. The last
    section's own blank line is the one before the CCLI line.
    """
    lines = [
        _line(Run(title, 16.0, bold=True), size=14.0),
        _line(Run("Lorem Ipsum", 10.0, italic=True), size=12.0),
        _blank(),
    ]
    for label, pairs in sections:
        lines.append(_line(Run(label, 12.0, bold=True)))
        for _ in range(pairs):
            lines.append(_line(Run("G    C", 12.0, bold=True)))
            lines.append(_line(Run("lorem ipsum dolor", 12.0)))
        lines.append(_blank())
    if ccli:
        lines.append(_line(Run("CCLI Song # 0", 6.0), size=6.0))
    paragraph = _paragraph(lines, column_break=column_break)
    return OutlineBlock(BlockKind.SONG, title, (paragraph,))


def lyrics_song_block(
    title: str, stanzas: Sequence[int], *, column_break: bool = True
) -> OutlineBlock:
    """Return a song of a combined lyrics file as one paragraph.

    ``stanzas`` is the number of regular lines of each stanza, one blank line between stanzas.
    """
    lines = [
        _line(Run(title, 14.0, bold=True), size=14.0),
        _line(Run("Lorem Ipsum", 10.0, italic=True), size=10.0),
        _blank(),
    ]
    for number, count in enumerate(stanzas):
        if number:
            lines.append(_blank())
        lines.extend(_line(Run("lorem ipsum dolor", 14.0), size=14.0) for _ in range(count))
    lines.append(_blank())
    lines.append(_line(Run("CCLI Song # 0", 6.0), size=6.0))
    return OutlineBlock(BlockKind.SONG, title, (_paragraph(lines, column_break=column_break),))


def reading_block(reference: str, lines: int, *, heading: str | None = None) -> OutlineBlock:
    """Return a reading of a combined lyrics file: an optional heading, the reference, text."""
    paragraphs: list[Paragraph] = []
    if heading is not None:
        paragraphs.append(_paragraph([_line(Run(heading, 14.0, bold=True), size=14.0)], after=0))
    paragraphs.append(
        _paragraph(
            [_line(Run(f"{reference} ", 14.0, bold=True), Run("ESV", 11.0, bold=True), size=14.0)],
            after=0,
        )
    )
    paragraphs.append(
        _paragraph([_line(Run("lorem ipsum dolor", 14.0), size=14.0) for _ in range(lines)])
    )
    return OutlineBlock(BlockKind.READING, reference, tuple(paragraphs))


def hymn_block(title: str, number: str) -> OutlineBlock:
    """Return a hymnal song of a combined lyrics file: its title and number on one line."""
    line = _line(Run(title, 14.0, bold=True), Run(f"  #{number}", 14.0), size=14.0)
    return OutlineBlock(BlockKind.HYMN, title, (_paragraph([line]),))


def number_and_words_block(title: str, number: str, stanzas: Sequence[int]) -> OutlineBlock:
    """Return a numbered song with printed words: its number paragraph, then its words."""
    hymn = hymn_block(title, number).paragraphs[0]
    words = lyrics_song_block(title, stanzas, column_break=False).paragraphs[0]
    first = replace(hymn, column_break_before=True, spacing_after=0)
    return OutlineBlock(BlockKind.SONG, title, (first, words))


def outline_of(blocks: Sequence[OutlineBlock], sheet: SheetProfile = PACKET) -> Outline:
    """Return ``blocks`` as a file with the sheet's page setup and a license footer."""
    footer = Footer((Run("CCLI License # 00000", 6.0),), 6.0)
    return Outline(tuple(blocks), page_setup(sheet), footer, 11.0, sheet)


def _footer_chars(document: Document, number: int) -> list[Char]:
    """Return the characters the footer of page ``number`` draws, left to right."""
    footer = document.footer
    if footer is None:
        return []
    baseline = (document.page.page_height - document.page.footer_distance) * _MILLIPOINTS - 1500
    texts = [(run.text, run.size) for run in footer.center]
    if footer.page_number_size is not None:
        texts.append((str(number), footer.page_number_size))
    chars: list[Char] = []
    left = document.page.margin_left * _MILLIPOINTS
    for text, size in texts:
        for letter in text:
            if not letter.isspace():
                chars.append(Char(letter, left, left + _CHAR_WIDTH, baseline, "ArialMT", size))
            left += _CHAR_WIDTH
    return chars


def simulate(
    document: Document,
    *,
    rows: int | None = None,
    points: float | None = None,
    width: int = 60,
    footer_first: bool = False,
) -> tuple[Page, ...]:
    """Lay ``document`` out in columns of ``rows`` lines and return the pages a render would.

    With ``points`` instead of ``rows`` a column is that many points tall and each row is as
    tall as OnlyOffice draws it: 1.149 times its largest text, or its break with no text. A
    paragraph's space after is added too, and dropped at the end of a column.

    A line with text is cut into pieces of ``width`` characters and each piece takes a row;
    a line with no text takes a row and draws nothing. A column break starts the next column.
    With ``rows``, paragraph spacing is ignored.
    """
    assert (rows is None) != (points is None)
    setup = document.page
    count = max(setup.columns, 1)
    inside = setup.page_width - setup.margin_left - setup.margin_right
    column_width = (inside - (count - 1) * setup.column_gap) // count
    first = setup.margin_left * _MILLIPOINTS
    pitch_x = (column_width + setup.column_gap) * _MILLIPOINTS
    top, height, _ = text_area(setup, document.footer)
    room = rows if rows is not None else round((points or 0) * 1000)
    page, column, used = 1, 0, 0
    last_page = 1
    drawn: dict[int, list[Char]] = {}

    def next_column() -> tuple[int, int, int]:
        if column + 1 == count:
            return page + 1, 0, 0
        return page, column + 1, 0

    for paragraph in document.paragraphs:
        if paragraph.column_break_before:
            page, column, used = next_column()
        for line in paragraph.lines:
            text = [(letter, run.size) for run in line.runs for letter in run.text]
            pieces = [text[at : at + width] for at in range(0, len(text), width)] or [[]]
            sizes = [run.size for run in line.runs if run.text.strip()]
            tall = (
                1 if rows is not None else round(_LINE_HEIGHT * max(sizes, default=line.break_size))
            )
            for piece in pieces:
                if used + tall > room:
                    page, column, used = next_column()
                last_page = max(last_page, page)
                if rows is not None:
                    pitch = height // rows
                    baseline = top + (used + 1) * pitch - pitch // 4
                else:
                    baseline = top + used + tall * 4 // 5
                for index, (letter, size) in enumerate(piece):
                    if letter == " ":
                        continue
                    left = first + column * pitch_x + index * _CHAR_WIDTH
                    drawn.setdefault(page, []).append(
                        Char(letter, left, left + _CHAR_WIDTH, baseline, "ArialMT", size)
                    )
                used += tall
        if points is not None:
            used += (paragraph.spacing_after or 0) * _MILLIPOINTS
    pages: list[Page] = []
    for number in range(1, last_page + 1):
        body = drawn.get(number, [])
        footer = _footer_chars(document, number)
        chars = [*footer, *body] if footer_first else [*body, *footer]
        pages.append(Page(number, tuple(chars)))
    return tuple(pages)


class SimMeasure:
    """A ``measure`` for the passes: simulates, measures, and counts its calls."""

    def __init__(
        self,
        *,
        rows: int | None = None,
        points: float | None = None,
        width: int = 60,
        fail_at: int | None = None,
    ) -> None:
        """Remember the column length in rows or points, a row's width and the call that fails."""
        self.rows = rows
        self.points = points
        self.width = width
        self.fail_at = fail_at
        self.calls = 0

    def __call__(self, document: Document) -> Measured:
        """Simulate ``document`` and read where its lines landed.

        Raises:
            FitError: This is the call ``fail_at`` names.

        """
        self.calls += 1
        if self.calls == self.fail_at:
            raise FitError("simulated failure")
        pages = simulate(document, rows=self.rows, points=self.points, width=self.width)
        found = measured(document, pages)
        if self.points is None:
            return found
        return replace(found, column_height=round(self.points * 1000))
