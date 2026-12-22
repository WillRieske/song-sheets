"""Say what each line of a chart is: blank, a label, chords, words, a note or the CCLI line.

A house chart is read by its formatting (rules document 2.3): chord lines and labels are
bold, notes and cues are italic, words are regular, so a bold line whose words (the italic
cue aside) are all chords is a chord line and any other bold line a label. A loosely formatted
chart or a text file has no such formatting, so it is read by content: a line of chords, bars
and repeat marks only is a chord line, a line that starts with a known label word is a label,
and anything else is words.
"""

from __future__ import annotations

import enum
import re
from collections.abc import Sequence
from itertools import pairwise

from songsheets.importers.labels import looks_like_label
from songsheets.importers.lines import SourceLine
from songsheets.importers.marks import is_chord, is_chord_line_word, is_dots

_CCLI = re.compile(rf"\s*(?:CCLI\b|{chr(0xA9)}|\(c\))", re.IGNORECASE)
_NUMBERED = re.compile(
    rf"\s*(?P<number>[0-9]+)\.\s+(?=[^\W\d_]|[\"'(]|[{chr(0x2018)}{chr(0x201C)}])"
)


class Role(enum.Enum):
    """What a line of a chart is."""

    BLANK = "blank"
    CCLI = "ccli"
    NOTE = "note"
    LABEL = "label"
    CHORDS = "chords"
    LYRIC = "lyric"


def _first_word(line: SourceLine) -> str:
    """Return the first word of a line, up to a space or the first italic character."""
    shown = line.visible()
    end = shown[0]
    while end < len(line.text) and not line.text[end].isspace() and not line.styles[end].italic:
        end += 1
    return line.text[shown[0] : end]


def _all_chord_words(line: SourceLine) -> bool:
    """Return whether every non-italic word of a line is a chord-line word."""
    shown = line.visible()
    end = shown[0]
    while end < len(line.text) and not line.styles[end].italic:
        end += 1
    words = line.text[shown[0] : end].split()
    return (
        bool(words)
        and all(is_chord_line_word(word) for word in words)
        and not all(is_dots(word) for word in words)
    )


def verse_number(line: SourceLine) -> tuple[int, int] | None:
    """Return a numbered verse line's number and how many characters to cut, else ``None``.

    A numbered verse line is a number, a period and words (``3. Lorem``); the count covers any
    indent, the number, the period and the spaces after it. A CCLI line that follows a number is
    not one.
    """
    found = _NUMBERED.match(line.text)
    if found is None or _CCLI.match(line.text, found.end()):
        return None
    return int(found["number"]), found.end()


def classify(line: SourceLine, *, house: bool) -> Role:
    """Return what ``line`` is, read by formatting (``house``) or by content."""
    style = line.first_style()
    if style is None:
        return Role.BLANK
    if _CCLI.match(line.text):
        return Role.CCLI
    if house:
        if style.italic:
            return Role.NOTE
        if style.bold:
            return Role.CHORDS if _all_chord_words(line) else Role.LABEL
        return Role.LYRIC
    words = line.text.split()
    if all(is_chord_line_word(word) for word in words) and any(is_chord(w) for w in words):
        return Role.CHORDS
    if looks_like_label(line.text):
        return Role.LABEL
    return Role.LYRIC


def is_house_chart(lines: Sequence[SourceLine]) -> bool:
    """Return whether a Word file is a house chart: a bold chord line over a regular lyric.

    The first line is the title and is not looked at.
    """
    for above, below in pairwise(lines[1:]):
        style, under = above.first_style(), below.first_style()
        if style is None or under is None or style.italic or not style.bold:
            continue
        if is_chord(_first_word(above)) and not under.bold and not under.italic:
            return True
    return False


def has_chord_lines(lines: Sequence[SourceLine], *, house: bool) -> bool:
    """Return whether any line after the title is a chord line."""
    return any(classify(line, house=house) is Role.CHORDS for line in lines[1:])


def tabs_over_chords(lines: Sequence[SourceLine], *, house: bool) -> tuple[int, ...]:
    """Return the number of each line that held a tab and sets a chord's place.

    That is a chord line, or the lyric line right under one (the line it is paired with).
    """
    roles = [classify(line, house=house) for line in lines]
    return tuple(
        line.number
        for index, line in enumerate(lines)
        if line.held_tab
        and (
            roles[index] is Role.CHORDS
            or (roles[index] is Role.LYRIC and index > 0 and roles[index - 1] is Role.CHORDS)
        )
    )
