"""A service's combined chords file and combined lyrics file (rules document 3A)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date

from songsheets.compose.header import page_setup
from songsheets.compose.model import (
    TOO_WIDE,
    BlockKind,
    Built,
    ComposeError,
    Outline,
    OutlineBlock,
)
from songsheets.compose.readings import lyrics_heading, section_lines, text_lines
from songsheets.compose.references import REFERENCE_RUN, fitted_heading
from songsheets.compose.text import DRAWN_MARGIN, check_text, first_words, line_of, runs_width
from songsheets.docx_io import Document, Footer, Line, Paragraph, Run
from songsheets.profile import PACKET, PACKET_LYRICS, SheetProfile, ccli_license
from songsheets.service.model import ServiceSection, SongEntry

PARAGRAPH_AFTER = 160
"""Space after every paragraph of a combined file, in twips: 8 pt (rules 3A item 2)."""
LINE_SPACING = 240
"""Single spacing, in twips."""


@dataclass(frozen=True)
class SectionPart:
    """A service section and the paragraphs of its reading's text, if it has a reading."""

    section: ServiceSection
    paragraphs: tuple[str, ...] = ()


@dataclass(frozen=True)
class SongPart:
    """A song line with its chart for the combined chords file and its slide lyrics, if any.

    A song with a hymnal number and ``lyrics`` is its title-and-number line and then its
    words: two paragraphs, the first starting a column.
    """

    entry: SongEntry
    chart: Document
    lyrics: Document | None = None


def long_date(day: date) -> str:
    """Return ``day`` written out as a combined file's first line: ``January 4, 2026``."""
    return f"{day:%B} {day.day}, {day.year}"


def license_footer(sheet: SheetProfile) -> Footer:
    """Return a combined file's footer: the license line centered, the page number at right.

    Raises:
        ComposeError: The license number is not set, or the sheet has no footer sizes.

    """
    if sheet.footer_license_pt is None or sheet.footer_page_number_pt is None:
        raise ComposeError(f"the {sheet.name} sheet has no footer sizes")
    try:
        number = ccli_license()
    except ValueError as error:
        raise ComposeError(str(error)) from error
    center = (Run(f"CCLI License # {number}", sheet.footer_license_pt),)
    return Footer(center, sheet.footer_page_number_pt)


_NAME_FLOOR_PT = 8
"""The church name on the date line is never set smaller than this."""


def date_line(day: date, church: str | None, sheet: SheetProfile) -> tuple[Line, tuple[str, ...]]:
    """Return a combined file's first line, the date and then the church, and its notes.

    Both sizes go down a point at a time until the line fits its column; the name stops at
    8 pt (rules 3A item 3).

    Raises:
        ComposeError: the sheet has no date or church size, or the name holds a character
            a Word file cannot hold or the house fonts cannot measure.

    """
    if sheet.date_pt is None or sheet.church_pt is None:
        raise ComposeError(f"the {sheet.name} sheet has no date size")
    if not church or not church.strip():
        return line_of([Run(long_date(day), sheet.date_pt)], sheet.date_pt), ()
    check_text(church, "the church's name")
    widest = sheet.column_width - DRAWN_MARGIN
    down = 0.0
    while True:
        date_pt, name_pt = sheet.date_pt - down, sheet.church_pt - down
        runs = [Run(long_date(day), date_pt), Run("  " + church, name_pt)]
        try:
            fits = runs_width(runs) <= widest
        except ValueError as error:
            raise ComposeError(f"the church's name {first_words(church)}: {error}") from error
        if fits or name_pt <= _NAME_FLOOR_PT:
            break
        down += 1
    notes: tuple[str, ...] = ()
    if not fits:
        notes = (f"the date line is {TOO_WIDE}",)
    elif down:
        notes = (f"the date line is set at {date_pt:g} pt and {name_pt:g} pt to fit the column",)
    return line_of(runs, date_pt), notes


def _date_paragraph(
    day: date, church: str | None, sheet: SheetProfile
) -> tuple[Paragraph, tuple[str, ...]]:
    """Return the date line that starts a combined file as a paragraph, and its notes."""
    line, notes = date_line(day, church, sheet)
    return _paragraph([line]), notes


def _paragraph(lines: Sequence[Line], *, column_break: bool = False) -> Paragraph:
    """Return a combined file's paragraph: single spaced, 8 pt after."""
    return Paragraph(
        tuple(lines),
        column_break_before=column_break,
        spacing_after=PARAGRAPH_AFTER,
        line_spacing=LINE_SPACING,
    )


