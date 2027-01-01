"""Tests for the outlines of the combined files and of the large print copy."""

from __future__ import annotations

from datetime import date

import pytest

from songsheets.compose import slide_lyrics
from songsheets.compose.combined import (
    SectionPart,
    SongPart,
    chords_outline,
    combined_chords,
    combined_lyrics,
    lyrics_outline,
)
from songsheets.compose.large_print import (
    ColumnBreak,
    Layout,
    Spot,
    large_print_copy,
    large_print_outline,
)
from songsheets.compose.model import BlockKind
from songsheets.compose.packet import packet_chart
from songsheets.compose.text import label_of
from songsheets.docx_io import Document, Footer, Line, PageSetup, Paragraph, Run
from songsheets.profile import PACKET, PACKET_LARGE_PRINT, PACKET_LYRICS
from songsheets.service.model import Reading, ServiceSection
from tests.chart_helpers import authors, ccli, chord_line, label, lyric, roadmap, spacer, title
from tests.compose_helpers import entry, song_of, text_of

pytestmark = pytest.mark.usefixtures("lorem_license")

DAY = date(2026, 1, 4)
SOURCE = (
    "{title: Lorem}",
    "{key: G}",
    "{x_roadmap: V1}",
    "{start_of_verse: Verse 1}",
    "[G]Lorem ipsum",
    "{end_of_verse}",
)
BODY = PACKET.body_pt


def chart(name: str) -> Document:
    """Return the packet chart of a one-verse Lorem song called ``name``."""
    source = (f"{{title: {name}}}", *SOURCE[1:])
    return packet_chart(song_of(*source), ("G",)).document


def song_part(number: int, name: str, lyrics: Document | None = None) -> SongPart:
    """Return the service's song ``number`` with a one-verse chart and, if given, its lyrics."""
    return SongPart(entry(number, name), chart(name), lyrics)


def reading_part(*, lyrics_heading: bool = False, in_lyrics: bool = True) -> SectionPart:
    """Return a section with a reading of two paragraphs."""
    section = ServiceSection(
        line=1,
        heading="CTW",
        reading=Reading("Lorem 1:2", "ESV", text="x"),
        lyrics_heading=lyrics_heading,
        in_lyrics=in_lyrics,
    )
    return SectionPart(section, ("Lorem ipsum.", "All: Dolor sit."))


def service_parts() -> tuple[SectionPart | SongPart, ...]:
    """Return a section with a reading and two songs."""
    return (reading_part(), song_part(1, "Lorem"), song_part(2, "Ipsum"))


def lyrics_of(name: str) -> Document:
    """Return the slide lyrics sheet of a Lorem song called ``name``."""
    source = (
        f"{{title: {name}}}",
        "{key: G}",
        "{start_of_verse: Verse 1}",
        "[G]Lorem ipsum dolor",
        "{end_of_verse}",
    )
    return slide_lyrics(song_of(*source), with_license=False).document


# combined_chords, combined_lyrics and large_print_copy are now thin wrappers over the outlines,
# so the unchanged test_compose_combined_*.py and test_compose_large_print.py suites are what
# protect the bytes; the "document equals" tests below only check the wiring.
class TestChordsOutline:
    """Tests of :func:`songsheets.compose.combined.chords_outline`."""

    def test_the_document_is_what_combined_chords_builds(self) -> None:
        """When a service is outlined, chords_outline should hold combined_chords' document.

        Function under test: :func:`songsheets.compose.combined.chords_outline`
        """
        # Arrange
        parts = service_parts()

        # Act
        outline = chords_outline(DAY, parts)

        # Assert
        assert outline.document() == combined_chords(DAY, parts).document
        assert [block.kind for block in outline.blocks] == [
            BlockKind.DATE,
            BlockKind.SECTION,
            BlockKind.SONG,
            BlockKind.SONG,
        ]

    def test_blocks_are_named_by_date_heading_and_song(self) -> None:
        """When a service is outlined, chords_outline should name each block for reports.

        Function under test: :func:`songsheets.compose.combined.chords_outline`
        """
        # Arrange
        parts = service_parts()

        # Act
        names = [block.name for block in chords_outline(DAY, parts).blocks]

        # Assert
        assert names == ["the date", "CTW", "Lorem", "Ipsum"]

    def test_a_song_with_no_paragraphs_gives_no_block(self) -> None:
        """When a song's chart is empty, chords_outline should give it no block.

        Function under test: :func:`songsheets.compose.combined.chords_outline`
        """
        # Arrange
        empty = SongPart(entry(1, "Lorem"), Document((), chart("Lorem").page))

        # Act
        outline = chords_outline(DAY, (empty, song_part(2, "Ipsum")))

        # Assert
        assert [block.name for block in outline.blocks] == ["the date", "Ipsum"]

    def test_a_chart_of_two_paragraphs_is_one_block(self) -> None:
        """When a chart has two paragraphs, chords_outline should keep them in one block.

        Function under test: :func:`songsheets.compose.combined.chords_outline`
        """
        # Arrange
        first = chart("Lorem")
        two = Document((*first.paragraphs, *first.paragraphs), first.page)

        # Act
        outline = chords_outline(DAY, (SongPart(entry(1, "Lorem"), two),))

        # Assert
        assert len(outline.blocks[1].paragraphs) == 2 * len(first.paragraphs)

    def test_the_sheet_is_the_packet(self) -> None:
        """When a service is outlined, chords_outline should say its sheet is the packet.

        Function under test: :func:`songsheets.compose.combined.chords_outline`
        """
        # Arrange & Act
        outline = chords_outline(DAY, service_parts())

        # Assert
        assert outline.sheet is PACKET

    def test_a_church_is_on_the_date_block_and_no_notes_come_with_it(self) -> None:
        """When a church is given, chords_outline should put it on the date line.

        Function under test: :func:`songsheets.compose.combined.chords_outline`
        """
        # Arrange & Act
        outline = chords_outline(DAY, service_parts(), church="Lorem Ipsum Church")

        # Assert
        date_block = outline.blocks[0]
        assert date_block.kind == BlockKind.DATE
        assert text_of(date_block.paragraphs[0].lines[0]) == "January 4, 2026  Lorem Ipsum Church"
        assert outline.notes == ()


