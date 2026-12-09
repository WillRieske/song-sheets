"""Unit tests for :mod:`songsheets.importers.lines` (spec section 5, rule 8).

Widths are Arial's in millipoints: at 12 pt a space is 3336, a bold
``G`` 9336 and a superscript ``7`` 4337 (65% of 6672, rounded half up).
"""

import pytest

from songsheets.docx_io import Document, Line, PageSetup, Paragraph, Run
from songsheets.importers.lines import Style, other_fonts, text_lines, word_lines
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
