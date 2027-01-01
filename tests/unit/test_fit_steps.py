"""Tests for the changes a pass can make to a block of a combined file."""

from __future__ import annotations

from dataclasses import replace

import pytest

from songsheets.compose.model import BlockKind, OutlineBlock
from songsheets.compose.references import BOOKS
from songsheets.compose.text import run_width
from songsheets.docx_io import Line, Paragraph, Run
from songsheets.fit.steps import (
    abbreviated,
    blank_before,
    close_heading,
    divided,
    division_points,
    is_cue_only,
    is_pair,
    right_column,
    run_together,
    with_break,
    without_break,
    without_edge_blanks,
)
from tests.chart_helpers import ccli, chord_line, label, lyric, spacer
from tests.fit_helpers import date_block, lyrics_song_block, section_block, song_block


def texts(block: OutlineBlock) -> list[list[str]]:
    """Return the text of every line of every paragraph of ``block``."""
    return [["".join(run.text for run in line.runs) for line in p.lines] for p in block.paragraphs]


def heading_block(reference: str) -> OutlineBlock:
    """Return a section whose heading is a bold label, ``reference`` and a smaller translation."""
    line = Line(
        (Run("Reading:", 12.0, bold=True), Run(f" {reference} ", 12.0), Run("ESV", 10.0)), 12.0
    )
    return OutlineBlock(BlockKind.SECTION, "Reading", (Paragraph((line,), spacing_after=160),))


def width_of(block: OutlineBlock) -> int:
    """Return the width of the first line of ``block``, in millipoints."""
    return sum(run_width(run) for run in block.paragraphs[0].lines[0].runs)


class TestDivisionPoints:
    """Tests of :func:`songsheets.fit.steps.division_points`."""

    def test_a_chart_gives_its_labels(self) -> None:
        """When a chart has three sections, division_points should give the three labels.

        Function under test: :func:`songsheets.fit.steps.division_points`
        """
        # Arrange
        block = song_block("Lorem", [("Verse 1", 1), ("Chorus", 1), ("Verse 2", 1)])

        # Act
        points = division_points(block)

        # Assert
        assert points == ((0, 3), (0, 7), (0, 11))

    def test_a_label_in_the_first_line_is_not_a_point(self) -> None:
        """When a block starts with a label, division_points should not give that line.

        Function under test: :func:`songsheets.fit.steps.division_points`
        """
        # Arrange
        label = Line((Run("Verse 1", 12.0, bold=True),), 12.0)
        block = OutlineBlock(BlockKind.SONG, "Lorem", (Paragraph((label, label)),))

        # Act
        points = division_points(block)

        # Assert
        assert points == ((0, 1),)

    def test_a_section_gives_none(self) -> None:
        """When a block is a section, division_points should give no point.

        Function under test: :func:`songsheets.fit.steps.division_points`
        """
        # Arrange
        block = section_block("Prayer", text=("lorem", "ipsum"))

        # Act
        found = division_points(block)

        # Assert
        assert found == ()

    def test_points_name_the_paragraph_of_a_divided_block(self) -> None:
        """When a song is divided in two, division_points should name the right paragraph.

        Function under test: :func:`songsheets.fit.steps.division_points`
        """
        # Arrange
        block = divided(song_block("Lorem", [("Verse 1", 1), ("Chorus", 1)]), (0, 7))

        # Act
        points = division_points(block)

        # Assert
        assert points == ((0, 3), (1, 0))


class TestDivisionPointsAfterTheFirstParagraph:
    """Tests of :func:`songsheets.fit.steps.division_points` on a block of two paragraphs."""

    def test_a_label_below_only_blank_lines_is_not_a_point(self) -> None:
        """When a second paragraph opens with blank lines, division_points should skip its label.

        Function under test: :func:`songsheets.fit.steps.division_points`
        """
        # Arrange
        # Paragraph 1 is a title and a label; paragraph 2 is two blank lines, a label, a line.
        label = Line((Run("Verse 1", 12.0, bold=True),), 12.0)
        text = Line((Run("lorem", 12.0),), 12.0)
        blank = Line((), 12.0)
        block = OutlineBlock(
            BlockKind.SONG,
            "Lorem",
            (Paragraph((text, label, text)), Paragraph((blank, blank, label, text))),
        )

        # Act
        points = division_points(block)

        # Assert: the label at (0, 1) counts; the label at (1, 2) has only blank lines above it
        assert points == ((0, 1),)


