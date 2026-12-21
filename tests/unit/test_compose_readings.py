"""Tests for service sections and reading text in a combined file."""

from __future__ import annotations

from dataclasses import replace

import pytest

from songsheets.compose.model import ComposeError
from songsheets.compose.readings import (
    has_part_for_all,
    lyrics_heading,
    section_lines,
    text_lines,
)
from songsheets.docx_io import Line
from songsheets.profile import PACKET, PACKET_LARGE_PRINT, PACKET_LYRICS
from songsheets.service.model import Reading, ServiceSection


def formats(line: Line) -> list[tuple[str, float, bool, bool]]:
    """Return each run of ``line`` as its text, size, bold and superscript."""
    return [(run.text, run.size, run.bold, run.superscript) for run in line.runs]


READING = Reading("Lorem 9:2, 6", "ESV", text="lorem")


class TestTextLines:
    """Tests of :func:`songsheets.compose.readings.text_lines`."""

    def test_each_paragraph_is_a_regular_line(self) -> None:
        """When a reading has two paragraphs, text_lines should print each on a line of its own.

        Function under test: :func:`songsheets.compose.readings.text_lines`
        """
        # Arrange & Act
        lines = text_lines(["Lorem ipsum.", "Dolor sit."], PACKET)

        # Assert
        assert [formats(line) for line in lines] == [
            [("Lorem ipsum.", 12, False, False)],
            [("Dolor sit.", 12, False, False)],
        ]

    def test_a_line_everyone_reads_has_a_bold_label_and_regular_text(self) -> None:
        """When a paragraph starts with All:, text_lines should bold the label only.

        Function under test: :func:`songsheets.compose.readings.text_lines`
        """
        # Arrange & Act
        (line,) = text_lines(["All:  Dolor sit amet."], PACKET)

        # Assert
        assert formats(line) == [("All: ", 12, True, False), ("Dolor sit amet.", 12, False, False)]

    def test_a_leading_verse_number_is_superscript(self) -> None:
        """When a paragraph starts with a verse number, text_lines should raise the number.

        Function under test: :func:`songsheets.compose.readings.text_lines`
        """
        # Arrange & Act
        (line,) = text_lines(["12 Lorem ipsum."], PACKET)

        # Assert
        assert formats(line) == [("12", 12, False, True), (" Lorem ipsum.", 12, False, False)]

    def test_a_number_that_is_the_whole_paragraph_stays_as_it_is(self) -> None:
        """When a paragraph is only a number, text_lines should print it in regular type.

        Function under test: :func:`songsheets.compose.readings.text_lines`
        """
        # Arrange & Act
        (line,) = text_lines(["12"], PACKET)

        # Assert
        assert formats(line) == [("12", 12, False, False)]

    def test_a_verse_number_after_the_label_is_superscript(self) -> None:
        """When a paragraph is All: and a verse number, text_lines should raise the number.

        Function under test: :func:`songsheets.compose.readings.text_lines`
        """
        # Arrange & Act
        (line,) = text_lines(["All: 3 Lorem ipsum."], PACKET)

        # Assert
        assert formats(line) == [
            ("All: ", 12, True, False),
            ("3", 12, False, True),
            (" Lorem ipsum.", 12, False, False),
        ]

    @pytest.mark.parametrize("label", ["ALL:", "all:", "aLl:"])
    def test_the_label_is_written_as_all_whatever_its_capitals(self, label: str) -> None:
        """When the label has other capitals, text_lines should print it as All: in bold.

        Function under test: :func:`songsheets.compose.readings.text_lines`
        """
        # Arrange & Act
        (line,) = text_lines([f"{label} Dolor sit."], PACKET)

        # Assert
        assert formats(line) == [("All: ", 12, True, False), ("Dolor sit.", 12, False, False)]

    def test_a_paragraph_that_is_only_the_label_is_the_bold_label(self) -> None:
        """When a paragraph is only All:, text_lines should print the bold label and nothing else.

        Function under test: :func:`songsheets.compose.readings.text_lines`
        """
        # Arrange & Act
        (line,) = text_lines(["All:"], PACKET)

        # Assert
        assert formats(line) == [("All: ", 12, True, False)]

    @pytest.mark.parametrize(
        ("paragraph", "printed"),
        [("  Lorem ipsum.  ", "Lorem ipsum."), ("Lorem\x0b", "Lorem"), ("", "")],
        ids=["spaces", "trailing vertical tab", "empty"],
    )
    def test_a_paragraph_is_trimmed_before_it_is_printed(
        self, paragraph: str, printed: str
    ) -> None:
        """When a paragraph has white space around it, text_lines should print it trimmed.

        A trailing vertical tab is white space, so it is trimmed away and not refused.

        Function under test: :func:`songsheets.compose.readings.text_lines`
        """
        # Arrange & Act
        (line,) = text_lines([paragraph], PACKET)

        # Assert
        assert "".join(run.text for run in line.runs) == printed

    def test_text_a_word_file_cannot_hold_is_refused(self) -> None:
        """When a paragraph holds a vertical tab, text_lines should raise ComposeError.

        Function under test: :func:`songsheets.compose.readings.text_lines`
        """
        # Arrange
        paragraphs = ["Lorem\x0bipsum."]

        # Act & Assert
        with pytest.raises(ComposeError, match="a reading's text"):
            text_lines(paragraphs, PACKET)


