"""Unit tests for :mod:`songsheets.importers.classify` (spec sections 4.1 and 12.3)."""

import pytest

from songsheets.docx_io import Line as DocxLine
from songsheets.docx_io import Run
from songsheets.importers.classify import (
    Role,
    classify,
    has_chord_lines,
    is_house_chart,
    verse_number,
)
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

    def test_a_line_of_bars_alone_is_not_a_chord_line(self) -> None:
        """When a loose line holds bar lines and no chord, it should not be a chord line.

        Function under test: :func:`songsheets.importers.classify.classify`
        """
        # Arrange
        (line,) = text_lines("| | |")

        # Act
        found = classify(line, house=False)

        # Assert
        assert found is Role.LYRIC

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

    def test_a_lyrics_sheet_is_not_a_house_chart(self) -> None:
        """When a file holds only words, it should not be a house chart.

        Function under test: :func:`songsheets.importers.classify.is_house_chart`
        """
        # Arrange
        lines = word_lines(chart(title("Lorem"), authors("Ipsum"), spacer(), lyric("Dolor")))

        # Act & Assert
        assert not is_house_chart(lines)

    def test_the_first_line_is_not_looked_at(self) -> None:
        """When only the first line looks like a bold chord line, the file is not a house chart.

        Function under test: :func:`songsheets.importers.classify.is_house_chart`
        """
        # Arrange
        lines = word_lines(chart(chord_line("Am"), lyric("Lorem ipsum")))

        # Act & Assert
        assert not is_house_chart(lines)

    def test_a_bold_line_under_a_chord_line_is_not_a_lyric(self) -> None:
        """When the line under a bold chord line is bold too, the file is not a house chart.

        Function under test: :func:`songsheets.importers.classify.is_house_chart`
        """
        # Arrange
        lines = word_lines(chart(title("Lorem"), chord_line("G C"), label("Verse 1")))

        # Act & Assert
        assert not is_house_chart(lines)

    def test_a_chord_that_runs_into_italic_text_is_still_a_chord(self) -> None:
        """When a bold chord is followed at once by italic text, it should still be a chord.

        Function under test: :func:`songsheets.importers.classify.is_house_chart`
        """
        # Arrange
        above = DocxLine(
            runs=(Run("G", 12, bold=True), Run("lorem", 11, bold=True, italic=True)),
            break_size=12,
            break_bold=True,
        )
        lines = word_lines(chart(title("Lorem"), above, lyric("Lorem ipsum")))

        # Act & Assert
        assert is_house_chart(lines)


class TestHasChordLines:
    """Tests of :func:`songsheets.importers.classify.has_chord_lines`."""

    def test_a_line_of_chords_is_a_chord_line(self) -> None:
        """When a regular line holds chords, has_chord_lines should find it by content.

        Function under test: :func:`songsheets.importers.classify.has_chord_lines`
        """
        # Arrange
        plain = DocxLine(runs=(Run("G     C", 12),), break_size=12)
        lines = word_lines(chart(title("Lorem"), plain, lyric("Lorem ipsum")))

        # Act & Assert
        assert has_chord_lines(lines, house=False)

    def test_a_lyrics_sheet_has_no_chord_lines(self) -> None:
        """When a file holds only words, it should have no chord lines.

        Function under test: :func:`songsheets.importers.classify.has_chord_lines`
        """
        # Arrange
        lines = word_lines(chart(title("Lorem"), authors("Ipsum"), spacer(), lyric("Dolor")))

        # Act & Assert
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


class TestChordLinesWithDots:
    """Tests of :func:`songsheets.importers.classify.classify` on chord lines with dots."""

    @pytest.mark.parametrize("dots", ["...", chr(0x2026)])
    def test_a_bold_chord_line_ending_in_dots_is_a_chord_line_on_a_house_chart(
        self, dots: str
    ) -> None:
        """When a bold chord line ends in dots, classify should read it as chords.

        Function under test: :func:`songsheets.importers.classify.classify`
        """
        # Arrange & Act
        found = roles(chord_line(f"G    C{dots}"), lyric("Lorem ipsum"))

        # Assert
        assert found == [Role.CHORDS, Role.LYRIC]

    def test_a_plain_chord_line_ending_in_dots_is_a_chord_line_on_a_loose_chart(self) -> None:
        """When a plain chord line ends in ..., classify should read it as chords.

        Function under test: :func:`songsheets.importers.classify.classify`
        """
        # Arrange
        lines = text_lines("G    C...\nLorem ipsum")

        # Act
        found = [classify(line, house=False) for line in lines]

        # Assert
        assert found == [Role.CHORDS, Role.LYRIC]


class TestVerseNumber:
    """Tests of :func:`songsheets.importers.classify.verse_number`."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("3. Lorem ipsum", (3, 3)),
            ("10. Lorem", (10, 4)),
            ("2.   Lorem", (2, 5)),
            ("  3. Lorem", (3, 5)),
        ],
    )
    def test_when_a_line_starts_with_a_number_and_words_should_give_the_number_and_the_length(
        self, text: str, expected: tuple[int, int]
    ) -> None:
        """When a line is a number, a period and words, verse_number should say how much to cut.

        Function under test: :func:`songsheets.importers.classify.verse_number`
        """
        # Arrange
        (line,) = text_lines(text)

        # Act & Assert
        assert verse_number(line) == expected

    @pytest.mark.parametrize(
        "text",
        ["1. CCLI Song # 0000000", "Lorem ipsum", "3.", "3 Lorem", "3.Lorem", "1. 2. 3.", ""],
    )
    def test_when_a_line_is_not_a_numbered_line_of_words_should_give_none(self, text: str) -> None:
        """When a line is a CCLI line, words or only a number, verse_number should say none.

        Function under test: :func:`songsheets.importers.classify.verse_number`
        """
        # Arrange
        (line,) = text_lines(text)

        # Act & Assert
        assert verse_number(line) is None
