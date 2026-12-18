"""A service's combined chords file and combined lyrics file (rules document 3A)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date

from songsheets.compose.header import page_setup
from songsheets.compose.model import Built, ComposeError
from songsheets.compose.readings import section_lines
from songsheets.compose.text import line_of
from songsheets.docx_io import Document, Footer, Line, Paragraph, Run
from songsheets.profile import PACKET, SheetProfile, ccli_license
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
    """A song line with its chart for the combined chords file and its slide lyrics, if any."""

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


def _paragraph(lines: Sequence[Line], *, column_break: bool = False) -> Paragraph:
    """Return a combined file's paragraph: single spaced, 8 pt after."""
    return Paragraph(
        tuple(lines),
        column_break_before=column_break,
        spacing_after=PARAGRAPH_AFTER,
        line_spacing=LINE_SPACING,
    )


def combined_chords(
    day: date, parts: Sequence[SectionPart | SongPart], sheet: SheetProfile = PACKET
) -> Built:
    """Build the combined chords file: the date, then each section and each song's chart.

    Every song after the first starts at the top of a column, with a column break
    (decision D5). A song is never divided here; dividing a song too long for its column is
    column fitting, a later piece. Only a song's first paragraph has its break set here
    (``True`` after the first song, ``False`` for the first); a later paragraph of a chart,
    such as the second half of a key change, keeps the break it came with. The caller owns
    the page setup: the one given here replaces every chart's.

    Raises:
        ComposeError: The license number is not set, or a part holds text a Word file
            cannot hold.

    """
    paragraphs = [_paragraph([line_of([Run(long_date(day), sheet.body_pt)], sheet.body_pt)])]
    songs = 0
    for part in parts:
        if isinstance(part, SectionPart):
            paragraphs.append(_paragraph(section_lines(part.section, part.paragraphs, sheet)))
            continue
        songs += 1
        for number, paragraph in enumerate(part.chart.paragraphs):
            paragraphs.append(
                replace(
                    paragraph,
                    column_break_before=(
                        (songs > 1) if number == 0 else paragraph.column_break_before
                    ),
                    spacing_after=PARAGRAPH_AFTER,
                    line_spacing=LINE_SPACING,
                )
            )
    document = Document(
        tuple(paragraphs),
        page_setup(sheet),
        footer=license_footer(sheet),
        default_size=sheet.cue_pt or sheet.body_pt,
    )
    return Built(document, ())