class TestCloseHeading:
    """Tests of :func:`songsheets.fit.steps.close_heading`."""

    def test_the_text_starts_on_the_headings_line(self) -> None:
        """When a section has a heading and two text lines, close_heading should join the first.

        Function under test: :func:`songsheets.fit.steps.close_heading`
        """
        # Arrange
        block = section_block("Prayer", text=("lorem", "ipsum"))

        # Act
        closed = close_heading(block)

        # Assert
        assert closed is not None
        assert texts(closed) == [["Prayer: Lorem 1:1 ESV lorem", "ipsum"]]

    def test_an_all_line_as_the_second_text_line_stays_alone(self) -> None:
        """When the second text line is an All line, close_heading should join only the first.

        Function under test: :func:`songsheets.fit.steps.close_heading`
        """
        # Arrange
        block = section_block("Prayer", text=("lorem", "All: ipsum"))

        # Act
        closed = close_heading(block)

        # Assert
        assert closed is not None
        assert texts(closed) == [["Prayer: Lorem 1:1 ESV lorem", "All: ipsum"]]

    @pytest.mark.parametrize(
        "block",
        [
            section_block("Prayer"),
            song_block("Lorem", [("Verse 1", 1)]),
            section_block("Prayer", text=("All: lorem",)),
        ],
    )
    def test_there_is_nothing_to_close(self, block: OutlineBlock) -> None:
        """When a block is a lone heading, a song or opens with All, close_heading gives None.

        Function under test: :func:`songsheets.fit.steps.close_heading`
        """
        # Arrange & Act
        closed = close_heading(block)

        # Assert
        assert closed is None


class TestWithoutEdgeBlanks:
    """Tests of :func:`songsheets.fit.steps.without_edge_blanks`."""

    def test_both_blank_lines_are_removed(self) -> None:
        """When a song has both edge blank lines, without_edge_blanks should remove both.

        Function under test: :func:`songsheets.fit.steps.without_edge_blanks`
        """
        # Arrange
        block = song_block("Lorem", [("Verse 1", 1)])

        # Act
        result = without_edge_blanks(block)

        # Assert
        assert result is not None
        assert texts(result) == [
            ["Lorem", "Lorem Ipsum", "Verse 1", "G    C", "lorem ipsum dolor", "CCLI Song # 0"]
        ]

    def test_a_song_without_ccli_loses_only_its_header_blank(self) -> None:
        """When a song has no CCLI line, without_edge_blanks should remove only the header one.

        Function under test: :func:`songsheets.fit.steps.without_edge_blanks`
        """
        # Arrange
        block = song_block("Lorem", [("Verse 1", 1)], ccli=False)

        # Act
        result = without_edge_blanks(block)

        # Assert
        assert result is not None
        assert len(result.paragraphs[0].lines) == len(block.paragraphs[0].lines) - 1

    def test_a_second_call_changes_nothing(self) -> None:
        """When a song's edge blank lines are gone, without_edge_blanks should give None.

        Function under test: :func:`songsheets.fit.steps.without_edge_blanks`
        """
        # Arrange
        once = without_edge_blanks(song_block("Lorem", [("Verse 1", 1)]))
        assert once is not None

        # Act
        twice = without_edge_blanks(once)

        # Assert
        assert twice is None

    def test_a_lyrics_song_loses_its_blank_above_the_ccli_line(self) -> None:
        """When a lyrics song is given, without_edge_blanks should keep its lines in order.

        Function under test: :func:`songsheets.fit.steps.without_edge_blanks`
        """
        # Arrange
        block = lyrics_song_block("Lorem", [1])

        # Act
        result = without_edge_blanks(block)

        # Assert
        assert result is not None
        assert texts(result) == [["Lorem", "Lorem Ipsum", "lorem ipsum dolor", "CCLI Song # 0"]]


