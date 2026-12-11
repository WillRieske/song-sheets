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
import re
from collections.abc import Sequence
from dataclasses import dataclass

from songsheets import chords, profile
from songsheets.check import is_label, line_place, looks_like_label, numbered_lines
from songsheets.docx_io import Document, Line, PageSetup
from songsheets.render.positions import Page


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


@dataclass(frozen=True)
class _Columns:
    """Where the columns of a page start, so a drawn position can be made relative to one.

    Columns are equal in width. ``first`` is the left edge of the first column and ``pitch``
    the distance from one column's left edge to the next, both in millipoints. A character
    counts as in a column from ``half_gap`` before the column's edge, since a letter can start
    a little left of the edge it is set against.
    """

    first: int
    pitch: int
    count: int
    half_gap: int

    @classmethod
    def of(cls, page: PageSetup) -> _Columns:
        """Work out the columns of ``page``."""
        scale = profile.TWIPS_TO_MILLIPOINTS
        count = max(page.columns, 1)
        inside = page.page_width - page.margin_left - page.margin_right
        width = (inside - (count - 1) * page.column_gap) // count
        return cls(
            first=page.margin_left * scale,
            pitch=(width + page.column_gap) * scale,
            count=count,
            half_gap=page.column_gap * scale // 2,
        )

    def left_edge(self, left: int) -> int:
        """Return the left edge, in millipoints, of the column a character at ``left`` is in."""
        if self.count == 1:
            return self.first
        index = (left - self.first + self.half_gap) // self.pitch
        return self.first + min(max(index, 0), self.count - 1) * self.pitch


def _refuse_footer(document: Document, name: str) -> None:
    """Refuse a file with a page footer, which is a combined file and cannot be compared yet.

    Raises:
        CompareError: The document has a footer; the message names ``name``.

    """
    if document.footer is not None:
        raise CompareError(f"{name}: a file with a page footer cannot be compared yet")


def _line_lefts(document: Document, pages: Sequence[Page], name: str) -> list[list[int]]:
    """Return, for each line of ``document``, where each of its characters was drawn.

    White space is left out on both sides. The characters Ghostscript read from the PDF come
    in the order of the file's own text (measured 2026-12-10 on five Lorem sheets), so the
    two are walked together; each position is in millipoints from its column's left edge.

    Raises:
        CompareError: The drawn characters are not the file's characters, in number or in
            order; the message names the file and the line, never the text.

    """
    columns = _Columns.of(document.page)
    drawn = [char for page in pages for char in page.chars if not char.text.isspace()]
    lefts: list[list[int]] = []
    at = 0
    for numbered in numbered_lines(document):
        found: list[int] = []
        for character in _text_of(numbered.line):
            if character.isspace():
                continue
            if at >= len(drawn) or drawn[at].text != character:
                raise CompareError(
                    f"{name}: line {numbered.number} was not drawn as the file has it, so "
                    "chord positions cannot be read"
                )
            found.append(drawn[at].left - columns.left_edge(drawn[at].left))
            at += 1
        lefts.append(found)
    if at != len(drawn):
        extra = len(drawn) - at
        what = "1 character was" if extra == 1 else f"{extra} characters were"
        verb = "is" if extra == 1 else "are"
        raise CompareError(
            f"{name}: {what} drawn that {verb} not in the file's lines, so chord positions "
            "cannot be read"
        )
    return lefts


def _plain_runs_bold(line: Line) -> bool | None:
    """Say whether a line's worded runs that are not italic are all bold, or none of them is.

    ``True`` is a bold line (a chord line, a label, a title), ``False`` a regular one (a lyric
    line), and ``None`` a line that is mixed or has no such run (a road map line, a note).
    """
    plain = [run.bold for run in line.runs if run.text.strip() and not run.italic]
    if plain and all(plain):
        return True
    if plain and not any(plain):
        return False
    return None


def _is_chord(token: str) -> bool:
    """Whether a word is a chord in letters or in numbers, or a bar line."""
    if token == "|":
        return True
    for parse in (chords.parse_letters, chords.parse_numbers):
        try:
            parse(token)
        except chords.ChordError:
            continue
        return True
    return False


