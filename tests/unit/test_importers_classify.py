"""Unit tests for :mod:`songsheets.importers.classify` (spec sections 4.1 and 12.3)."""

import pytest

from songsheets.docx_io import Line as DocxLine
from songsheets.docx_io import Run
from songsheets.importers.classify import Role, classify, has_chord_lines, is_house_chart
from songsheets.importers.lines import text_lines, word_lines
from tests.chart_helpers import (
    authors,
    ccli,
    chart,
    chord_line,
    chords,
    label,
    lyric,
    note,
    spacer,
    title,
)


def roles(*lines: DocxLine, house: bool = True) -> list[Role]:
    """Return the role of each line of a chart built from ``lines``."""
    return [classify(line, house=house) for line in word_lines(chart(*lines))]


class TestClassify:
    """Tests of :func:`songsheets.importers.classify.classify`."""

    def test_house_lines_are_read_by_their_formatting(self) -> None:
        """When a house chart's lines are classified, each should get its role by formatting.

        Function under test: :func:`songsheets.importers.classify.classify`
        """
        # Arrange & Act
        found = roles(
            spacer(),
            label("Verse 1", "lorem solum"),
            label("Turn"),
            chords("Lorem ipsum", {0: "G", 6: "C"}),
            lyric("Lorem ipsum"),
            chord_line("G   C | D"),
            note("intro:", "lorem", "G C D"),
            ccli(),
        )

        # Assert
        assert found == [
            Role.BLANK,
            Role.LABEL,
            Role.LABEL,
            Role.CHORDS,
            Role.LYRIC,
            Role.CHORDS,
            Role.NOTE,
            Role.CCLI,
        ]

    def test_a_reading_heading_is_not_a_chord_line(self) -> None:
        """When a bold label is followed by regular text, neither should be a chord line.

        Function under test: :func:`songsheets.importers.classify.classify`
        """
        # Arrange & Act
        found = roles(label("Reading"), lyric("Lorem ipsum dolor sit amet"))

        # Assert
        assert found == [Role.LABEL, Role.LYRIC]

    def test_a_bold_line_that_starts_like_a_chord_but_holds_words_is_a_label(self) -> None:
        """When a bold line starts with a chord-like word but holds words, it should be a label.

        Function under test: :func:`songsheets.importers.classify.classify`
        """
        # Arrange & Act
        found = roles(label("A lorem ipsum"), label("G C"))

        # Assert
        assert found == [Role.LABEL, Role.CHORDS]

    def test_loose_lines_are_read_by_their_content(self) -> None:
        """When a text file's lines are classified, each should get its role by content.

        Function under test: :func:`songsheets.importers.classify.classify`
        """
        # Arrange
        lines = text_lines("Verse 1:\nG    C  | D  x2\nLorem ipsum\n\nCCLI Song # 0000000")

        # Act
        found = [classify(line, house=False) for line in lines]

        # Assert
        assert found == [Role.LABEL, Role.CHORDS, Role.LYRIC, Role.BLANK, Role.CCLI]


class TestIsHouseChart:
    """Tests of :func:`songsheets.importers.classify.is_house_chart`."""

    def test_a_bold_chord_line_over_a_regular_lyric_is_a_house_chart(self) -> None:
        """When a bold chord line sits over a regular lyric, the file should be a house chart.

        Function under test: :func:`songsheets.importers.classify.is_house_chart`
        """
        # Arrange
        lines = word_lines(chart(title("Lorem"), chords("Lorem", {0: "G"}), lyric("Lorem")))

        # Act & Assert
        assert is_house_chart(lines)

    def test_regular_chord_lines_are_not_a_house_chart(self) -> None:
        """When the chord lines are not bold, the file should not be a house chart.

        Function under test: :func:`songsheets.importers.classify.is_house_chart`
        """
        # Arrange
        plain = DocxLine(runs=(Run("G     C", 12),), break_size=12)
        lines = word_lines(chart(title("Lorem"), plain, lyric("Lorem ipsum")))

        # Act & Assert
        assert not is_house_chart(lines)
        assert has_chord_lines(lines, house=False)

    def test_a_lyrics_sheet_has_no_chord_lines(self) -> None:
        """When a file holds only words, it should have no chord lines either way.

        Function under test: :func:`songsheets.importers.classify.has_chord_lines`
        """
        # Arrange
        lines = word_lines(chart(title("Lorem"), authors("Ipsum"), spacer(), lyric("Dolor")))

        # Act & Assert
        assert not is_house_chart(lines)
        assert not has_chord_lines(lines, house=False)

    @pytest.mark.parametrize("house", [True, False])
    def test_the_title_is_never_a_chord_line(self, house: bool) -> None:
        """When the title looks like a chord, has_chord_lines should not count it.

        Function under test: :func:`songsheets.importers.classify.has_chord_lines`
        """
        # Arrange
        lines = word_lines(chart(title("Am"), spacer(), lyric("Lorem")))

        # Act & Assert
        assert not has_chord_lines(lines, house=house)