class TestWithoutEdgeBlanksSafeToRepeat:
    """Tests that :func:`songsheets.fit.steps.without_edge_blanks` is safe to call twice."""

    def test_a_chart_keeps_the_blank_lines_between_its_sections(self) -> None:
        """When a three-section chart is trimmed twice, without_edge_blanks should keep them.

        Function under test: :func:`songsheets.fit.steps.without_edge_blanks`
        """
        # Arrange
        block = song_block("Lorem", [("Verse 1", 1), ("Chorus", 1), ("Verse 2", 1)])

        # Act
        once = without_edge_blanks(block)
        twice = without_edge_blanks(once) if once is not None else block

        # Assert
        # Header blank (index 2) and the blank above CCLI go; the two between sections stay.
        assert once is not None
        assert texts(once) == [
            [
                "Lorem",
                "Lorem Ipsum",
                "Verse 1",
                "G    C",
                "lorem ipsum dolor",
                "",
                "Chorus",
                "G    C",
                "lorem ipsum dolor",
                "",
                "Verse 2",
                "G    C",
                "lorem ipsum dolor",
                "CCLI Song # 0",
            ]
        ]
        assert twice is None

    def test_a_lyrics_song_keeps_the_blank_lines_between_its_stanzas(self) -> None:
        """When a three-stanza lyrics song is trimmed twice, without_edge_blanks should keep them.

        Function under test: :func:`songsheets.fit.steps.without_edge_blanks`
        """
        # Arrange
        block = lyrics_song_block("Lorem", [2, 2, 2])

        # Act
        once = without_edge_blanks(block)
        twice = without_edge_blanks(once) if once is not None else block

        # Assert
        # Title, authors, [header blank gone], 2 lines, blank, 2 lines, blank, 2 lines,
        # [blank above CCLI gone], CCLI.
        assert once is not None
        stanza = "lorem ipsum dolor"
        assert texts(once) == [
            [
                *["Lorem", "Lorem Ipsum", stanza, stanza, "", stanza, stanza, "", stanza, stanza],
                "CCLI Song # 0",
            ]
        ]
        assert twice is None

    def test_a_key_change_chart_keeps_its_header_blank_line(self) -> None:
        """When a block has two paragraphs, without_edge_blanks should keep its header blank.

        Function under test: :func:`songsheets.fit.steps.without_edge_blanks`
        """
        # Arrange
        # The second paragraph starts with blank lines that line it up with the first.
        one = song_block("Lorem", [("Verse 1", 1)], ccli=False)
        blank = Line((), 7.0)
        second = Paragraph((blank, blank, *one.paragraphs[0].lines[3:]), column_break_before=True)
        block = replace(one, paragraphs=(*one.paragraphs, second))

        # Act
        result = without_edge_blanks(block)

        # Assert: nothing to remove (no CCLI line either)
        assert result is None


class TestDivided:
    """Tests of :func:`songsheets.fit.steps.divided`."""

    def test_the_first_part_ends_with_the_blank_line(self) -> None:
        """When a song is divided before a label, divided should start a column there.

        Function under test: :func:`songsheets.fit.steps.divided`
        """
        # Arrange
        block = song_block("Lorem", [("Verse 1", 1), ("Chorus", 1)])

        # Act
        result = divided(block, (0, 7))

        # Assert
        first, second = result.paragraphs
        assert texts(result)[0][-1] == ""
        assert texts(result)[1][0] == "Chorus"
        assert (first.column_break_before, second.column_break_before) == (True, True)
        assert (second.spacing_after, second.line_spacing) == (160, 240)

    def test_line_zero_of_a_second_paragraph_only_sets_the_break(self) -> None:
        """When the spot is line 0 of a paragraph, divided should set its column break.

        Function under test: :func:`songsheets.fit.steps.divided`
        """
        # Arrange
        block = song_block("Lorem", [("Verse 1", 1), ("Chorus", 1)])
        two = divided(block, (0, 7))
        loose = replace(
            two,
            paragraphs=(two.paragraphs[0], replace(two.paragraphs[1], column_break_before=False)),
        )

        # Act
        result = divided(loose, (1, 0))

        # Assert
        assert len(result.paragraphs) == 2
        assert result.paragraphs[1].column_break_before