class TestLyricsOutline:
    """Tests of :func:`songsheets.compose.combined.lyrics_outline`."""

    def test_the_document_is_what_combined_lyrics_builds(self) -> None:
        """When a service is outlined, lyrics_outline should hold combined_lyrics' document.

        Function under test: :func:`songsheets.compose.combined.lyrics_outline`
        """
        # Arrange
        parts = (
            reading_part(),
            SongPart(entry(1, "Lorem"), chart("Lorem"), lyrics_of("Lorem")),
            SongPart(entry(2, "Ipsum", hymnal="133"), chart("Ipsum")),
        )

        # Act
        outline = lyrics_outline(DAY, parts)

        # Assert
        assert outline.document() == combined_lyrics(DAY, parts).document
        assert outline.sheet is PACKET_LYRICS
        assert [(b.kind, b.name) for b in outline.blocks] == [
            (BlockKind.DATE, "the date"),
            (BlockKind.READING, "Lorem 1:2"),
            (BlockKind.SONG, "Lorem"),
            (BlockKind.HYMN, "Ipsum"),
        ]

    @pytest.mark.parametrize(("heading", "paragraphs"), [(False, 2), (True, 3)])
    def test_a_reading_is_one_block(self, heading: bool, paragraphs: int) -> None:
        """When a reading is outlined, lyrics_outline should make it one block.

        Function under test: :func:`songsheets.compose.combined.lyrics_outline`
        """
        # Arrange
        parts = (reading_part(lyrics_heading=heading),)

        # Act
        block = lyrics_outline(DAY, parts).blocks[1]

        # Assert
        assert block.kind is BlockKind.READING
        assert len(block.paragraphs) == paragraphs

    def test_what_prints_nothing_gives_no_block(self) -> None:
        """When a part prints nothing, lyrics_outline should give it no block.

        Function under test: :func:`songsheets.compose.combined.lyrics_outline`
        """
        # Arrange
        bare = ServiceSection(line=1, heading="Prayer")
        parts = (
            SectionPart(bare),
            reading_part(in_lyrics=False),
            song_part(1, "Lorem"),
        )

        # Act
        outline = lyrics_outline(DAY, parts)

        # Assert
        assert [block.kind for block in outline.blocks] == [BlockKind.DATE]


PAGE = PageSetup(
    margin_top=PACKET.margin_top,
    margin_bottom=PACKET.margin_bottom,
    margin_left=PACKET.margin_left,
    margin_right=PACKET.margin_right,
)
FOOTER = Footer((Run("CCLI License # 0000000", 6),), 12)


class TestLyricsOutlineChurch:
    """Tests of the church name in :func:`songsheets.compose.combined.lyrics_outline`."""

    def test_a_church_is_on_the_date_block(self) -> None:
        """When a church is given, lyrics_outline should put it on the date line.

        Function under test: :func:`songsheets.compose.combined.lyrics_outline`
        """
        # Arrange & Act
        outline = lyrics_outline(DAY, service_parts(), church="Lorem Ipsum Church")

        # Assert
        date_block = outline.blocks[0]
        assert text_of(date_block.paragraphs[0].lines[0]) == "January 4, 2026  Lorem Ipsum Church"
        assert outline.notes == ()


