"""Unit tests for :mod:`songsheets.importers.lines` (spec section 5, rule 8).

Widths are Arial's in millipoints: at 12 pt a space is 3336, a bold
``G`` 9336 and a superscript ``7`` 4337 (65% of 6672, rounded half up).
"""

import pytest

from songsheets.docx_io import Document, Line, PageSetup, Paragraph, Run
from songsheets.importers.lines import (
    TAB_MARKER,
    SourceLine,
    Style,
    line_numbers,
    other_fonts,
    text_lines,
    without_start,
    word_lines,
)
from songsheets.importers.result import SongImportError
from songsheets.metrics import space_width


def document(*lines: tuple[Run, ...], column_break: bool = False) -> Document:
    """Return a one-paragraph document holding ``lines``."""
    return Document(
        paragraphs=(
            Paragraph(
                lines=tuple(Line(runs=runs, break_size=12) for runs in lines),
                column_break_before=column_break,
            ),
        ),
        page=PageSetup(),
    )


class TestWordLines:
    """Tests of :func:`songsheets.importers.lines.word_lines`."""

    def test_measures_each_character_in_its_own_style(self) -> None:
        """When a line mixes faces and a superscript, word_lines should measure each character.

        Function under test: :func:`songsheets.importers.lines.word_lines`
        """
        # Arrange
        doc = document((Run("G", 12, bold=True), Run("7", 12, bold=True, superscript=True)))

        # Act
        (line,) = word_lines(doc)

        # Assert
        assert line.text == "G7"
        assert line.xs == (0, 9336, 9336 + 4337)
        assert line.styles == (Style(bold=True, size=12), Style(True, False, True, 12))
        assert line.space == 3336
        assert line.allowance == 800

    def test_numbers_lines_across_paragraphs_and_marks_a_column_break(self) -> None:
        """When a document has two paragraphs, word_lines should number lines through both.

        Function under test: :func:`songsheets.importers.lines.word_lines`
        """
        # Arrange
        first = Paragraph(lines=(Line(runs=(Run("Lorem", 12),), break_size=12),) * 2)
        second = Paragraph(
            lines=(Line(runs=(Run("Ipsum", 12),), break_size=12),) * 2, column_break_before=True
        )
        doc = Document(paragraphs=(first, second), page=PageSetup())

        # Act
        lines = word_lines(doc)

        # Assert
        assert [line.number for line in lines] == [1, 2, 3, 4]
        assert [line.column_break for line in lines] == [False, False, True, False]

    def test_the_space_width_comes_from_the_text_not_the_line_break(self) -> None:
        """When a line's text is larger than its break, its space width should follow the text.

        Function under test: :func:`songsheets.importers.lines.word_lines`
        """
        # Arrange
        doc = Document(
            paragraphs=(Paragraph(lines=(Line(runs=(Run("Lorem", 20),), break_size=12),)),),
            page=PageSetup(),
        )

        # Act
        (line,) = word_lines(doc)

        # Assert
        assert line.space == space_width(20)

    def test_an_empty_line_takes_its_space_width_from_its_break(self) -> None:
        """When a line has no text, its space width should follow the line break's size.

        Function under test: :func:`songsheets.importers.lines.word_lines`
        """
        # Arrange
        doc = Document(
            paragraphs=(Paragraph(lines=(Line(runs=(), break_size=14),)),), page=PageSetup()
        )

        # Act
        (line,) = word_lines(doc)

        # Assert
        assert line.space == space_width(14)

    def test_a_character_with_no_width_names_its_line(self) -> None:
        """When a character is in neither font, word_lines should raise naming the line.

        Function under test: :func:`songsheets.importers.lines.word_lines`
        """
        # Arrange
        doc = document((Run("Lorem", 12),), (Run("Lorem " + chr(0x1F600), 12),))

        # Act & Assert
        with pytest.raises(SongImportError, match="line 2"):
            word_lines(doc)

    def test_a_tab_marker_is_read_as_a_space_and_the_line_is_flagged(self) -> None:
        """When a line holds the tab marker, word_lines should read a space and flag the line.

        Function under test: :func:`songsheets.importers.lines.word_lines`
        """
        # Arrange
        doc = document((Run("Lorem", 12),), (Run(f"Lorem{TAB_MARKER}ipsum", 12),))

        # Act
        lines = word_lines(doc)

        # Assert
        assert [line.held_tab for line in lines] == [False, True]
        assert lines[1].text == "Lorem ipsum"
        assert lines[1].xs[6] - lines[1].xs[5] == space_width(12)


