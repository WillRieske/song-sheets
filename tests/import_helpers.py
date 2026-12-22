"""Helpers the `sheets import` tests share: a toolkit-built Lorem chart, edits and stubs."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from songsheets import chordpro, compose
from songsheets.chordpro import ChordMark, Line, Section, Song
from songsheets.chords import ChordError
from songsheets.docx_io import Footer, Run, read_docx, to_bytes
from songsheets.importers import ImportOptions
from songsheets.importers.names import source_key
from tests.build_tree import SAMPLE_SOURCE
from tests.compare_helpers import CHORD_LINE
from tests.compose_helpers import LICENSE
from tests.service_tree import make_songs_tree

OPTIONS = ImportOptions(numbers_key="G", ccli_license=LICENSE)


def write_built(folder: Path, *, numbers: bool, corrected: bool = False) -> Path:
    """Write the toolkit's chart of the Lorem sample source into ``folder``; return its path.

    With ``corrected`` the chart is of :func:`sample_after_import`, whose chords all stand on
    syllable starts, so an import of it moves and notes nothing.
    """
    song = chordpro.read(SAMPLE_SOURCE.read_text(encoding="utf-8"))
    if corrected:
        song = sample_after_import(song)
    if numbers:
        built = compose.numbers_chart(song)
    else:
        built = compose.keyed_chart(song, compose.chart_keys(song, None))
    path = folder / ("Lorem Ipsum - #.docx" if numbers else "Lorem Ipsum - G.docx")
    path.write_bytes(to_bytes(built.document))
    return path


SAMPLE_MOVES = (
    ("Dolor sit amet lorem", "G"),
    ("Ut enim ad minim veniam", "G/B"),
    ("Duis aute irure dolor in repre", "G/B"),
    ("Accusantium doloremque lau", "Am"),
)
"""The four chords of the Lorem sample source (line lyric, chord) typed inside a word where no
syllable can start; an import puts each on its word's first letter (spec section 1)."""


def _at_word_start(line: Line) -> Line:
    """Return ``line`` with each chord of :data:`SAMPLE_MOVES` on the first letter of its word."""
    marks = tuple(
        ChordMark(line.lyric.rfind(" ", 0, mark.index) + 1, mark.text, mark.annotation)
        if (line.lyric, mark.text) in SAMPLE_MOVES
        else mark
        for mark in line.chords
    )
    return replace(line, chords=marks)


def sample_after_import(source: Song) -> Song:
    """Return the Lorem sample source as an import of its chart gives it back.

    Four chords of the source stand inside a word where no syllable can start; the import
    moves each to the word's first letter (spec section 1), so the song is not quite the source.
    """
    body = tuple(
        replace(item, lines=tuple(_at_word_start(line) for line in item.lines))
        if isinstance(item, Section)
        else item
        for item in source.body
    )
    return replace(source, body=body)


KEY_CHANGE = """{title: Lorem Mutatio}
{composer: Consectetur Adipiscing}
{copyright: 0000 Lorem Ipsum Publishing}
{meta: ccli 0000000}
{key: G}
{tempo: 64}
{x_roadmap: V1-C-C}

{start_of_verse: Verse 1}
[G]Lorem ipsum dolor [C]sit amet
[D]Consectetur [G]adipiscing elit
{end_of_verse}

{start_of_chorus}
[C]Dolor [D]sit amet [Em]lorem
[C]Ut enim [D]ad minim [G]veniam
{end_of_chorus}

{key: A}
{start_of_chorus}
[D]Dolor [E]sit amet [F#m]lorem
[D]Ut enim [E]ad minim [A]veniam
{end_of_chorus}
"""
"""A song that changes key; the header lines keep the build free of notes."""


def lorem_songs(tmp_path: Path) -> Path:
    """Return a Lorem Songs folder under ``tmp_path``; every song folder in it has a source."""
    return make_songs_tree(tmp_path)


@pytest.fixture
def songs(tmp_path: Path) -> Path:
    """A Lorem Songs folder; every song folder in it has a source."""
    return lorem_songs(tmp_path)


def sourceless(songs: Path, relative: str = "Lorem Ipsum") -> Path:
    """Delete the song source of a song folder and return the folder."""
    folder = songs / relative
    (folder / f"{folder.name}.cho").unlink()
    return folder


def listing(folder: Path) -> list[str]:
    """Return the names in ``folder``, sorted."""
    return sorted(path.name for path in folder.iterdir())


def saved(path: Path, stamp: int) -> Path:
    """Set the saved time of ``path`` to ``stamp`` seconds and return it."""
    os.utime(path, (stamp, stamp))
    return path


def refuse_key(refused: str = "A") -> Callable[[str], tuple[str, bool]]:
    """Return a stand-in for ``source_key`` that refuses the key ``refused``."""

    def refuse(written: str) -> tuple[str, bool]:
        if written == refused:
            raise ChordError("lorem ipsum")
        return source_key(written)

    return refuse


def add_line_the_build_lacks(chart: Path) -> None:
    """Save ``chart`` with one more line at the end of its first paragraph."""
    document = read_docx(chart)
    paragraph = document.paragraphs[0]
    last = paragraph.lines[CHORD_LINE + 1]
    extra = replace(last, runs=(replace(last.runs[0], text="Lorem additum"),))
    longer = replace(paragraph, lines=(*paragraph.lines, extra))
    chart.write_bytes(to_bytes(replace(document, paragraphs=(longer,))))


def add_footer(chart: Path) -> None:
    """Save ``chart`` with a page footer."""
    footer = Footer(center=(Run("Lorem", 8),), page_number_size=None)
    chart.write_bytes(to_bytes(replace(read_docx(chart), footer=footer)))