def date_paragraph() -> Paragraph:
    """Return the first paragraph of a file: a date line."""
    return Paragraph((Line((Run("January 4, 2026", 14.0),), 14.0),), spacing_after=160)


def section_paragraph() -> Paragraph:
    """Return a section paragraph: a bold label and one line of words."""
    return Paragraph((label("Prayer Time"), lyric("Lorem ipsum")), spacing_after=160)


def song_paragraph(name: str = "Lorem Ipsum (140)") -> Paragraph:
    """Return a song's paragraph."""
    return Paragraph(
        (
            title(name),
            authors("Dolor Sit"),
            roadmap("V1"),
            spacer(),
            label("Verse 1"),
            chord_line("G"),
            lyric("Lorem ipsum"),
            spacer(),
            ccli("CCLI Song # 0000000"),
        ),
        spacing_after=160,
    )


def packet_file() -> Document:
    """Return a combined chords file of a date, a section and two songs."""
    paragraphs = (date_paragraph(), section_paragraph(), song_paragraph(), song_paragraph("Ipsum"))
    return Document(paragraphs, PAGE, FOOTER)


class TestLargePrintOutline:
    """Tests of :func:`songsheets.compose.large_print.large_print_outline`."""

    @pytest.mark.parametrize(
        "layout",
        [
            Layout(),
            Layout(
                column_breaks=(
                    ColumnBreak(Spot("Lorem Ipsum", "Verse 1")),
                    ColumnBreak(Spot("Ipsum"), right_column=True),
                )
            ),
        ],
    )
    def test_the_document_is_what_large_print_copy_builds(self, layout: Layout) -> None:
        """When a file is outlined, large_print_outline should hold large_print_copy's document.

        Function under test: :func:`songsheets.compose.large_print.large_print_outline`
        """
        # Arrange
        packet = packet_file()

        # Act
        outline, notes = large_print_outline(packet, layout)

        # Assert
        built = large_print_copy(packet, layout)
        assert outline.document() == built.document
        assert notes == built.notes

    def test_blocks_have_a_kind_and_a_name(self) -> None:
        """When a file is outlined, large_print_outline should type and name each block.

        Function under test: :func:`songsheets.compose.large_print.large_print_outline`
        """
        # Arrange
        packet = packet_file()

        # Act
        outline, _ = large_print_outline(packet, Layout())

        # Assert
        assert [(b.kind, b.name) for b in outline.blocks] == [
            (BlockKind.DATE, "the date"),
            (BlockKind.SECTION, "Prayer Time"),
            (BlockKind.SONG, "Lorem Ipsum"),
            (BlockKind.SONG, "Ipsum"),
        ]

    def test_a_long_section_is_named_by_its_first_two_words(self) -> None:
        """When a section starts with three words, large_print_outline should name it by two.

        Function under test: :func:`songsheets.compose.large_print.large_print_outline`
        """
        # Arrange
        long = Paragraph((label("Prayer Time Together"), lyric("Lorem ipsum")), spacing_after=160)
        packet = Document((date_paragraph(), long), PAGE, FOOTER)

        # Act
        outline, _ = large_print_outline(packet, Layout())

        # Assert
        assert [(b.kind, b.name) for b in outline.blocks] == [
            (BlockKind.DATE, "the date"),
            (BlockKind.SECTION, "Prayer Time ..."),
        ]

    def test_the_page_footer_size_and_sheet_are_carried_over(self) -> None:
        """When a file is outlined, large_print_outline should keep its page and footer.

        Function under test: :func:`songsheets.compose.large_print.large_print_outline`
        """
        # Arrange
        packet = packet_file()

        # Act
        outline, _ = large_print_outline(packet, Layout())

        # Assert
        assert (outline.page, outline.footer) == (packet.page, packet.footer)
        assert outline.default_size == packet.default_size
        assert outline.sheet is PACKET_LARGE_PRINT


class TestLabelOf:
    """Tests of :func:`songsheets.compose.text.label_of`."""

    def test_a_label_gives_its_text_without_the_cue(self) -> None:
        """When a line is a label with a cue, label_of should give the label alone.

        Function under test: :func:`songsheets.compose.text.label_of`
        """
        # Arrange
        plain, cued = label("Verse 1"), label("Verse 1", "quietly")

        # Act
        found = (label_of(plain), label_of(cued))

        # Assert
        assert found == ("Verse 1", "Verse 1")

    def test_other_lines_give_none(self) -> None:
        """When a line is words, chords or blank, label_of should give None.

        Function under test: :func:`songsheets.compose.text.label_of`
        """
        # Arrange
        lines = (lyric("Lorem ipsum"), chord_line("G"), spacer())

        # Act
        found = [label_of(line) for line in lines]

        # Assert
        assert found == [None, None, None]
