"""Service sections and reading text in a combined file (rules document 3A items 4, 5, 11)."""

from __future__ import annotations

import re
from collections.abc import Sequence

from songsheets.compose.text import check_text, line_of
from songsheets.docx_io import Line, Run
from songsheets.profile import SheetProfile
from songsheets.service.model import Reading, ServiceSection

ALL_LABEL = "All:"
"""What starts a line the congregation reads."""
TRANSLATION_PT = 10.0
"""The translation's size in a combined chords file's reading heading (3A item 4)."""
LYRICS_TRANSLATION_PT = 11.0
"""The translation's size in a combined lyrics file's reading heading.

Taken from ``prototype/build_ppt_lyrics.py`` ``heading()`` (BOLD14 reference, BOLD11
translation); it is not a rule in the rules document.
"""

_ALL = re.compile(r"^all:\s*", re.IGNORECASE)
_VERSE = re.compile(r"^(\d+)(\s+\S.*)$", re.DOTALL)


def text_lines(paragraphs: Sequence[str], sheet: SheetProfile) -> list[Line]:
    """Return a reading's text, one line per paragraph, in regular body type.

    A paragraph that starts with ``All:`` gets that label in bold and its text in regular
    type: the label alone marks where the congregation joins (3A item 5, as amended
    2026-12-17). A verse number that starts a paragraph, or follows the label, is
    superscript.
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


def section_lines(
    section: ServiceSection, paragraphs: Sequence[str], sheet: SheetProfile
) -> list[Line]:
    """Return a service section as a combined chords file prints it.

    A bold heading; with a note, a colon and the note in regular type; with a reading, the
    reading heading (label and colon in bold, the reference in regular type, the
    translation at 10 pt) and then the reading's text from ``paragraphs``.
    """
    size = sheet.body_pt
    reading = section.reading
    check_text(section.heading, "a section heading")
    if reading is None and section.note is None:
        return [line_of([Run(section.heading, size, bold=True)], size)]
    head: list[Run] = [Run(f"{section.heading}:", size, bold=True)]
    if reading is not None:
        check_text(reading.reference, "a reading's reference")
        head.append(Run(f" {reading.reference} ", size))
        head.append(Run(reading.translation, TRANSLATION_PT))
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
        Run(reading.translation, LYRICS_TRANSLATION_PT, bold=True),
    ]
    return line_of(runs, sheet.body_pt)