_REPEAT_COUNT = re.compile(r"[xX][0-9]+")


def _chords_only(words: Sequence[str]) -> bool:
    """Whether every word is a chord or a bar, with a repeat count allowed only at the end.

    As ``check.is_chord_only`` has it: at least one word must be a chord, not a bar, and a
    repeat count (``x2``) counts only as the last word, after at least one chord.
    """
    if len(words) > 1 and _REPEAT_COUNT.fullmatch(words[-1]):
        words = words[:-1]
    return any(word != "|" for word in words) and all(_is_chord(word) for word in words)


def _marks(text: str, lefts: Sequence[int]) -> tuple[Mark, ...]:
    """Return each word of a chord line with where its first character was drawn."""
    marks: list[Mark] = []
    drawn = 0
    for word in text.split():
        marks.append(Mark(word, lefts[drawn]))
        drawn += len(word)
    return tuple(marks)


def _letters(line: Line, lefts: Sequence[int]) -> tuple[str, tuple[int, ...]]:
    """Return a lyric line's letters and where each was drawn.

    A letter is any character of a regular run (not bold, not italic) other than white space
    and a spaced hyphen (a hyphen with white space or the line's edge on each side), so a cue
    after the words, a spread and ``Lo - rem`` for ``Lorem`` change nothing.
    """
    text = _text_of(line)
    regular = [not (run.bold or run.italic) for run in line.runs for _ in run.text]
    kept: list[str] = []
    places: list[int] = []
    drawn = 0
    for index, character in enumerate(text):
        if character.isspace():
            continue
        alone = (index == 0 or text[index - 1].isspace()) and (
            index + 1 == len(text) or text[index + 1].isspace()
        )
        if regular[index] and not (character == "-" and alone):
            kept.append(character)
            places.append(lefts[drawn])
        drawn += 1
    return "".join(kept), tuple(places)


def chart_rows(document: Document, pages: Sequence[Page], name: str) -> tuple[Row, ...]:
    """Return a chart's rows: text lines, lyric lines with their chords, chord-only lines.

    ``pages`` are the characters of ``document`` as LibreOffice drew it, and ``name`` is the
    file's name for an error message. A bold line that is not a label, directly over a
    regular line, is a chord line: the two make one row. A bold line of nothing but chords
    and bars with no lyric under it is a chord-only row. Every other line that holds text is
    a text row; empty lines are left out.

    A chord line at the bottom of one column and its lyric at the top of the next are one
    row: lines are paired by their order in the file, and each position is measured from its
    own column. A line LibreOffice wraps is not handled: the characters after the wrap are
    measured from the column's edge again.

    Raises:
        CompareError: The file has a footer (a combined file, which cannot be compared yet),
            or ``pages`` are not this document's characters.

    """
    _refuse_footer(document, name)
    lines = numbered_lines(document)
    lefts = _line_lefts(document, pages, name)
    rows: list[Row] = []
    index = 0
    while index < len(lines):
        current = index
        numbered = lines[current]
        text = _text_of(numbered.line)
        if not text.strip():
            index += 1
            continue
        plain = "".join(run.text for run in numbered.line.runs if not run.italic)
        chord_line = _plain_runs_bold(numbered.line) is True and not (
            is_label(plain) or looks_like_label(plain)
        )
        below = lines[current + 1] if current + 1 < len(lines) else None
        joined = (
            below
            if chord_line and below is not None and _plain_runs_bold(below.line) is False
            else None
        )
        index += 2 if joined is not None else 1
        if joined is not None:
            key, letters = _letters(joined.line, lefts[current + 1])
            marks = _marks(text, lefts[current])
            rows.append(Row(RowKind.WORDS, line_place(joined), key, marks, letters))
        elif chord_line and _chords_only(plain.split()):
            rows.append(Row(RowKind.CHORDS, line_place(numbered), "", _marks(text, lefts[current])))
        else:
            rows.append(Row(RowKind.TEXT, line_place(numbered), " ".join(text.split())))
    return tuple(rows)
