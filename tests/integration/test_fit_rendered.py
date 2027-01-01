"""Tests of fitting with a real renderer: LibreOffice, and OnlyOffice in the local test."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from songsheets import render
from songsheets.compose import slide_lyrics
from songsheets.compose.combined import (
    SectionPart,
    SongPart,
    chords_outline,
    lyrics_outline,
)
from songsheets.compose.model import Outline
from songsheets.compose.packet import packet_chart
from songsheets.docx_io import Document
from songsheets.fit import Measured, fit_chords, measuring
from songsheets.fit.columns import MAX_INSIDE, own_breaks, read_back
from songsheets.fit.passes import parted_pairs
from songsheets.profile import CCLI_LICENSE_ENV
from songsheets.service.model import Reading, ServiceSection
from tests.compose_helpers import LICENSE, entry, song_of

pytestmark = pytest.mark.xdist_group(name="render")

DAY = date(2026, 1, 4)
MAX_RENDERS = 45


@pytest.fixture(autouse=True)
def _lorem_license(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the CCLI license variable to the Lorem number for one test."""
    monkeypatch.setenv(CCLI_LICENSE_ENV, LICENSE)


def _source(name: str, sections: int, pairs: int) -> tuple[str, ...]:
    """Return a Lorem song called ``name`` of ``sections`` verses of ``pairs`` lines each."""
    lines = [f"{{title: {name}}}", "{key: G}"]
    for number in range(1, sections + 1):
        lines.append(f"{{start_of_verse: Verse {number}}}")
        lines.extend("[G]Lorem [C]ipsum dolor" for _ in range(pairs))
        lines.append("{end_of_verse}")
    return tuple(lines)


def _song_part(number: int, name: str, *, sections: int = 1, pairs: int = 1) -> SongPart:
    """Return the service's song ``number``, with its chord chart and its lyrics sheet."""
    song = song_of(*_source(name, sections, pairs))
    chart = packet_chart(song, ("G",)).document
    return SongPart(entry(number, name), chart, slide_lyrics(song, with_license=False).document)


def _reading_part() -> SectionPart:
    """Return a section with a reading of two paragraphs."""
    section = ServiceSection(
        line=1,
        heading="CTW",
        reading=Reading("Lorem 1:2", "ESV", text="x"),
        lyrics_heading=False,
        in_lyrics=True,
    )
    return SectionPart(section, ("Lorem ipsum.", "All: Dolor sit."))


def _parts() -> tuple[SectionPart | SongPart, ...]:
    """Return a reading and two short songs."""
    return (_reading_part(), _song_part(1, "Lorem"), _song_part(2, "Ipsum"))


def _text_lines(document: Document) -> list[tuple[int, int]]:
    """Return the paragraph and line index of every line of the document that has text."""
    return [
        (number, index)
        for number, paragraph in enumerate(document.paragraphs)
        for index, line in enumerate(paragraph.lines)
        if "".join(run.text for run in line.runs).strip()
    ]


def _title_spot(outline: Outline, name: str) -> tuple[int, int]:
    """Return the document paragraph and line of the first line of the block called ``name``."""
    at = 0
    for block in outline.blocks:
        if block.name == name:
            return at, 0
        at += len(block.paragraphs)
    raise AssertionError(name)


def _long_outline() -> Outline:
    """Return a file of the date and one song of 12 sections of 4 pairs: longer than a column."""
    return chords_outline(DAY, (_song_part(1, "Lorem", sections=12, pairs=4),))


def _roomy_outline() -> Outline:
    """Return a file of a reading and five songs that each need a column of their own.

    Each song is two verses of two pairs, about half a column: the first layout puts every
    song at the top of a column and uses three pages; the columns hold two songs each.
    """
    names = ("Lorem", "Ipsum", "Dolor", "Sit", "Amet")
    songs = [_song_part(number, name, sections=2, pairs=2) for number, name in enumerate(names, 1)]
    return chords_outline(DAY, (_reading_part(), *songs))


def _refitted(outline: Outline, document: Document) -> Outline:
    """Return ``outline`` with the paragraphs of ``document``, which has the same count."""
    assert len(document.paragraphs) == len(outline.document().paragraphs)
    blocks = []
    at = 0
    for block in outline.blocks:
        count = len(block.paragraphs)
        blocks.append(replace(block, paragraphs=document.paragraphs[at : at + count]))
        at += count
    return replace(outline, blocks=tuple(blocks))


