"""Compare two Word sheets: which chords moved and which lines changed (spec section 6).

A chart is compared as it is drawn. The caller renders each file in LibreOffice and passes
the characters Ghostscript read from the PDF; this module joins them to the file's own lines
(``docx_io``), so it knows which line is a chord line and which words sit under it. A chord's
place is how far it starts from a letter of the lyric under it, so a line whose words are
spread differently in the two files still compares chord for chord. A lyrics sheet has no
chords and is compared by its lines alone, with no rendering.

Nothing here renders or writes a file; ``compare_files`` reads the two files it is given. No
message quotes more than the first two words of a line (spec section 7.1).

``_text_of``, ``_plain_runs_bold`` and ``_is_chord`` deliberately repeat small private helpers
of ``songsheets.check`` (its ``_text_of``, ``_is_bold_line`` and ``_is_regular_line``, and
``_is_chord``), because ``check`` keeps them private; they must judge a line the same way.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass

from songsheets.check import line_place, numbered_lines
from songsheets.docx_io import Document, Line


class CompareError(ValueError):
    """Two sheets that cannot be compared; the message names the file and says why."""


class RowKind(enum.Enum):
    """What one row of a sheet is, for comparing it with a row of another sheet."""

    TEXT = "text"
    WORDS = "words"
    CHORDS = "chords"


@dataclass(frozen=True)
class Mark:
    """One chord, bar or cue word on a chord line.

    ``left`` is where it starts, in millipoints from the left edge of the column it is in.
    """

    name: str
    left: int


@dataclass(frozen=True)
class Row:
    """One row of a sheet: a line of text, a lyric line with its chords, or a chord-only line.

    ``place`` names the row as a rule finding names a line (``line 12 (Lorem ipsum)``).
    ``key`` is what makes two rows the same row: a text line's words, a lyric line's letters
    (spaces and spaced hyphens left out), and nothing for a chord-only line. ``letters`` holds
    where each of those letters starts, in millipoints from its column's left edge. A WORDS
    row has one entry in ``letters`` for each character of ``key``.
    """

    kind: RowKind
    place: str
    key: str
    marks: tuple[Mark, ...] = ()
    letters: tuple[int, ...] = ()


def _text_of(line: Line) -> str:
    """Return a line's text."""
    return "".join(run.text for run in line.runs)


def text_rows(document: Document) -> tuple[Row, ...]:
    """Return every line of ``document`` that holds text, each as a text row.

    This is how a lyrics sheet is read: it has no chords, so nothing is rendered. Runs of
    white space count as one space, so only a change of words makes two rows differ.
    """
    return tuple(
        Row(RowKind.TEXT, line_place(numbered), " ".join(_text_of(numbered.line).split()))
        for numbered in numbered_lines(document)
        if _text_of(numbered.line).strip()
    )