class TestBreaks:
    """Tests of :func:`songsheets.fit.steps.with_break` and :func:`without_break`."""

    def test_a_break_can_be_added_and_removed(self) -> None:
        """When a break is added and then removed, with_break and without_break should undo it.

        Function under test: :func:`songsheets.fit.steps.without_break`
        """
        # Arrange
        block = song_block("Lorem", [("Verse 1", 1)], column_break=False)

        # Act
        added = with_break(block)
        removed = without_break(added)

        # Assert
        assert added.paragraphs[0].column_break_before
        assert removed == block
        assert without_break(block) is None

    def test_a_block_with_no_paragraphs_is_unchanged(self) -> None:
        """When a block has no paragraphs, with_break should return it unchanged.

        Function under test: :func:`songsheets.fit.steps.with_break`
        """
        # Arrange
        block = OutlineBlock(BlockKind.SONG, "Lorem", ())

        # Act
        result = with_break(block)

        # Assert
        assert result == block


class TestRunTogether:
    """Tests of :func:`songsheets.fit.steps.run_together`."""

    def test_plain_lines_become_one(self) -> None:
        """When a reading has three plain lines, run_together should join them with spaces.

        Function under test: :func:`songsheets.fit.steps.run_together`
        """
        # Arrange
        block = section_block("Reading", text=("lorem", "ipsum", "dolor"))

        # Act
        result = run_together(block)

        # Assert
        assert result is not None
        assert texts(result) == [["Reading: Lorem 1:1 ESV", "lorem ipsum dolor"]]

    def test_an_all_line_starts_a_line(self) -> None:
        """When a reading has an All line, run_together should keep it on a line of its own.

        Function under test: :func:`songsheets.fit.steps.run_together`
        """
        # Arrange
        block = section_block("Reading", text=("plain", "All: lorem", "one", "two"))

        # Act
        result = run_together(block)

        # Assert
        assert result is not None
        assert texts(result)[0][1:] == ["plain", "All: lorem", "one two"]

    def test_superscripts_survive(self) -> None:
        """When a line has a superscript verse number, run_together should keep that run.

        Function under test: :func:`songsheets.fit.steps.run_together`
        """
        # Arrange
        block = section_block("Reading", text=("lorem", "ipsum"))
        lines = list(block.paragraphs[0].lines)
        lines[2] = Line((Run("2", 12.0, superscript=True), Run("ipsum", 12.0)), 12.0)
        block = replace(block, paragraphs=(replace(block.paragraphs[0], lines=tuple(lines)),))

        # Act
        result = run_together(block)

        # Assert
        assert result is not None
        assert any(run.superscript for run in result.paragraphs[0].lines[1].runs)

    def test_an_all_line_as_the_second_text_line_stays_alone(self) -> None:
        """When the second text line is an All line, run_together should not join across it.

        Function under test: :func:`songsheets.fit.steps.run_together`
        """
        # Arrange
        block = section_block("Reading", text=("one", "All: lorem", "two", "three"))

        # Act
        result = run_together(block)

        # Assert
        assert result is not None
        assert texts(result)[0][1:] == ["one", "All: lorem", "two three"]

    @pytest.mark.parametrize(
        "block",
        [section_block("Reading", text=("lorem",)), section_block("Reading")],
    )
    def test_nothing_to_join(self, block: OutlineBlock) -> None:
        """When a reading has at most one text line, run_together should give None.

        Function under test: :func:`songsheets.fit.steps.run_together`
        """
        # Arrange & Act
        result = run_together(block)

        # Assert
        assert result is None