def _compact_and_check(engine: render.Engine) -> None:
    """Fit ``_roomy_outline`` with ``engine`` and check what the compaction promises."""
    outline = _roomy_outline()
    with measuring(engine) as measure:
        roomy = measure(outline.document())
        fitted = fit_chords(outline, measure)
        again = measure(fitted.document)
    assert roomy.page_count > 1
    assert again.page_count < roomy.page_count
    assert any(note.startswith("compacted the columns: ") for note in fitted.notes)
    assert parted_pairs(fitted.document, again) == []
    harm, sound = read_back(
        _refitted(outline, fitted.document), again, whole_songs=False, own=own_breaks(outline)
    )
    assert sound
    assert harm.inside <= MAX_INSIDE
    assert fitted.renders <= MAX_RENDERS


def _fit_and_check(engine: render.Engine) -> tuple[Measured, list[str], int]:
    """Fit the long song with ``engine`` and return a fresh measurement, the notes and renders."""
    with measuring(engine) as measure:
        fitted = fit_chords(_long_outline(), measure)
        again = measure(fitted.document)
    assert parted_pairs(fitted.document, again) == []
    return again, list(fitted.notes), fitted.renders


class TestRenderMeasureWithLibreOffice:
    """Tests of the measure made from LibreOffice."""

    def test_every_line_of_a_chords_file_has_a_landing_and_the_songs_are_in_their_columns(
        self,
    ) -> None:
        """When a chords file is drawn, measuring should land every line, song 2 in column 1.

        Function under test: :func:`songsheets.fit.rendering.measuring`
        """
        # Arrange
        outline = chords_outline(DAY, _parts())
        document = outline.document()

        # Act
        with measuring(render.Engine.LIBREOFFICE) as measure:
            found = measure(document)

        # Assert
        assert all(spot in found.landings for spot in _text_lines(document))
        second = found.landings[_title_spot(outline, "Ipsum")]
        assert (second.first.page, second.first.column) == (1, 1)
        date_line = found.landings[(0, 0)]
        assert (date_line.first.page, date_line.first.column) == (1, 0)

    def test_every_line_of_a_lyrics_file_has_a_landing(self) -> None:
        """When a lyrics file is drawn, measuring should land every line with text.

        Function under test: :func:`songsheets.fit.rendering.measuring`
        """
        # Arrange
        outline = lyrics_outline(DAY, _parts())
        document = outline.document()

        # Act
        with measuring(render.Engine.LIBREOFFICE) as measure:
            found = measure(document)

        # Assert
        assert all(spot in found.landings for spot in _text_lines(document))
        assert found.page_count >= 1


class TestFitChordsWithLibreOffice:
    """Tests of fit_chords with the real measure."""

    def test_a_song_longer_than_a_column_is_divided_and_no_pair_is_parted(self) -> None:
        """When a song is longer than a column, fit_chords should divide it at a label.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange & Act
        _, notes, renders = _fit_and_check(render.Engine.LIBREOFFICE)

        # Assert
        assert any(note.startswith("divided Lorem before ") for note in notes)
        assert renders <= MAX_RENDERS

    def test_a_service_the_roomy_layout_puts_on_more_pages_is_compacted(self) -> None:
        """When songs share columns, fit_chords should use fewer pages and part no pair.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange / Act / Assert
        _compact_and_check(render.Engine.LIBREOFFICE)


@pytest.mark.local
class TestFitChordsWithOnlyOffice:
    """The same fitting with OnlyOffice, where the sheets are printed. Local: needs OnlyOffice."""

    def test_a_song_longer_than_a_column_is_divided_and_no_pair_is_parted(self) -> None:
        """When OnlyOffice draws a long song, fit_chords should divide it and part no pair.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange & Act
        _, notes, renders = _fit_and_check(render.Engine.ONLYOFFICE)

        # Assert
        assert any(note.startswith("divided Lorem before ") for note in notes)
        assert renders <= MAX_RENDERS

    def test_a_service_the_roomy_layout_puts_on_more_pages_is_compacted(self) -> None:
        """When OnlyOffice draws songs that share columns, fit_chords should save pages.

        Function under test: :func:`songsheets.fit.passes.fit_chords`
        """
        # Arrange / Act / Assert
        _compact_and_check(render.Engine.ONLYOFFICE)
