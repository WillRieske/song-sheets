"""Service sections and reading text in a combined file (rules document 3A items 4, 5, 11)."""

from __future__ import annotations

import re
from collections.abc import Sequence

from songsheets.compose.model import ComposeError
from songsheets.compose.text import check_text, line_of
from songsheets.docx_io import Line, Run
from songsheets.profile import SheetProfile
from songsheets.service.model import READING_HEADING, Reading, ServiceSection

ALL_LABEL = "All:"
"""What starts a line the congregation reads."""

RESPONSIVE_HEADING = "Responsive Reading"
"""The heading of a bare reading that has a line the congregation reads."""

_ALL = re.compile(r"^all:\s*", re.IGNORECASE)
_VERSE = re.compile(r"^(\d+)(\s+\S.*)$", re.DOTALL)


def _translation_pt(sheet: SheetProfile) -> float:
    """Return the sheet's translation size, which a sheet with readings must have."""
    if sheet.translation_pt is None:
        raise ComposeError(f"the {sheet.name} sheet has no translation size")
    return sheet.translation_pt


def text_lines(paragraphs: Sequence[str], sheet: SheetProfile) -> list[Line]:
    """Return a reading's text, one line per paragraph, in regular body type.

    Each paragraph is trimmed first. A paragraph that starts with ``All:`` gets that label in
    bold and its text in regular type: the label alone marks where the congregation joins
    (3A item 5, as amended 2026-12-17). A verse number that starts a paragraph, or follows
    the label, is superscript.
    """
    size = sheet.body_pt
    lines: list[Line] = []
    for paragraph in paragraphs:
        text = paragraph.strip()
        check_text(text, "a reading's text")
        runs: list[Run] = []
        found = _ALL.match(text)
        if found is not None:
            runs.append(Run(f"{ALL_LABEL} ", size, bold=True))
            text = text[found.end() :]
        verse = _VERSE.match(text)
        if verse is not None:
            runs.append(Run(verse.group(1), size, superscript=True))
            text = verse.group(2)
        runs.append(Run(text, size))
        lines.append(line_of(runs, size))
    return lines


def has_part_for_all(paragraphs: Sequence[str]) -> bool:
    """Say whether a reading has a paragraph the congregation reads: one starting ``All:``."""
    return any(_ALL.match(paragraph.strip()) is not None for paragraph in paragraphs)


def section_lines(
    section: ServiceSection, paragraphs: Sequence[str], sheet: SheetProfile
) -> list[Line]:
    """Return a service section as a combined chords file prints it.

    A bold heading; with a note, a colon and the note in regular type; with a reading, the
    reading heading (label and colon in bold, the reference in regular type, the
    translation at the sheet's translation size) and then the reading's text from ``paragraphs``.
    A bare reading with a paragraph the congregation reads is headed ``Responsive Reading``
    (rules document 3A item 4, as amended 2026-12-21); a section an ``item`` line names keeps
    its own heading, except one named ``Reading`` as written, which is the same section as a
    bare reading.
    """
    size = sheet.body_pt
    reading = section.reading
    check_text(section.heading, "a section heading")
    if reading is None and section.note is None:
        return [line_of([Run(section.heading, size, bold=True)], size)]
    heading = section.heading
    if reading is not None and heading == READING_HEADING and has_part_for_all(paragraphs):
        heading = RESPONSIVE_HEADING
    head: list[Run] = [Run(f"{heading}:", size, bold=True)]
    if reading is not None:
        check_text(reading.reference, "a reading's reference")
        head.append(Run(f" {reading.reference} ", size))
        head.append(Run(reading.translation, _translation_pt(sheet)))
    if section.note is not None:
        check_text(section.note, "a section's note")
        head.append(Run(f" {section.note}", size))
    lines = [line_of(head, size)]
    if reading is not None:
        lines.extend(text_lines(paragraphs, sheet))
    return lines


def lyrics_heading(reading: Reading, sheet: SheetProfile) -> Line:
    """Return a reading's heading as a combined lyrics file prints it: reference, translation.

    Both are bold and there is no section label (spec section 4.4). The line is a paragraph
    of its own in the file, so the bulletin command reads it as a reading's heading.
    """
    check_text(reading.reference, "a reading's reference")
    runs = [
        Run(f"{reading.reference} ", sheet.body_pt, bold=True),
        Run(reading.translation, _translation_pt(sheet), bold=True),
    ]
    return line_of(runs, sheet.body_pt)