class TestSectionLines:
    """Tests of :func:`songsheets.compose.readings.section_lines`."""

    def test_a_section_with_no_reading_is_a_bold_heading(self) -> None:
        """When a section has no reading, section_lines should print its heading in bold.

        Function under test: :func:`songsheets.compose.readings.section_lines`
        """
        # Arrange
        section = ServiceSection(line=3, heading="Prayer Time")

        # Act
        lines = section_lines(section, [], PACKET)

        # Assert
        assert [formats(line) for line in lines] == [[("Prayer Time", 12, True, False)]]

    def test_a_note_follows_the_heading_in_regular_type(self) -> None:
        """When a section has a note, section_lines should print it after a colon, not bold.

        Function under test: :func:`songsheets.compose.readings.section_lines`
        """
        # Arrange
        section = ServiceSection(line=3, heading="Sermon", note="Lorem Ipsum, Dolor 3")

        # Act
        (line,) = section_lines(section, [], PACKET)

        # Assert
        assert formats(line) == [
            ("Sermon:", 12, True, False),
            (" Lorem Ipsum, Dolor 3", 12, False, False),
        ]

    def test_a_reading_prints_its_heading_then_its_text(self) -> None:
        """When a section has a reading, section_lines should print a reading heading and text.

        Function under test: :func:`songsheets.compose.readings.section_lines`
        """
        # Arrange
        section = ServiceSection(line=3, heading="CTW", reading=READING)

        # Act
        lines = section_lines(section, ["Lorem ipsum.", "All: Dolor sit."], PACKET)

        # Assert
        assert formats(lines[0]) == [
            ("CTW:", 12, True, False),
            (" Lorem 9:2, 6 ", 12, False, False),
            ("ESV", 10, False, False),
        ]
        assert [run.text for run in lines[2].runs] == ["All: ", "Dolor sit."]
        assert len(lines) == 3

    def test_a_bare_reading_with_a_part_for_everyone_is_a_responsive_reading(self) -> None:
        """When a bare reading has an All: paragraph, section_lines should head it Responsive Reading.

        Function under test: :func:`songsheets.compose.readings.section_lines`
        """  # noqa: E501
        # Arrange
        section = ServiceSection(line=3, heading="Reading", reading=READING)

        # Act
        lines = section_lines(section, ["Lorem ipsum.", "all: Dolor sit."], PACKET)

        # Assert
        assert formats(lines[0])[0] == ("Responsive Reading:", 12, True, False)

    def test_an_item_line_headed_reading_is_a_bare_reading(self) -> None:
        """When an item line is headed Reading, section_lines should treat it as a bare reading.

        Function under test: :func:`songsheets.compose.readings.section_lines`
        """
        # Arrange: ``item Reading | reading ...`` gives the same section as a bare reading line
        section = ServiceSection(line=3, heading="Reading", reading=READING, lyrics_heading=True)

        # Act
        lines = section_lines(section, ["All: Dolor sit."], PACKET)

        # Assert
        assert formats(lines[0])[0] == ("Responsive Reading:", 12, True, False)

    def test_a_named_section_keeps_its_heading_whatever_its_reading(self) -> None:
        """When an item line names the section, section_lines should keep that heading.

        Function under test: :func:`songsheets.compose.readings.section_lines`
        """
        # Arrange
        section = ServiceSection(line=3, heading="Benediction", reading=READING)

        # Act
        lines = section_lines(section, ["All: Dolor sit."], PACKET)

        # Assert
        assert formats(lines[0])[0] == ("Benediction:", 12, True, False)

    def test_a_bare_reading_with_no_part_for_everyone_stays_a_reading(self) -> None:
        """When no paragraph of a bare reading starts with All:, section_lines should head it Reading.

        Function under test: :func:`songsheets.compose.readings.section_lines`
        """  # noqa: E501
        # Arrange
        section = ServiceSection(line=3, heading="Reading", reading=READING)

        # Act
        lines = section_lines(section, ["All of us, lorem.", "Dolor said to all: sit."], PACKET)

        # Assert
        assert formats(lines[0])[0] == ("Reading:", 12, True, False)

    def test_a_bare_reading_prints_the_reading_label(self) -> None:
        """When a bare reading line has the heading Reading, section_lines should print it.

        A bare ``reading`` line arrives with the heading ``Reading`` (``description.py`` sets
        it), so no special case is needed here.

        Function under test: :func:`songsheets.compose.readings.section_lines`
        """
        # Arrange
        section = ServiceSection(line=3, heading="Reading", reading=READING)

        # Act
        lines = section_lines(section, [], PACKET)

        # Assert
        assert formats(lines[0])[0] == ("Reading:", 12, True, False)

    def test_a_reading_with_a_note_prints_the_note_after_the_translation(self) -> None:
        """When a section has a reading and a note, section_lines should print both on one line.

        Function under test: :func:`songsheets.compose.readings.section_lines`
        """
        # Arrange
        section = ServiceSection(line=3, heading="CTW", reading=READING, note="Dolor sit")

        # Act
        lines = section_lines(section, [], PACKET)

        # Assert
        assert formats(lines[0]) == [
            ("CTW:", 12, True, False),
            (" Lorem 9:2, 6 ", 12, False, False),
            ("ESV", 10, False, False),
            (" Dolor sit", 12, False, False),
        ]
        assert len(lines) == 1

    @pytest.mark.parametrize(
        ("section", "where"),
        [
            (ServiceSection(line=3, heading="Lorem\x0bIpsum"), "a section heading"),
            (ServiceSection(line=3, heading="CTW", note="Lorem\x0bIpsum"), "a section's note"),
            (
                ServiceSection(
                    line=3, heading="CTW", reading=Reading("Lorem\x0b1", "ESV", text="x")
                ),
                "a reading's reference",
            ),
        ],
    )
    def test_text_a_word_file_cannot_hold_is_refused(
        self, section: ServiceSection, where: str
    ) -> None:
        """When a heading, note or reference holds a vertical tab, section_lines should refuse.

        Function under test: :func:`songsheets.compose.readings.section_lines`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match=where):
            section_lines(section, [], PACKET)

    def test_the_translation_is_set_at_the_sheets_translation_size(self) -> None:
        """When the sheet is large print, section_lines should keep the translation at 10 pt.

        The reference grows to the 14 pt body; the translation stays at the packet's 10 pt
        (rules document 2.6).

        Function under test: :func:`songsheets.compose.readings.section_lines`
        """
        # Arrange
        section = ServiceSection(line=1, heading="Reading", reading=READING)

        # Act
        (head,) = section_lines(section, [], PACKET_LARGE_PRINT)

        # Assert
        sizes = [(run.text.strip(), run.size) for run in head.runs]
        assert sizes[-1] == ("ESV", 10)
        assert all(size == 14 for text, size in sizes[:-1] if text)

    def test_a_sheet_with_no_translation_size_is_refused(self) -> None:
        """When the sheet has no translation size, section_lines should raise ComposeError.

        Function under test: :func:`songsheets.compose.readings.section_lines`
        """
        # Arrange
        section = ServiceSection(line=1, heading="Reading", reading=READING)
        sheet = replace(PACKET, translation_pt=None)

        # Act & Assert
        with pytest.raises(ComposeError, match="translation size"):
            section_lines(section, [], sheet)


class TestHasPartForAll:
    """Tests of :func:`songsheets.compose.readings.has_part_for_all`."""

    @pytest.mark.parametrize(
        "paragraphs",
        [
            ["Lorem ipsum.", "All: Dolor sit."],
            ["  all:Dolor sit."],
            ["ALL: Dolor."],
        ],
    )
    def test_a_paragraph_starting_with_the_label_is_a_part_for_all(
        self, paragraphs: list[str]
    ) -> None:
        """When a paragraph starts with All:, has_part_for_all should say the reading has a part.

        Function under test: :func:`songsheets.compose.readings.has_part_for_all`
        """
        assert has_part_for_all(paragraphs)

    @pytest.mark.parametrize(
        "paragraphs",
        [
            [],
            ["Lorem ipsum."],
            ["All of us, lorem."],
            ["Lorem said to all: ipsum."],
        ],
    )
    def test_no_paragraph_starting_with_the_label_is_no_part_for_all(
        self, paragraphs: list[str]
    ) -> None:
        """When no paragraph starts with All:, has_part_for_all should say the reading has none.

        Function under test: :func:`songsheets.compose.readings.has_part_for_all`
        """
        assert not has_part_for_all(paragraphs)


class TestLyricsHeading:
    """Tests of :func:`songsheets.compose.readings.lyrics_heading`."""

    def test_the_reference_is_bold_with_a_smaller_translation(self) -> None:
        """When a reading is printed in the lyrics file, lyrics_heading should bold both parts.

        Function under test: :func:`songsheets.compose.readings.lyrics_heading`
        """
        # Arrange & Act
        line = lyrics_heading(READING, PACKET_LYRICS)

        # Assert
        assert formats(line) == [("Lorem 9:2, 6 ", 14, True, False), ("ESV", 11, True, False)]

    def test_a_reference_a_word_file_cannot_hold_is_refused(self) -> None:
        """When the reference holds a vertical tab, lyrics_heading should raise ComposeError.

        Function under test: :func:`songsheets.compose.readings.lyrics_heading`
        """
        # Arrange
        reading = Reading("Lorem\x0b1", "ESV", text="x")

        # Act & Assert
        with pytest.raises(ComposeError, match="a reading's reference"):
            lyrics_heading(reading, PACKET_LYRICS)

    def test_the_translation_is_set_at_the_sheets_translation_size(self) -> None:
        """When the sheet names another translation size, lyrics_heading should use it.

        Function under test: :func:`songsheets.compose.readings.lyrics_heading`
        """
        # Arrange
        sheet = replace(PACKET_LYRICS, translation_pt=13.0)

        # Act
        line = lyrics_heading(READING, sheet)

        # Assert
        assert formats(line)[-1] == ("ESV", 13, True, False)

    def test_a_sheet_with_no_translation_size_is_refused(self) -> None:
        """When the sheet has no translation size, lyrics_heading should raise ComposeError.

        Function under test: :func:`songsheets.compose.readings.lyrics_heading`
        """
        # Arrange
        sheet = replace(PACKET_LYRICS, translation_pt=None)

        # Act & Assert
        with pytest.raises(ComposeError, match="translation size"):
            lyrics_heading(READING, sheet)
