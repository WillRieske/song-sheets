"""Tests for keeping a reading heading to one line by abbreviating its book names."""

from __future__ import annotations

import pytest

from songsheets.compose.readings import section_lines
from songsheets.compose.references import abbreviated_once, fitted_heading, is_reading_heading
from songsheets.compose.text import line_of, run_width
from songsheets.docx_io import Line, Run
from songsheets.profile import PACKET
from songsheets.service.model import Reading, ServiceSection

SPARE = 1_000
"""The point a heading keeps free, in millipoints."""

LONG_NOTE = " Lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod tempor"


def heading(reference: str, note: str | None = None, *, translation: str = "LSB") -> Line:
    """Return a reading heading: the label ``Romans 8:``, the reference, the translation, a note."""
    runs = [
        Run("Romans 8:", 12, bold=True),
        Run(f" {reference} ", 12),
        Run(translation, 10),
    ]
    if note is not None:
        runs.append(Run(note, 12))
    return line_of(runs, 12)


def width_of(line: Line) -> int:
    """Return the width of ``line``'s runs together, in millipoints."""
    return sum(run_width(run) for run in line.runs)


def column_for(line: Line) -> int:
    """Return the column width that ``line`` fits exactly: its width plus the spare point."""
    return width_of(line) + SPARE


def reading_line(note: str | None = None, *, split: bool = False) -> Line:
    """Return the heading ``section_lines`` builds for a reading, optionally with a split label."""
    reading = Reading("Lorem 1:2", "ESV", text="x")
    section = ServiceSection(line=1, heading="Lorem", note=note, reading=reading)
    line = section_lines(section, ("Lorem ipsum.",), PACKET)[0]
    if split:
        label, *rest = line.runs
        half = len(label.text) // 2
        first, second = label.text[:half], label.text[half:]
        runs = (Run(first, label.size, bold=True), Run(second, label.size, bold=True), *rest)
        return Line(runs, line.break_size)
    return line


class TestAbbreviatedOnce:
    """Tests of :func:`songsheets.compose.references.abbreviated_once`."""

    @pytest.mark.parametrize(
        ("reference", "expected"),
        [
            (" 2 Corinthians 13:11-14 ", " 2 Cor. 13:11-14 "),
            ("Luke 2:20; 2 Corinthians 5:19", "Luke 2:20; 2 Cor. 5:19"),
            ("Romans 8:1; Psalm 1:1", "Rom. 8:1; Psalm 1:1"),
            ("Psalms 1:1", "Ps. 1:1"),
        ],
        ids=[
            "spaces at both ends",
            "the second book of two",
            "only the first book",
            "a name that starts with another",
        ],
    )
    def test_the_first_book_name_is_abbreviated(self, reference: str, expected: str) -> None:
        """When a reference has a book name to abbreviate, abbreviated_once should do one.

        Function under test: :func:`songsheets.compose.references.abbreviated_once`
        """
        # Arrange & Act
        found = abbreviated_once(reference)

        # Assert
        assert found == expected

    @pytest.mark.parametrize("reference", ["John 14:19", "Lorem 1:2"])
    def test_no_name_to_abbreviate_gives_none(self, reference: str) -> None:
        """When no book name can be abbreviated, abbreviated_once should return None.

        Function under test: :func:`songsheets.compose.references.abbreviated_once`
        """
        # Arrange & Act
        found = abbreviated_once(reference)

        # Assert
        assert found is None