def combined_chords(
    day: date,
    parts: Sequence[SectionPart | SongPart],
    sheet: SheetProfile = PACKET,
    church: str | None = None,
) -> Built:
    """Build the combined chords file: the date, then each section and each song's chart.

    Every song after the first starts at the top of a column, with a column break
    (decision D5). A song is never divided here; dividing a song too long for its column is
    column fitting, a later piece. Only a song's first paragraph has its break set here
    (``True`` after the first song, ``False`` for the first); a later paragraph of a chart,
    such as the second half of a key change, keeps the break it came with. The caller owns
    the page setup: the one given here replaces every chart's. A song whose chart has no
    paragraphs prints nothing and does not count as a song.

    Raises:
        ComposeError: The license number is not set, the sheet has no date size, or a part
            holds text a Word file cannot hold.

    """
    outline = chords_outline(day, parts, sheet, church)
    return Built(outline.document(), outline.notes)


def chords_outline(
    day: date,
    parts: Sequence[SectionPart | SongPart],
    sheet: SheetProfile = PACKET,
    church: str | None = None,
) -> Outline:
    """Return the combined chords file as blocks: the date, each section, each song's chart.

    The blocks hold the paragraphs :func:`combined_chords` builds, which is the outline's
    document.

    Raises:
        ComposeError: The license number is not set, the sheet has no date size, or a part
            holds text a Word file cannot hold.

    """
    date_paragraph, date_notes = _date_paragraph(day, church, sheet)
    blocks = [OutlineBlock(BlockKind.DATE, "the date", (date_paragraph,))]
    songs = 0
    notes = list(date_notes)
    for part in parts:
        if isinstance(part, SectionPart):
            lines = section_lines(part.section, part.paragraphs, sheet)
            if part.section.reading is not None:
                lines[0], found = fitted_heading(lines[0], REFERENCE_RUN, sheet.column_width)
                notes.extend(found)
            paragraph = _paragraph(lines)
            blocks.append(OutlineBlock(BlockKind.SECTION, part.section.heading, (paragraph,)))
            continue
        if not part.chart.paragraphs:
            continue
        songs += 1
        paragraphs = tuple(
            replace(
                paragraph,
                column_break_before=((songs > 1) if number == 0 else paragraph.column_break_before),
                spacing_after=PARAGRAPH_AFTER,
                line_spacing=LINE_SPACING,
            )
            for number, paragraph in enumerate(part.chart.paragraphs)
        )
        blocks.append(OutlineBlock(BlockKind.SONG, part.entry.name, paragraphs))
    return Outline(
        tuple(blocks),
        page_setup(sheet),
        license_footer(sheet),
        sheet.cue_pt or sheet.body_pt,
        sheet,
        tuple(notes),
    )


_SLIDE_NOTE = re.compile(r"^\[.*\]$")
"""A note meant for whoever builds the slides, such as ``[instrumental: blank slide]``."""


def lyrics_block(document: Document) -> Document:
    """Return a slide lyrics sheet made ready for a combined lyrics file (rules 3A item 11).

    ``document`` is a sheet built with ``slide_lyrics(..., with_license=False)``, so its CCLI
    line already stops before the license number. Only the title, the first line kept, stays
    bold: a chorus is set like a verse there (rule changed 2026-12-10). A note for the slide
    builder is dropped with the spacer after it, so no empty block is left. The command's own
    build never makes such a note; the filter guards a sheet another caller built.
    """
    lines = [line for paragraph in document.paragraphs for line in paragraph.lines]
    kept: list[Line] = []
    skip_blank = False
    for line in lines:
        text = "".join(run.text for run in line.runs).strip()
        if skip_blank and not text:
            skip_blank = False
            continue
        skip_blank = False
        if _SLIDE_NOTE.match(text):
            skip_blank = True
            continue
        if kept:
            line = replace(
                line,
                runs=tuple(replace(run, bold=False) for run in line.runs),
                break_bold=False,
            )
        kept.append(line)
    return replace(document, paragraphs=(Paragraph(tuple(kept)),))


