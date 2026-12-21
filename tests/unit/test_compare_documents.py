"""Tests for telling whether an existing file is the document about to be written."""

from __future__ import annotations

import io
import zipfile
from collections.abc import Callable
from dataclasses import replace
from datetime import date

import pytest

from songsheets.compare import (
    CompareError,
    document_difference,
    format_difference,
    refuse_footer,
)
from songsheets.compose.combined import SectionPart, combined_chords, combined_lyrics
from songsheets.docx_io import (
    Document,
    Footer,
    Line,
    PageSetup,
    Paragraph,
    Run,
    from_bytes,
    to_bytes,
)
from songsheets.service.model import Reading, ServiceSection
from tests.unit.test_compose_combined_chords import PARTS as CHORD_PARTS
from tests.unit.test_compose_combined_lyrics import PARTS as LYRIC_PARTS

pytestmark = pytest.mark.usefixtures("lorem_license")

DAY = date(2026, 1, 4)
NUMBERED = SectionPart(
    ServiceSection(line=1, heading="CTW", reading=Reading("Lorem 1:2", "ESV", text="x")),
    ("1 Lorem ipsum.", "All: 2 Dolor sit."),
)
"""A reading whose text starts with verse numbers, which a file holds as superscripts."""
REAL_FILES: dict[str, Callable[[], Document]] = {
    "chords": lambda: combined_chords(DAY, CHORD_PARTS).document,
    "lyrics": lambda: combined_lyrics(DAY, LYRIC_PARTS).document,
    "chords with verse numbers": lambda: combined_chords(DAY, (NUMBERED, *CHORD_PARTS)).document,
    "lyrics with verse numbers": lambda: combined_lyrics(DAY, (NUMBERED, *LYRIC_PARTS)).document,
}
"""Builders of real combined files: column breaks, spacers, superscripts, a 6 pt footer."""


def document(*texts: str, bold: bool = False, license_number: str = "00000") -> Document:
    """Return a one-paragraph document of ``texts`` with a license footer."""
    lines = tuple(Line((Run(text, 12, bold=bold),), 12) for text in texts)
    footer = Footer((Run(f"CCLI License # {license_number}", 6),), 12)
    return Document((Paragraph(lines, spacing_after=160),), PageSetup(), footer=footer)


