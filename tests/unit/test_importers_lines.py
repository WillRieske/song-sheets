"""Unit tests for :mod:`songsheets.importers.lines` (spec section 5, rule 8).

Widths are Arial's in millipoints: at 12 pt a space is 3336, a bold
``G`` 9336 and a superscript ``7`` 4337 (65% of 6672, rounded half up).
"""

import pytest

from songsheets.docx_io import Document, Line, PageSetup, Paragraph, Run
from songsheets.importers.lines import Style, other_fonts, text_lines, word_lines
from songsheets.importers.result import SongImportError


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
            lines=(Line(runs=(Run("Ipsum", 12),), break_size=12),), column_break_before=True
        )
        doc = Document(paragraphs=(first, second), page=PageSetup())

        # Act
        lines = word_lines(doc)

        # Assert
        assert [line.number for line in lines] == [1, 2, 3]
        assert [line.column_break for line in lines] == [False, False, True]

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
