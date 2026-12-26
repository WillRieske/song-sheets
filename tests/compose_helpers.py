"""Helpers for the compose tests: read built documents back as text and positions."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace

from songsheets.chordpro import Song, read
from songsheets.chords import parse_key
from songsheets.compose.text import merge_runs, run_width
from songsheets.docx_io import Document, Line
from songsheets.profile import SheetProfile
from songsheets.service.model import SongEntry

__all__ = [
    "CHORUS_AFTER",
    "JOIN_NOTE",
    "LICENSE",
    "THIRD_PART",
    "all_lines",
    "bridge",
    "chord_starts",
    "chorus",
    "entry",
    "license_words_in",
    "section",
    "sheet_with_column_width",
    "song_of",
    "split_verse",
    "text_of",
    "texts",
    "verse",
    "with_format",
]

LICENSE = "00000"
"""The Lorem CCLI license number the compose tests set; no real number is written anywhere."""


JOIN_NOTE = "Verse 3 is printed as one: it changes key half way"
"""The note a joined ``Verse 3`` gets."""

THIRD_PART = ("{key: E}", "{start_of_verse: Verse 3}", "[E]Amet minim", "{end_of_verse}")
"""A third part of ``Verse 3``, in a third key, with words of its own."""

CHORUS_AFTER = ("{start_of_chorus}", "[D]Amet minim", "{end_of_chorus}")
"""A chorus written between or after the parts of a verse (a ``between`` or ``after`` line)."""


def section(directive: str, label: str, *lines: str) -> list[str]:
    """Return the ChordPro lines of one section; a bare directive when ``label`` is empty."""
    head = f"{{start_of_{directive}: {label}}}" if label else f"{{start_of_{directive}}}"
    return [head, *lines, f"{{end_of_{directive}}}"]


def verse(label: str, *lines: str) -> list[str]:
    """Return the ChordPro lines of a verse called ``label`` (a bare verse when it is empty)."""
    return section("verse", label, *lines)


def chorus(*lines: str, label: str = "") -> list[str]:
    """Return the ChordPro lines of a chorus (named ``label`` when one is given)."""
    return section("chorus", label, *lines)


def bridge(*lines: str) -> list[str]:
    """Return the ChordPro lines of a bridge."""
    return section("bridge", "", *lines)


def song_of(*lines: str) -> Song:
    """Read a Lorem song source given as lines of ChordPro text."""
    return read("\n".join(lines) + "\n")


def split_verse(
    *,
    roadmap: str | None = "V3",
    second: tuple[str, ...] = ("[D]Dolor sit",),
    key: str | None = "D",
    label: str = "Verse 3",
    between: tuple[str, ...] = (),
    after: tuple[str, ...] = (),
) -> Song:
    """Read a Lorem song in C whose ``Verse 3`` goes on in a second section after a ``{key}``.

    ``second`` is the lines of the second part, ``key`` the ``{key}`` before it (None for no
    ``{key}``), ``label`` its label, ``between`` lines written between the two parts and
    ``after`` lines written after the second part.
    """
    head = ["{title: Lorem}", "{key: C}"]
    head += [f"{{x_roadmap: {roadmap}}}"] if roadmap is not None else []
    return song_of(
        *head,
        "{start_of_verse: Verse 3}", "[C]Lorem ipsum", "{end_of_verse}",
        *between,
        *([f"{{key: {key}}}"] if key is not None else []),
        f"{{start_of_verse: {label}}}", *second, "{end_of_verse}",
        *after,
    )  # fmt: skip


def all_lines(document: Document) -> list[Line]:
    """Return every line of every paragraph, in order."""
    return [line for paragraph in document.paragraphs for line in paragraph.lines]


def text_of(line: Line) -> str:
    """Return a line's text."""
    return "".join(run.text for run in line.runs)


def texts(document: Document) -> list[str]:
    """Return the text of every line of a document."""
    return [text_of(line) for line in all_lines(document)]


def with_format(document: Document) -> list[tuple[object, ...]]:
    """Return every line as its merged runs' text and format, then its break's format."""
    return [
        (
            tuple(
                (run.text, run.size, run.bold, run.italic, run.superscript, run.font)
                for run in merge_runs(line.runs)
            ),
            line.break_size,
            line.break_bold,
            line.break_italic,
        )
        for line in all_lines(document)
    ]


def chord_starts(line: Line) -> list[tuple[str, int]]:
    """Return each chord, bar or cue on a chord line with where it starts, in millipoints.

    A chord's pieces (superscripts, small words) stay one item; a space of any size ends one.
    """
    items: list[tuple[str, int]] = []
    x = 0
    current: list[str] | None = None
    for run in line.runs:
        for character in run.text:
            if character == " " and not run.superscript:
                current = None
            elif current is None:
                items.append((character, x))
                current = [character]
            else:
                current.append(character)
                items[-1] = ("".join(current), items[-1][1])
            x += run_width(replace(run, text=character))
    return items


def sheet_with_column_width(base: SheetProfile, width: int) -> SheetProfile:
    """Return ``base`` with a right margin and column count that make ``column_width`` exact.

    A column is ``(text width - gaps) * 50 // columns`` millipoints, so not every width can be had
    with two columns; the search tries more columns until one gives ``width`` exactly. A ``width``
    that is a whole number of twips is found with one column.
    """
    for columns in range(1, 40):
        for twips in range(width * columns // 50 - 2, width * columns // 50 + 3):
            if twips * 50 // columns == width:
                gaps = (columns - 1) * base.column_gap
                margin_right = base.page_width - base.margin_left - gaps - twips
                return replace(base, columns=columns, margin_right=margin_right)
    raise AssertionError(f"no sheet has a column {width} millipoints wide")


def entry(number: int, name: str, hymnal: str | None = None) -> SongEntry:
    """Return song line ``number`` of a Lorem service, in G, with the hymnal number if given."""
    return SongEntry(line=number, number=number, name=name, keys=(parse_key("G"),), hymnal=hymnal)


def license_words_in(lines: Iterable[str]) -> bool:
    """Whether any of ``lines`` holds the words ``CCLI License``, as a license number follows.

    Tests of a CCLI line without its license number use this, not ``LICENSE in text``: the
    Lorem song number ``0000000`` contains ``LICENSE``, so that test is true of a correct build.
    """
    return any("CCLI License" in line for line in lines)