class TestFittedHeading:
    """Tests of :func:`songsheets.compose.references.fitted_heading`."""

    def test_a_heading_exactly_at_the_limit_is_unchanged(self) -> None:
        """When a heading is as wide as its column allows, fitted_heading should leave it.

        Function under test: :func:`songsheets.compose.references.fitted_heading`
        """
        # Arrange
        line = heading("2 Corinthians 13:11-14")

        # Act
        fitted, notes = fitted_heading(line, 1, column_for(line))

        # Assert
        assert fitted == line
        assert notes == ()

    def test_a_heading_one_millipoint_over_is_abbreviated_with_a_note(self) -> None:
        """When a heading is a millipoint too wide, fitted_heading should abbreviate and say so.

        Function under test: :func:`songsheets.compose.references.fitted_heading`
        """
        # Arrange
        line = heading("2 Corinthians 13:11-14")

        # Act
        fitted, notes = fitted_heading(line, 1, column_for(line) - 1)

        # Assert
        assert fitted.runs[1].text == " 2 Cor. 13:11-14 "
        assert notes == ("reading heading abbreviated to fit its column: 2 Cor. 13:11-14",)

    def test_the_label_and_the_translation_are_untouched(self) -> None:
        """When a heading is abbreviated, fitted_heading should keep its label and translation.

        Function under test: :func:`songsheets.compose.references.fitted_heading`
        """
        # Arrange
        line = heading("2 Corinthians 13:11-14")

        # Act
        fitted, _ = fitted_heading(line, 1, column_for(line) - 1)

        # Assert
        assert fitted.runs[0] == line.runs[0]
        assert fitted.runs[2:] == line.runs[2:]

    def test_only_as_many_books_as_needed_are_abbreviated(self) -> None:
        """When one abbreviation is enough for two books, fitted_heading should do just that.

        Function under test: :func:`songsheets.compose.references.fitted_heading`
        """
        # Arrange
        line = heading("Romans 8:1; Psalm 1:1")
        once = heading("Rom. 8:1; Psalm 1:1")

        # Act
        fitted, notes = fitted_heading(line, 1, column_for(once))

        # Assert
        assert fitted == once
        assert notes == ("reading heading abbreviated to fit its column: Rom. 8:1; Psalm 1:1",)

    def test_a_short_note_that_makes_the_line_too_wide_is_kept_by_abbreviating(self) -> None:
        """When a short note only fits once the book is abbreviated, fitted_heading should do it.

        Function under test: :func:`songsheets.compose.references.fitted_heading`
        """
        # Arrange
        line = heading("2 Corinthians 13:11-14", " Lorem")
        abbreviated = heading("2 Cor. 13:11-14", " Lorem")

        # Act
        fitted, notes = fitted_heading(line, 1, column_for(abbreviated))

        # Assert
        assert fitted == abbreviated
        assert notes == ("reading heading abbreviated to fit its column: 2 Cor. 13:11-14",)

    def test_a_long_note_that_wraps_anyway_leaves_the_heading_alone(self) -> None:
        """When a note wraps even after abbreviating, fitted_heading should change nothing.

        Function under test: :func:`songsheets.compose.references.fitted_heading`
        """
        # Arrange
        line = heading("2 Corinthians 13:11-14", LONG_NOTE)
        column = column_for(heading("2 Corinthians 13:11-14"))

        # Act
        fitted, notes = fitted_heading(line, 1, column)

        # Assert
        assert fitted == line
        assert notes == ()

    def test_a_heading_before_a_long_note_is_abbreviated_only_until_it_fits(self) -> None:
        """When a long note wraps anyway, fitted_heading should stop once the heading fits.

        Function under test: :func:`songsheets.compose.references.fitted_heading`
        """
        # Arrange
        line = heading("Romans 8:1; Psalm 1:1", LONG_NOTE)
        column = column_for(heading("Rom. 8:1; Psalm 1:1"))

        # Act
        fitted, notes = fitted_heading(line, 1, column)

        # Assert
        assert fitted == heading("Rom. 8:1; Psalm 1:1", LONG_NOTE)
        assert notes == ("reading heading abbreviated to fit its column: Rom. 8:1; Psalm 1:1",)

    def test_a_heading_too_wide_even_abbreviated_says_so_twice(self) -> None:
        """When abbreviating cannot fit the heading, fitted_heading should add a layout note.

        Function under test: :func:`songsheets.compose.references.fitted_heading`
        """
        # Arrange
        line = heading("2 Corinthians 13:11-14")
        abbreviated = heading("2 Cor. 13:11-14")

        # Act
        fitted, notes = fitted_heading(line, 1, column_for(abbreviated) - 1)

        # Assert
        assert fitted == abbreviated
        assert notes == (
            "reading heading abbreviated to fit its column: 2 Cor. 13:11-14",
            "reading heading wider than its column: 2 Cor. 13:11-14; check the layout",
        )

    def test_a_heading_with_no_name_to_abbreviate_gets_the_layout_note_alone(self) -> None:
        """When nothing can be abbreviated, fitted_heading should only ask for a layout check.

        Function under test: :func:`songsheets.compose.references.fitted_heading`
        """
        # Arrange
        line = heading("Lorem 1:2")

        # Act
        fitted, notes = fitted_heading(line, 1, column_for(line) - 1)

        # Assert
        assert fitted == line
        assert notes == ("reading heading wider than its column: Lorem 1:2; check the layout",)

    def test_a_character_with_no_width_leaves_the_heading_alone(self) -> None:
        """When a character has no known width, fitted_heading should change nothing.

        Function under test: :func:`songsheets.compose.references.fitted_heading`
        """
        # Arrange
        line = heading("2 Corinthians 13:11-14 \u4e2d")

        # Act
        fitted, notes = fitted_heading(line, 1, 1_000)

        # Assert
        assert fitted == line
        assert notes == ()


class TestIsReadingHeading:
    """Tests of :func:`songsheets.compose.references.is_reading_heading`."""

    @pytest.mark.parametrize(
        "line",
        [
            reading_line(),
            reading_line("Dolor sit"),
            reading_line(split=True),
        ],
        ids=["no note", "a note", "a label split over two runs"],
    )
    def test_a_reading_heading_is_told_by_its_look(self, line: Line) -> None:
        """When a line is a reading heading, is_reading_heading should return True.

        Function under test: :func:`songsheets.compose.references.is_reading_heading`
        """
        # Arrange & Act
        found = is_reading_heading(line)

        # Assert
        assert found is True

    @pytest.mark.parametrize(
        "line",
        [
            line_of(
                [Run("Lorem:", 12, bold=True), Run(" ipsum", 12)],
                12,
            ),
            line_of([Run("Lorem Ipsum", 14, bold=True)], 14),
            line_of([Run("G  D", 12, bold=True)], 12),
            line_of([Run("Lorem:", 12, bold=True), Run(" Lorem 1:2", 12)], 12),
            line_of(
                [Run("Lorem:", 12, bold=True), Run(" Lorem 1:2 ", 12), Run("lorem", 10)],
                12,
            ),
            line_of(
                [
                    Run("Lorem:", 12, bold=True),
                    Run(" Lorem 1:2 ", 12, italic=True),
                    Run("ESV", 10),
                ],
                12,
            ),
        ],
        ids=[
            "only a note",
            "a title",
            "a chord line",
            "fewer than three runs",
            "not capitals",
            "an italic middle",
        ],
    )
    def test_any_other_line_is_not_a_reading_heading(self, line: Line) -> None:
        """When a line is not a reading heading, is_reading_heading should return False.

        Function under test: :func:`songsheets.compose.references.is_reading_heading`
        """
        # Arrange & Act
        found = is_reading_heading(line)

        # Assert
        assert found is False