class TestDocumentDifference:
    """Tests of :func:`songsheets.compare.document_difference`."""

    def test_a_file_written_from_the_same_document_is_the_same(self) -> None:
        """When the existing file was written from this document, the two should be the same.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        built = document("Lorem ipsum", "Dolor sit")
        existing = from_bytes(to_bytes(built))

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert difference.same
        assert difference.lines == ()

    def test_a_changed_line_is_listed(self) -> None:
        """When a line's words differ, document_difference should list that line.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        existing = document("Lorem ipsum", "Dolor sit amet")
        built = document("Lorem ipsum", "Dolor sit")

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert not difference.same
        assert difference.lines == ("  line 2 (Dolor sit): the line changed",)

    def test_a_line_only_the_existing_file_has_is_added_by_its_own_number(self) -> None:
        """When the existing file has an extra line, document_difference should call it added.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        existing = document("Lorem ipsum", "Dolor sit")
        built = document("Lorem ipsum")

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert difference.lines == ("  line 2 (Dolor sit): line added",)

    def test_a_line_only_the_build_has_is_removed_by_the_builds_number(self) -> None:
        """When the build has an extra line, document_difference should call it removed.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        existing = document("Lorem ipsum")
        built = document("Lorem ipsum", "Dolor sit")

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert difference.lines == ("  line 2 (Dolor sit): line removed",)

    def test_a_change_of_format_alone_is_said_in_words(self) -> None:
        """When only formatting differs, document_difference should say so, not call it the same.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        existing = document("Lorem ipsum", bold=True)
        built = document("Lorem ipsum")

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert not difference.same
        assert difference.lines == (
            "the words are the same; the formatting or the page setup differs",
        )

    def test_a_different_footer_is_a_difference_and_never_reads_as_the_same(self) -> None:
        """When only the footers differ, document_difference should name the footer alone.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        existing = document("Lorem ipsum", license_number="11111")
        built = document("Lorem ipsum")

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert not difference.same
        assert difference.lines == ("the page footer differs",)
        assert all("the same" not in line for line in difference.lines)

    def test_changed_words_and_a_different_footer_are_both_listed(self) -> None:
        """When the words and the footer differ, document_difference should list both.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        existing = document("Lorem ipsum", "Dolor sit amet", license_number="11111")
        built = document("Lorem ipsum", "Dolor sit")

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert len(difference.lines) == 2
        assert "Dolor" in difference.lines[0]
        assert difference.lines[1] == "the page footer differs"

    def test_a_missing_footer_is_a_difference(self) -> None:
        """When the existing file has no footer, document_difference should say so.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        built = document("Lorem ipsum")
        existing = replace(built, footer=None)

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert not difference.same
        assert difference.lines == ("the page footer differs",)

    def test_a_change_of_page_setup_alone_is_said_in_words(self) -> None:
        """When only the page setup differs, document_difference should say so, not call it same.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        built = document("Lorem ipsum")
        existing = replace(built, page=PageSetup(column_gap=200))

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert not difference.same
        assert difference.lines == (
            "the words are the same; the formatting or the page setup differs",
        )

    def test_a_change_of_spacing_between_words_alone_is_said_in_words(self) -> None:
        """When only white space in a line differs, document_difference should not say same.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        existing = document("Lorem  ipsum")
        built = document("Lorem ipsum")

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert not difference.same
        assert difference.lines == (
            "the words are the same; the formatting or the page setup differs",
        )

    def test_a_picture_left_behind_does_not_make_a_difference(self) -> None:
        """When a file holds something the model drops, document_difference should not see it.

        ``Document.left_behind`` is left out of equality, so a file with a picture added by
        hand reads as the same. The service command does not report such a file as untouched.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        built = document("Lorem ipsum")
        existing = replace(built, left_behind={"drawing": 1})

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert difference.same

    @pytest.mark.parametrize("name", list(REAL_FILES))
    def test_a_real_combined_file_read_back_is_the_same_as_its_build(self, name: str) -> None:
        """When a combined file is read back, document_difference should judge it the same.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        built = REAL_FILES[name]()
        existing = from_bytes(to_bytes(built))

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert difference.same
        assert difference.lines == ()

    def test_a_changed_chord_line_is_said_without_a_chords_not_compared_caution(self) -> None:
        """When a chord line of a combined chords file changes, the difference says only that.

        The chord line is the text there, so "any chords on it were not compared" would be
        untrue.

        Function under test: :func:`songsheets.compare.document_difference`
        """
        # Arrange
        built = document("Lorem ipsum", "G   C")
        existing = document("Lorem ipsum", "G   D")

        # Act
        difference = document_difference(existing, built)

        # Assert
        assert not difference.same
        assert difference.lines == ("  line 2 (G D): the line changed",)


class TestFromBytes:
    """Tests of :func:`songsheets.docx_io.from_bytes` on the files a service run writes."""

    @pytest.mark.parametrize("name", list(REAL_FILES))
    def test_a_real_combined_file_is_unchanged_by_a_write_and_a_read(self, name: str) -> None:
        """When a built combined file is written and read back, from_bytes should equal it.

        Function under test: :func:`songsheets.docx_io.from_bytes`
        """
        # Arrange
        built = REAL_FILES[name]()

        # Act
        existing = from_bytes(to_bytes(built))

        # Assert
        assert existing == built

    def test_a_page_header_added_by_hand_is_counted_as_left_behind(self) -> None:
        """When a file has a page header the model drops, it should show in ``left_behind``.

        ``left_behind`` is left out of equality, so the file still equals its build; the service
        command reads ``left_behind`` to avoid calling such a file untouched.

        Function under test: :func:`songsheets.docx_io.from_bytes`
        """
        # Arrange
        built = document("Lorem ipsum")
        source = zipfile.ZipFile(io.BytesIO(to_bytes(built)))
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as target:
            for item in source.infolist():
                data = source.read(item.filename).decode("utf-8")
                if item.filename == "word/document.xml":
                    data = data.replace(
                        "<w:sectPr>",
                        '<w:sectPr><w:headerReference w:type="default" r:id="rIdHeader"/>',
                        1,
                    )
                elif item.filename == "word/_rels/document.xml.rels":
                    data = data.replace(
                        "</Relationships>",
                        '<Relationship Id="rIdHeader" Type="header" Target="header1.xml"/>'
                        "</Relationships>",
                    )
                target.writestr(item.filename, data)
            target.writestr("word/header1.xml", "<w:hdr/>")

        # Act
        existing = from_bytes(buffer.getvalue())

        # Assert
        assert existing.left_behind == {"headers": 1}
        assert existing == built


TITLE = Line((Run("Lorem Ipsum", 14, bold=True),), 14, break_bold=True)
"""A bold 14 pt title line."""