class TestAbbreviated:
    """Tests of :func:`songsheets.fit.steps.abbreviated`."""

    def test_a_book_is_abbreviated_until_the_heading_fits(self) -> None:
        """When a heading is too wide, abbreviated should shorten books until it fits.

        Function under test: :func:`songsheets.fit.steps.abbreviated`
        """
        # Arrange
        wide = heading_block("Luke 2:20; 2 Corinthians 5:19")
        fits = heading_block("Luke 2:20; 2 Cor. 5:19")

        # Act
        result = abbreviated(wide, width_of(fits))

        # Assert
        assert result == fits

    def test_a_heading_that_fits_is_left(self) -> None:
        """When a heading fits the column, abbreviated should give None.

        Function under test: :func:`songsheets.fit.steps.abbreviated`
        """
        # Arrange
        block = heading_block("Genesis 1:1")

        # Act
        result = abbreviated(block, width_of(block))

        # Assert
        assert result is None

    def test_a_book_outside_the_table_is_left(self) -> None:
        """When a wide heading names no book of the table, abbreviated should give None.

        Function under test: :func:`songsheets.fit.steps.abbreviated`
        """
        # Arrange
        block = heading_block("Luke 2:20")

        # Act
        result = abbreviated(block, 1)

        # Assert
        assert result is None

    def test_a_numbered_book_is_not_read_as_its_plain_name(self) -> None:
        """When a reference names 1 Corinthians, abbreviated should write 1 Cor.

        Function under test: :func:`songsheets.fit.steps.abbreviated`
        """
        # Arrange
        block = heading_block("1 Corinthians 1:1")

        # Act
        result = abbreviated(block, 1)

        # Assert
        assert result == heading_block("1 Cor. 1:1")

    def test_the_label_is_never_changed(self) -> None:
        """When the label holds a book's name, abbreviated should leave the label alone.

        Function under test: :func:`songsheets.fit.steps.abbreviated`
        """
        # Arrange
        line = Line(
            (Run("Romans:", 12.0, bold=True), Run(" Romans 1:1 ", 12.0), Run("ESV", 10.0)), 12.0
        )
        block = OutlineBlock(BlockKind.SECTION, "Romans", (Paragraph((line,)),))

        # Act
        result = abbreviated(block, 1)

        # Assert
        assert result is not None
        assert texts(result) == [["Romans: Rom. 1:1 ESV"]]

    def test_the_table_holds_the_spec_rows(self) -> None:
        """When the table is read, BOOKS should hold every row of the spec's list.

        Function under test: :func:`songsheets.fit.steps.abbreviated`
        """
        # Arrange
        expected = {
            "Genesis": "Gen.",
            "Exodus": "Ex.",
            "Leviticus": "Lev.",
            "Numbers": "Num.",
            "Deuteronomy": "Deut.",
            "Joshua": "Josh.",
            "Judges": "Judg.",
            "1 Samuel": "1 Sam.",
            "2 Samuel": "2 Sam.",
            "1 Chronicles": "1 Chron.",
            "2 Chronicles": "2 Chron.",
            "Nehemiah": "Neh.",
            "Esther": "Esth.",
            "Psalm": "Ps.",
            "Psalms": "Ps.",
            "Proverbs": "Prov.",
            "Ecclesiastes": "Eccles.",
            "Song of Solomon": "Song of Sol.",
            "Isaiah": "Isa.",
            "Jeremiah": "Jer.",
            "Lamentations": "Lam.",
            "Ezekiel": "Ezek.",
            "Daniel": "Dan.",
            "Hosea": "Hos.",
            "Obadiah": "Obad.",
            "Micah": "Mic.",
            "Nahum": "Nah.",
            "Habakkuk": "Hab.",
            "Zephaniah": "Zeph.",
            "Haggai": "Hag.",
            "Zechariah": "Zech.",
            "Malachi": "Mal.",
            "Matthew": "Matt.",
            "Romans": "Rom.",
            "1 Corinthians": "1 Cor.",
            "2 Corinthians": "2 Cor.",
            "Galatians": "Gal.",
            "Ephesians": "Eph.",
            "Philippians": "Phil.",
            "Colossians": "Col.",
            "1 Thessalonians": "1 Thess.",
            "2 Thessalonians": "2 Thess.",
            "1 Timothy": "1 Tim.",
            "2 Timothy": "2 Tim.",
            "Philemon": "Philem.",
            "Hebrews": "Heb.",
            "James": "Jas.",
            "1 Peter": "1 Pet.",
            "2 Peter": "2 Pet.",
            "Revelation": "Rev.",
        }

        # Act
        found = dict(BOOKS)

        # Assert
        assert found == expected

    def test_a_closed_up_heading_that_fits_by_itself_is_left(self) -> None:
        """When a closed-up heading fits alone, abbreviated should give None.

        Function under test: :func:`songsheets.fit.steps.abbreviated`
        """
        # Arrange
        # The heading is far narrower than the column; the text joined to it is not counted.
        # The reference names a book, so a wrong measure would abbreviate it.
        plain = heading_block("Genesis 1:1")
        text = Line((Run("lorem ipsum dolor " * 20, 12.0),), 12.0)
        block = replace(plain, paragraphs=(Paragraph((*plain.paragraphs[0].lines, text)),))
        closed = close_heading(block)
        assert closed is not None
        heading_only = width_of(plain)

        # Act
        result = abbreviated(closed, heading_only)

        # Assert
        assert result is None

    def test_a_book_name_inside_other_words_is_left(self) -> None:
        """When a book name sits mid-reference, abbreviated should not replace it.

        Function under test: :func:`songsheets.fit.steps.abbreviated`
        """
        # Arrange
        block = heading_block("See James 1:1")

        # Act
        result = abbreviated(block, 1)

        # Assert
        assert result is None

    def test_an_unmeasurable_character_gives_none(self) -> None:
        """When a heading holds a character no font has, abbreviated should give None.

        Function under test: :func:`songsheets.fit.steps.abbreviated`
        """
        # Arrange
        block = heading_block("Genesis \U0001f600 1:1")

        # Act
        result = abbreviated(block, 1)

        # Assert
        assert result is None