class TestLineNumbers:
    """Tests of :func:`songsheets.importers.lines.line_numbers`."""

    @pytest.mark.parametrize(
        ("numbers", "expected"),
        [
            pytest.param((4,), "line 4", id="one"),
            pytest.param((2, 9), "lines 2 and 9", id="two"),
            pytest.param((4, 7, 12), "lines 4, 7 and 12", id="three"),
        ],
    )
    def test_when_given_numbers_should_name_them_in_words(
        self, numbers: tuple[int, ...], expected: str
    ) -> None:
        """When given line numbers, line_numbers should name them as "lines a, b and c".

        Function under test: :func:`songsheets.importers.lines.line_numbers`
        """
        # Arrange & Act
        result = line_numbers(numbers)

        # Assert
        assert result == expected


class TestOtherFonts:
    """Tests of :func:`songsheets.importers.lines.other_fonts`."""

    def test_names_fonts_other_than_arial(self) -> None:
        """When a document uses another font, other_fonts should name it once.

        Function under test: :func:`songsheets.importers.lines.other_fonts`
        """
        # Arrange
        doc = document(
            (Run("Lorem", 12, font="Calibri"), Run(chr(0x266D), 12, font="Segoe UI Symbol")),
            (Run("Ipsum", 12), Run("dolor", 12, font="Calibri")),
        )

        # Act
        found = other_fonts(doc)

        # Assert
        assert found == ("Calibri",)

    def test_a_run_with_no_text_names_no_font(self) -> None:
        """When a run holds no text or only spaces, other_fonts should not name its font.

        Function under test: :func:`songsheets.importers.lines.other_fonts`
        """
        # Arrange
        doc = document(
            (Run("Lorem", 12), Run("", 12, font="Calibri"), Run("  ", 12, font="Cambria"))
        )

        # Act
        found = other_fonts(doc)

        # Assert
        assert found == ()

    def test_a_run_holding_only_a_tab_is_not_a_font_in_use(self) -> None:
        """When a run of another font holds only a tab marker, other_fonts should not name it.

        Function under test: :func:`songsheets.importers.lines.other_fonts`
        """
        # Arrange
        doc = document((Run("Lorem", 12), Run(TAB_MARKER, 12, font="Calibri")))

        # Act
        found = other_fonts(doc)

        # Assert
        assert found == ()


class TestTextLines:
    """Tests of :func:`songsheets.importers.lines.text_lines`."""

    def test_columns_are_positions(self) -> None:
        """When a text file is read, text_lines should give one position per column.

        Function under test: :func:`songsheets.importers.lines.text_lines`
        """
        # Arrange
        text = chr(0xFEFF) + "G\tC\r\nLorem ipsum  \n"

        # Act
        lines = text_lines(text)

        # Assert
        assert [line.text for line in lines] == ["G       C", "Lorem ipsum", ""]
        assert lines[0].xs == tuple(range(10))
        assert (lines[0].space, lines[0].allowance) == (1, 0)

    def test_every_kind_of_line_ending_breaks_a_line(self) -> None:
        """When a text file uses CRLF, LF or a lone CR, text_lines should break at each.

        Function under test: :func:`songsheets.importers.lines.text_lines`
        """
        # Arrange
        text = "one\r\ntwo\nthree\rfour"

        # Act
        lines = text_lines(text)

        # Assert
        assert [line.text for line in lines] == ["one", "two", "three", "four"]


class TestWithoutStart:
    """Tests of :func:`songsheets.importers.lines.without_start`."""

    def test_when_cut_should_keep_the_positions_of_what_is_left_and_make_it_plain(self) -> None:
        """When the first characters are cut, without_start should keep xs and drop styles.

        Function under test: :func:`songsheets.importers.lines.without_start`
        """
        # Arrange
        text = "3. Lorem"
        bold_italic = Style(bold=True, italic=True, size=11.0)
        line = SourceLine(
            number=7,
            text=text,
            xs=tuple(range(0, 90, 10))[: len(text) + 1],
            styles=(bold_italic,) * len(text),
            space=10,
            allowance=3,
            held_tab=True,
        )

        # Act
        result = without_start(line, 3)

        # Assert
        assert result.text == "Lorem"
        assert result.xs == (30, 40, 50, 60, 70, 80)
        assert result.styles == (Style(size=11.0),) * 5
        assert (result.number, result.space, result.allowance, result.held_tab) == (7, 10, 3, True)

    def test_when_nothing_is_cut_should_only_make_the_styles_plain(self) -> None:
        """When given a count of 0, without_start should keep the text and plain the styles.

        Function under test: :func:`songsheets.importers.lines.without_start`
        """
        # Arrange
        (line,) = text_lines("Lorem")

        # Act
        result = without_start(line, 0)

        # Assert
        assert result == line