BLANK = Line((Run("", 7),), 7)
"""A blank line, 7 pt."""

VERSE = Line((Run("Lorem ipsum dolor", 12),), 12)
"""A regular 12 pt line of lyric."""


def lines_document(*lines: Line, page: PageSetup | None = None) -> Document:
    """Return a one-paragraph document holding ``lines``."""
    return Document((Paragraph(lines),), page or PageSetup())


class TestFormatDifference:
    """Tests of :func:`songsheets.compare.format_difference`."""

    def test_equal_documents_have_no_difference(self) -> None:
        """When two documents are equal, format_difference should find nothing.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        document = lines_document(TITLE, BLANK, VERSE)

        # Act & Assert
        assert format_difference(document, document) == ()

    @pytest.mark.parametrize(
        ("changed", "expected"),
        [
            (
                Line((Run("Lorem ipsum dolor", 12, bold=True),), 12),
                "line 3: bold 12 pt, break regular 12 pt in your file, "
                "regular 12 pt, break regular 12 pt in this build",
            ),
            (
                Line((Run("Lorem ipsum dolor", 12, italic=True),), 12),
                "line 3: italic 12 pt, break regular 12 pt in your file, "
                "regular 12 pt, break regular 12 pt in this build",
            ),
            (
                Line((Run("Lorem ipsum dolor", 14),), 12),
                "line 3: regular 14 pt, break regular 12 pt in your file, "
                "regular 12 pt, break regular 12 pt in this build",
            ),
            (
                Line((Run("Lorem ipsum dolor", 12, font="Segoe UI Symbol"),), 12),
                "line 3: regular 12 pt in Segoe UI Symbol, break regular 12 pt in your file, "
                "regular 12 pt, break regular 12 pt in this build",
            ),
            (
                Line((Run("Lorem ipsum dolor", 12),), 7),
                "line 3: regular 12 pt, break regular 7 pt in your file, "
                "regular 12 pt, break regular 12 pt in this build",
            ),
            (
                Line((Run("Lorem ipsum dolor", 12),), 12, break_bold=True),
                "line 3: regular 12 pt, break bold 12 pt in your file, "
                "regular 12 pt, break regular 12 pt in this build",
            ),
            (
                Line((Run("Lorem ipsum dolor", 12),), 12, break_italic=True),
                "line 3: regular 12 pt, break italic 12 pt in your file, "
                "regular 12 pt, break regular 12 pt in this build",
            ),
            (
                Line((Run("Lorem ipsum dolor", 12, superscript=True),), 12),
                "line 3: superscript 12 pt, break regular 12 pt in your file, "
                "regular 12 pt, break regular 12 pt in this build",
            ),
            (
                Line((Run("Lorem ", 12, bold=True), Run("ipsum dolor", 12)), 12),
                "line 3: bold 12 pt, regular 12 pt, break regular 12 pt in your file, "
                "regular 12 pt, break regular 12 pt in this build",
            ),
        ],
        ids=[
            "bold",
            "italic",
            "size",
            "font",
            "break size",
            "break bold",
            "break italic",
            "superscript",
            "two formats",
        ],
    )
    def test_a_changed_line_is_named(self, changed: Line, expected: str) -> None:
        """When one line is set differently, format_difference should name it and both formats.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        existing = lines_document(TITLE, BLANK, changed)
        built = lines_document(TITLE, BLANK, VERSE)

        # Act & Assert
        assert format_difference(existing, built) == (expected,)

    def test_a_blank_line_is_described_by_its_break(self) -> None:
        """When a spacer's break differs, format_difference should call it a blank line.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        existing = lines_document(TITLE, Line((Run("", 6),), 6), VERSE)
        built = lines_document(TITLE, BLANK, VERSE)

        # Act & Assert
        assert format_difference(existing, built) == (
            "line 2: blank line (6 pt) in your file, blank line (7 pt) in this build",
        )

    def test_a_blank_line_that_differs_only_in_bold_says_so(self) -> None:
        """When a spacer's break is bold, format_difference should say so, not repeat itself.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        existing = lines_document(TITLE, Line((Run("", 7),), 7, break_bold=True), VERSE)
        built = lines_document(TITLE, BLANK, VERSE)

        # Act & Assert
        assert format_difference(existing, built) == (
            "line 2: blank line (bold 7 pt) in your file, blank line (7 pt) in this build",
        )

    def test_a_blank_line_that_differs_only_in_italic_says_so(self) -> None:
        """When a spacer's break is italic, format_difference should say so, not repeat itself.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        existing = lines_document(TITLE, Line((Run("", 7),), 7, break_italic=True), VERSE)
        built = lines_document(TITLE, BLANK, VERSE)

        # Act & Assert
        assert format_difference(existing, built) == (
            "line 2: blank line (italic 7 pt) in your file, blank line (7 pt) in this build",
        )

    def test_lines_split_differently_are_said_once(self) -> None:
        """When the two have different numbers of lines, format_difference should say so once.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        existing = lines_document(TITLE, BLANK, BLANK, VERSE)
        built = lines_document(TITLE, BLANK, VERSE)

        # Act & Assert
        assert format_difference(existing, built) == (
            "the lines are split differently (4 lines in your file, 3 in this build)",
        )

    def test_runs_split_differently_and_spaces_of_another_size_are_no_difference(self) -> None:
        """When only run splits or space sizes differ, format_difference should find nothing.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        existing = lines_document(
            Line((Run("G", 12, bold=True), Run("   ", 8, bold=True), Run("C", 12, bold=True)), 12),
            Line((Run("Lorem ", 12), Run("ipsum", 12)), 12),
        )
        built = lines_document(
            Line((Run("G", 12, bold=True), Run("  ", 12, bold=True), Run("C", 12, bold=True)), 12),
            Line((Run("Lorem ipsum", 12),), 12),
        )

        # Act & Assert
        assert format_difference(existing, built) == ()

    @pytest.mark.parametrize(
        "spaced",
        [Paragraph((TITLE,), spacing_after=160), Paragraph((TITLE,), line_spacing=276)],
        ids=["spacing after", "line spacing"],
    )
    def test_paragraph_spacing_and_column_breaks(self, spaced: Paragraph) -> None:
        """When a paragraph's spacing or column break differs, format_difference should name it.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        built = Document(
            (Paragraph((TITLE,)), Paragraph((VERSE,), column_break_before=True)), PageSetup()
        )
        existing = Document((spaced, Paragraph((VERSE,))), PageSetup())

        # Act & Assert
        assert format_difference(existing, built) == (
            "paragraph 1: the spacing differs",
            "paragraph 2: a column break differs",
        )

    def test_paragraphs_split_differently_are_said_once(self) -> None:
        """When the paragraphs are split differently, format_difference should say so once.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        existing = Document((Paragraph((TITLE,)), Paragraph((VERSE,))), PageSetup())
        built = Document((Paragraph((TITLE, VERSE)),), PageSetup())

        # Act & Assert
        assert format_difference(existing, built) == ("the paragraphs are split differently",)

    @pytest.mark.parametrize(
        "page",
        [PageSetup(margin_top=720), PageSetup(columns=1)],
        ids=["margin", "columns"],
    )
    def test_page_setup_and_footer(self, page: PageSetup) -> None:
        """When any page setup field or the footer differs, format_difference should say each once.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        built = lines_document(TITLE)
        existing = replace(
            lines_document(TITLE, page=page),
            footer=Footer(center=(Run("Lorem", 8),), page_number_size=None),
        )

        # Act & Assert
        assert format_difference(existing, built) == (
            "the page setup differs",
            "the page footer differs",
        )

    def test_a_footer_page_number_size_alone_is_a_difference(self) -> None:
        """When only the footer's page number size differs, format_difference should say so.

        Function under test: :func:`songsheets.compare.format_difference`
        """
        # Arrange
        built = replace(
            lines_document(TITLE), footer=Footer(center=(Run("Lorem", 8),), page_number_size=8)
        )
        existing = replace(
            lines_document(TITLE), footer=Footer(center=(Run("Lorem", 8),), page_number_size=None)
        )

        # Act & Assert
        assert format_difference(existing, built) == ("the page footer differs",)


class TestRefuseFooter:
    """Tests of :func:`songsheets.compare.refuse_footer`."""

    def test_a_footer_is_refused_by_name(self) -> None:
        """When a document has a page footer, refuse_footer should refuse it, naming the file.

        Function under test: :func:`songsheets.compare.refuse_footer`
        """
        # Arrange
        document = replace(
            lines_document(TITLE), footer=Footer(center=(Run("Lorem", 8),), page_number_size=None)
        )

        # Act & Assert
        with pytest.raises(CompareError, match=r"^Lorem\.docx: a file with a page footer"):
            refuse_footer(document, "Lorem.docx")

    def test_no_footer_is_accepted(self) -> None:
        """When a document has no page footer, refuse_footer should accept it.

        Function under test: :func:`songsheets.compare.refuse_footer`
        """
        # Arrange, Act & Assert
        refuse_footer(lines_document(TITLE), "Lorem.docx")