class TestBlankBefore:
    """Tests of :func:`songsheets.fit.steps.blank_before`."""

    def test_a_blank_paragraph_comes_first(self) -> None:
        """When a size is given, blank_before should put a one-blank-line paragraph first.

        Function under test: :func:`songsheets.fit.steps.blank_before`
        """
        # Arrange
        block = date_block()

        # Act
        result = blank_before(block, 7.0)

        # Assert
        assert result.paragraphs[0] == Paragraph(
            (Line((), 7.0),), spacing_after=0, line_spacing=240
        )
        assert result.paragraphs[1:] == block.paragraphs


class TestRightColumn:
    """Tests of :func:`songsheets.fit.steps.right_column`."""

    def test_a_spacer_with_a_break_comes_before_the_second_part(self) -> None:
        """When a song is divided for the right column, right_column should put a spacer first.

        Function under test: :func:`songsheets.fit.steps.right_column`
        """
        # Arrange
        block = song_block("Lorem", [("Verse 1", 1), ("Chorus", 1)])

        # Act
        result = right_column(block, (0, 7), 7.0)

        # Assert
        first, spacer, second = result.paragraphs
        assert spacer == Paragraph((Line((), 7.0),), column_break_before=True)
        assert second.column_break_before
        assert texts(result)[2][0] == "Chorus"
        assert len(first.lines) == 7

    def test_at_line_zero_two_paragraphs_come_out(self) -> None:
        """When the spot is line 0 of the only paragraph, right_column should give two.

        Function under test: :func:`songsheets.fit.steps.right_column`
        """
        # Arrange
        block = song_block("Lorem", [("Verse 1", 1)], column_break=False)

        # Act
        result = right_column(block, (0, 0), 7.0)

        # Assert
        assert [p.column_break_before for p in result.paragraphs] == [True, True]
        assert len(result.paragraphs) == 2


