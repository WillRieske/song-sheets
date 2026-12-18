"""Helpers for the compose tests: read built documents back as text and positions."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace

from songsheets.chordpro import Song, read
from songsheets.chords import parse_key
from songsheets.compose.text import merge_runs, run_width
from songsheets.docx_io import Document, Line
from songsheets.service.model import SongEntry

__all__ = [
    "LICENSE",
    "all_lines",
    "chord_starts",
    "entry",
    "license_words_in",
    "song_of",
    "text_of",
    "texts",
    "with_format",
]

LICENSE = "00000"
"""The Lorem CCLI license number the compose tests set; no real number is written anywhere."""


def song_of(*lines: str) -> Song:
    """Read a Lorem song source given as lines of ChordPro text."""
    return read("\n".join(lines) + "\n")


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


def entry(number: int, name: str, hymnal: str | None = None) -> SongEntry:
    """Return song line ``number`` of a Lorem service, in G, with the hymnal number if given."""
    return SongEntry(line=number, number=number, name=name, keys=(parse_key("G"),), hymnal=hymnal)


def license_words_in(lines: Iterable[str]) -> bool:
    """Whether any of ``lines`` holds the words ``CCLI License``, as a license number follows.

    Tests of a CCLI line without its license number use this, not ``LICENSE in text``: the
    Lorem song number ``0000000`` contains ``LICENSE``, so that test is true of a correct build.
    """
    return any("CCLI License" in line for line in lines)