def combined_lyrics(
    day: date,
    parts: Sequence[SectionPart | SongPart],
    sheet: SheetProfile = PACKET_LYRICS,
    church: str | None = None,
) -> Built:
    """Build the combined lyrics file: the readings, the hymnal songs' titles, the songs' words.

    A reading is paragraphs of its own: with ``lyrics-heading``, the section's heading (bold,
    one line, no space after it); then its reference and translation (bold, one line, no
    space after it); then its text. Every heading is a one-line paragraph, because the
    bulletin command reads a paragraph whose first line is all bold and that has more
    lines after it as a song. A section with no reading is not printed.

    A song with a hymnal number is always a line of title and number, **whether or not
    it is in the skipped tail of ``lyrics-file: skip last N songs``**: only a song's words
    are governed by that setting, and the bulletin command takes a hymnal song's printed
    title from this line. A hymnal song with ``lyrics`` is that line and then its words, two
    paragraphs, the first starting a column. Any other song with ``lyrics`` is printed whole,
    starting a column. ``lyrics`` must be a slide lyrics sheet
    built with ``with_license=False``. A reading whose section is not ``in_lyrics`` is left
    out, whatever its heading.

    Raises:
        ComposeError: The license number is not set, the sheet has no date size, a hymnal
            number is not a whole number, or a part holds text a Word file cannot hold.

    """
    outline = lyrics_outline(day, parts, sheet, church)
    return Built(outline.document(), outline.notes)


def _title_and_number(part: SongPart, size: float, *, column_break: bool) -> Paragraph:
    """Return the one-line paragraph of a hymnal song's bold title and its number.

    With ``column_break`` the paragraph starts a column and has no space after it, so the
    number stands directly above the song's words.

    Raises:
        ComposeError: The title holds text a Word file cannot hold, or the number is not whole.

    """
    check_text(part.entry.name, "a song's title")
    number = part.entry.hymnal or ""
    if not (number.isascii() and number.isdigit()):
        raise ComposeError(
            f"song {part.entry.number}, {part.entry.name}: hymnal {number!r}: the "
            "hymnal number must be a whole number"
        )
    runs = [Run(part.entry.name, size, bold=True), Run(f"  #{number}", size)]
    paragraph = _paragraph([line_of(runs, size)], column_break=column_break)
    return replace(paragraph, spacing_after=0) if column_break else paragraph


def lyrics_outline(
    day: date,
    parts: Sequence[SectionPart | SongPart],
    sheet: SheetProfile = PACKET_LYRICS,
    church: str | None = None,
) -> Outline:
    """Return the combined lyrics file as blocks; see :func:`combined_lyrics` for what is in it.

    A reading is one block named by its reference, a hymnal song with no words a block named by
    the song, any song with words a block named by the song: a hymnal song's is its
    title-and-number line and then its words, two paragraphs, the first starting a column.

    Raises:
        ComposeError: The license number is not set, the sheet has no date size, a hymnal
            number is not a whole number, or a part holds text a Word file cannot hold.

    """
    size = sheet.body_pt
    date_paragraph, date_notes = _date_paragraph(day, church, sheet)
    blocks = [OutlineBlock(BlockKind.DATE, "the date", (date_paragraph,))]
    notes = list(date_notes)
    for part in parts:
        if isinstance(part, SectionPart):
            reading = part.section.reading
            if reading is None or not part.section.in_lyrics:
                continue
            check_text(reading.translation, "a reading's translation")
            paragraphs: list[Paragraph] = []
            if part.section.lyrics_heading:
                check_text(part.section.heading, "a section heading")
                heading = line_of([Run(part.section.heading, size, bold=True)], size)
                paragraphs.append(replace(_paragraph([heading]), spacing_after=0))
            reference, found = fitted_heading(lyrics_heading(reading, sheet), 0, sheet.column_width)
            notes.extend(found)
            paragraphs.append(replace(_paragraph([reference]), spacing_after=0))
            paragraphs.append(_paragraph(text_lines(part.paragraphs, sheet)))
            blocks.append(OutlineBlock(BlockKind.READING, reading.reference, tuple(paragraphs)))
        elif part.entry.hymnal is not None or part.lyrics is not None:
            song: list[Paragraph] = []
            if part.entry.hymnal is not None:
                song.append(_title_and_number(part, size, column_break=part.lyrics is not None))
            if part.lyrics is not None:
                block = lyrics_block(part.lyrics).paragraphs[0]
                song.append(_paragraph(block.lines, column_break=not song))
            kind = BlockKind.HYMN if part.lyrics is None else BlockKind.SONG
            blocks.append(OutlineBlock(kind, part.entry.name, tuple(song)))
    return Outline(
        tuple(blocks), page_setup(sheet), license_footer(sheet), size, sheet, tuple(notes)
    )