def _cue(text: str) -> Line:
    """Return a line of one cue run: bold and italic."""
    return Line((Run(text, 11.0, bold=True, italic=True),), 12.0)


class TestIsCueOnly:
    """Tests of :func:`songsheets.fit.steps.is_cue_only`."""

    def test_a_line_of_bold_italic_words_is_a_cue(self) -> None:
        """When every worded run is bold and italic, is_cue_only should say yes.

        Function under test: :func:`songsheets.fit.steps.is_cue_only`
        """
        # Arrange
        line = _cue("repeat to Lorem")

        # Act
        result = is_cue_only(line)

        # Assert
        assert result

    def test_a_run_of_spaces_beside_the_cue_is_ignored(self) -> None:
        """When a plain run holds only spaces, is_cue_only should still say yes.

        Function under test: :func:`songsheets.fit.steps.is_cue_only`
        """
        # Arrange
        line = Line((Run("  ", 12.0), Run("Lorem", 11.0, bold=True, italic=True)), 12.0)

        # Act
        result = is_cue_only(line)

        # Assert
        assert result

    @pytest.mark.parametrize(
        "line",
        [
            label("Verse 1", "Lorem"),
            lyric("lorem ipsum", "Lorem"),
            chord_line("G"),
            lyric("lorem ipsum"),
            spacer(),
            Line((Run("   ", 11.0, bold=True, italic=True),), 12.0),
        ],
        ids=["label with cue", "lyric with cue", "chords", "words", "blank", "spaces only"],
    )
    def test_any_other_line_is_not_a_cue(self, line: Line) -> None:
        """When a line has a plain or bold-only word, or no word, is_cue_only should say no.

        Function under test: :func:`songsheets.fit.steps.is_cue_only`
        """
        # Arrange / Act
        result = is_cue_only(line)

        # Assert
        assert not result


class TestIsPair:
    """Tests of :func:`songsheets.fit.steps.is_pair`."""

    @pytest.mark.parametrize(
        "line", [chord_line("G   C"), _cue("repeat to Lorem")], ids=["chords", "cue"]
    )
    def test_chords_or_a_cue_over_words_are_a_pair(self, line: Line) -> None:
        """When words are directly under chords or a cue, is_pair should say yes.

        Function under test: :func:`songsheets.fit.steps.is_pair`
        """
        # Arrange
        under = lyric("lorem ipsum dolor")

        # Act
        result = is_pair(line, under)

        # Assert
        assert result

    @pytest.mark.parametrize(
        "under",
        [
            spacer(),
            chord_line("C"),
            _cue("repeat to Lorem"),
            label("Chorus"),
            ccli("CCLI Song # 0"),
        ],
        ids=["blank", "chords", "cue", "label", "ccli"],
    )
    def test_chords_over_a_line_with_no_words_are_not_a_pair(self, under: Line) -> None:
        """When the line under chords holds no words of the song, is_pair should say no.

        Function under test: :func:`songsheets.fit.steps.is_pair`
        """
        # Arrange
        line = chord_line("G   C")

        # Act
        result = is_pair(line, under)

        # Assert
        assert not result

    @pytest.mark.parametrize(
        "line", [lyric("lorem ipsum"), label("Verse 1"), spacer()], ids=["words", "label", "blank"]
    )
    def test_a_line_that_is_not_chords_or_a_cue_has_no_pair(self, line: Line) -> None:
        """When the upper line is neither chords nor a cue, is_pair should say no.

        Function under test: :func:`songsheets.fit.steps.is_pair`
        """
        # Arrange
        under = lyric("lorem ipsum dolor")

        # Act
        result = is_pair(line, under)

        # Assert
        assert not result
