"""Tests for the combined chords file."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from songsheets.check import check_document, kind_from_name
from songsheets.compose.combined import (
    SectionPart,
    SongPart,
    chords_outline,
    combined_chords,
    license_footer,
    long_date,
)
from songsheets.compose.model import CHECK_THE_LAYOUT, ComposeError
from songsheets.compose.packet import packet_chart
from songsheets.docx_io import Document, Line, Paragraph, Run, from_bytes, to_bytes
from songsheets.profile import CCLI_LICENSE_ENV, CHART, PACKET, PACKET_LARGE_PRINT, SheetProfile
from songsheets.service.model import Reading, ServiceSection
from tests.compose_helpers import LICENSE, entry, song_of, text_of, texts

pytestmark = pytest.mark.usefixtures("lorem_license")

DAY = date(2026, 1, 4)


def chart(title: str) -> Document:
    """Return the packet chart of a one-verse Lorem song called ``title``."""
    source = (
        f"{{title: {title}}}",
        "{key: G}",
        "{start_of_verse: Verse 1}",
        "[G]Lorem ipsum",
        "{end_of_verse}",
    )
    return packet_chart(song_of(*source), ("G",)).document


def song(number: int, title: str) -> SongPart:
    """Return the service's song ``number``, called ``title``."""
    return SongPart(entry(number, title), chart(title))


PARTS = (
    SectionPart(
        ServiceSection(line=1, heading="CTW", reading=Reading("Lorem 1:2", "ESV", text="x")),
        ("Lorem ipsum.",),
    ),
    song(1, "Lorem"),
    SectionPart(ServiceSection(line=3, heading="Prayer Time")),
    song(2, "Ipsum"),
)


PACKET_PAGE = chart("Lorem").page
"""The page setup of a packet chart, for charts built by hand below."""


def two_paragraph_chart(first: str, second: str, *, first_break: bool = False) -> Document:
    """Return a chart of two one-line paragraphs, the second starting a column.

    ``first_break`` sets the column break before the first paragraph. This is the shape of a
    pasted key-change chart.
    """
    paragraphs = (
        Paragraph((Line((Run(first, 12.0),), 12.0),), column_break_before=first_break),
        Paragraph((Line((Run(second, 12.0),), 12.0),), column_break_before=True),
    )
    return Document(paragraphs, PACKET_PAGE)


def breaks_by_text(document: Document) -> dict[str, bool]:
    """Return each paragraph's column break, keyed by the text of its first line."""
    return {text_of(p.lines[0]): p.column_break_before for p in document.paragraphs}


class TestLongDate:
    """Tests of :func:`songsheets.compose.combined.long_date`."""

    def test_writes_the_month_out_with_no_leading_zero(self) -> None:
        """When given a date, long_date should write it as the rules document does.

        Function under test: :func:`songsheets.compose.combined.long_date`
        """
        # Arrange & Act
        text = long_date(DAY)

        # Assert
        assert text == "January 4, 2026"


class TestCombinedChords:
    """Tests of :func:`songsheets.compose.combined.combined_chords`."""

    @pytest.mark.parametrize("sheet", [PACKET, PACKET_LARGE_PRINT])
    def test_the_default_text_size_is_the_sheets_cue_size(self, sheet: SheetProfile) -> None:
        """When a sheet has a cue size, combined_chords should make it the default text size.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange
        cue_pt = sheet.cue_pt

        # Act
        built = combined_chords(DAY, PARTS, sheet)

        # Assert
        assert cue_pt is not None  # the fixture sheets have a cue size
        assert cue_pt != sheet.body_pt  # the sizes must differ, or the test proves nothing
        assert built.document.default_size == cue_pt

    def test_prints_the_date_then_every_part_in_order(self) -> None:
        """When a service has sections and songs, combined_chords should print them in order.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange & Act
        printed = texts(combined_chords(DAY, PARTS).document)

        # Assert
        wanted = [
            "January 4, 2026",
            "CTW: Lorem 1:2 ESV",
            "Lorem ipsum.",
            "Lorem",
            "Prayer Time",
            "Ipsum",
        ]
        assert [text for text in printed if text in wanted] == wanted

    def test_the_date_is_regular_twelve_point_type(self) -> None:
        """When the file is built, combined_chords should print the date in regular 12 pt.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange & Act
        first = combined_chords(DAY, PARTS).document.paragraphs[0]

        # Assert
        assert [(run.text, run.size, run.bold) for run in first.lines[0].runs] == [
            ("January 4, 2026", 12.0, False)
        ]

    def test_a_reading_heading_and_its_text_share_one_paragraph(self) -> None:
        """When a section has a reading, combined_chords should print it as one paragraph.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange & Act
        paragraphs = combined_chords(DAY, PARTS).document.paragraphs

        # Assert
        assert [text_of(line) for line in paragraphs[1].lines] == [
            "CTW: Lorem 1:2 ESV",
            "Lorem ipsum.",
        ]

    def test_a_first_song_directly_after_the_date_follows_it_on_the_page(self) -> None:
        """When no section comes first, combined_chords should print song 1 right after the date.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange & Act
        paragraphs = combined_chords(DAY, (song(1, "Lorem"),)).document.paragraphs

        # Assert
        assert text_of(paragraphs[0].lines[0]) == "January 4, 2026"
        assert text_of(paragraphs[1].lines[0]) == "Lorem"
        assert paragraphs[1].column_break_before is False

    def test_no_parts_leaves_only_the_date(self) -> None:
        """When a service has no parts, combined_chords should print the date alone.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange & Act
        paragraphs = combined_chords(DAY, ()).document.paragraphs

        # Assert
        assert [text_of(p.lines[0]) for p in paragraphs] == ["January 4, 2026"]

    def test_every_song_but_the_first_starts_a_column(self) -> None:
        """When a service has two songs, combined_chords should break a column before the second.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange & Act
        breaks = breaks_by_text(combined_chords(DAY, PARTS).document)

        # Assert
        assert breaks["Lorem"] is False
        assert breaks["Ipsum"] is True
        assert breaks["Prayer Time"] is False

    def test_a_later_paragraph_of_a_chart_keeps_its_own_column_break(self) -> None:
        """When a chart has two paragraphs, combined_chords should keep the second one's break.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange
        parts = (SongPart(entry(1, "Dolor"), two_paragraph_chart("Dolor one", "Dolor two")),)

        # Act
        breaks = breaks_by_text(combined_chords(DAY, parts).document)

        # Assert
        assert breaks["Dolor one"] is False
        assert breaks["Dolor two"] is True

    def test_a_charts_own_first_break_does_not_start_song_one_with_one(self) -> None:
        """When song 1's chart starts with a column break, combined_chords should drop that break.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange
        chart_with_break = two_paragraph_chart("Dolor one", "Dolor two", first_break=True)
        parts = (SongPart(entry(1, "Dolor"), chart_with_break), song(2, "Ipsum"))

        # Act
        breaks = breaks_by_text(combined_chords(DAY, parts).document)

        # Assert
        assert breaks["Dolor one"] is False
        assert breaks["Dolor two"] is True
        assert breaks["Ipsum"] is True

    def test_a_chart_after_the_first_always_starts_a_column(self) -> None:
        """When song 2's chart has no break of its own, combined_chords should start a column.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange
        dolor = SongPart(entry(2, "Dolor"), two_paragraph_chart("Dolor one", "Dolor two"))
        parts = (song(1, "Lorem"), dolor)

        # Act
        breaks = breaks_by_text(combined_chords(DAY, parts).document)

        # Assert
        assert breaks["Dolor one"] is True
        assert breaks["Dolor two"] is True

    def test_paragraphs_are_single_spaced_with_eight_points_after(self) -> None:
        """When the file is built, combined_chords should space every paragraph as rule 3A.2 says.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange & Act
        paragraphs = combined_chords(DAY, PARTS).document.paragraphs

        # Assert
        assert {(p.spacing_after, p.line_spacing) for p in paragraphs} == {(160, 240)}

    def test_the_footer_is_the_license_line_and_the_page_number(self) -> None:
        """When the file is built, combined_chords should give it the license footer.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange & Act
        footer = combined_chords(DAY, PARTS).document.footer

        # Assert
        assert footer is not None
        assert [(run.text, run.size) for run in footer.center] == [
            (f"CCLI License # {LICENSE}", 6.0)
        ]
        assert footer.page_number_size == 12.0

    def test_uses_the_packet_page(self) -> None:
        """When the file is built, combined_chords should use the packet's margins.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange & Act
        page = combined_chords(DAY, PARTS).document.page

        # Assert
        margins = (page.margin_top, page.margin_right, page.margin_bottom, page.margin_left)
        assert margins == (432, 720, 720, 432)

    def test_the_rule_checker_finds_nothing_wrong(self) -> None:
        """When the file is built, combined_chords should break no rule the checker knows.

        For a combined file, ``check_document`` runs only the page, footer, left-behind,
        fonts and paragraph-spacing checks, so this does not vouch for a chart's own layout.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange
        document = combined_chords(DAY, PARTS).document

        # Act
        findings = check_document(document, kind_from_name("1-4-26 chords.docx"))

        # Assert
        assert findings == []

    def test_the_built_file_survives_being_written_and_read_back(self) -> None:
        """When the file is built, combined_chords should give a document Word can hold exactly.

        The file keeps every paragraph, line and run through ``to_bytes`` and ``from_bytes``.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange
        document = combined_chords(DAY, PARTS).document

        # Act
        read_back = from_bytes(to_bytes(document))

        # Assert
        assert read_back == document

    def test_a_song_with_no_paragraphs_is_not_counted(self) -> None:
        """When a song's chart has no paragraphs, combined_chords should not count it as a song.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange
        empty = SongPart(entry(1, "Lorem"), Document((), PACKET_PAGE))
        parts = (empty, song(2, "Ipsum"))

        # Act
        paragraphs = combined_chords(DAY, parts).document.paragraphs

        # Assert
        assert [text_of(p.lines[0]) for p in paragraphs] == ["January 4, 2026", "Ipsum"]
        assert paragraphs[1].column_break_before is False

    def test_the_date_is_set_at_the_sheets_date_size(self) -> None:
        """When the sheet is large print, combined_chords should print the date at its size.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange & Act
        first = combined_chords(DAY, (), PACKET_LARGE_PRINT).document.paragraphs[0]

        # Assert
        assert [(run.text, run.size) for run in first.lines[0].runs] == [("January 4, 2026", 14.0)]

    def test_a_sheet_with_no_date_size_is_refused(self) -> None:
        """When the sheet has no date size, combined_chords should raise ComposeError.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange
        sheet = replace(PACKET, date_pt=None)

        # Act & Assert
        with pytest.raises(ComposeError, match="date size"):
            combined_chords(DAY, PARTS, sheet)

    def test_an_unset_license_number_is_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When the license variable is not set, combined_chords should raise ComposeError.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange
        monkeypatch.delenv(CCLI_LICENSE_ENV, raising=False)

        # Act & Assert
        with pytest.raises(ComposeError, match="CCLI license number is not set"):
            combined_chords(DAY, PARTS)


class TestLicenseFooter:
    """Tests of :func:`songsheets.compose.combined.license_footer`."""

    def test_a_sheet_with_no_footer_sizes_is_refused(self) -> None:
        """When the sheet has no footer sizes, license_footer should raise ComposeError.

        Function under test: :func:`songsheets.compose.combined.license_footer`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError, match="no footer sizes"):
            license_footer(CHART)

    @pytest.mark.parametrize(
        "sheet",
        [
            replace(PACKET, footer_license_pt=None),
            replace(PACKET, footer_page_number_pt=None),
        ],
        ids=["license", "page-number"],
    )
    def test_a_sheet_with_one_footer_size_missing_is_refused(self, sheet: SheetProfile) -> None:
        """When one of the two footer sizes is missing, license_footer should raise ComposeError.

        Function under test: :func:`songsheets.compose.combined.license_footer`
        """
        # Act & Assert
        with pytest.raises(ComposeError) as raised:
            license_footer(sheet)
        assert str(raised.value) == "the packet sheet has no footer sizes"


def reading_of(reference: str, translation: str) -> SectionPart:
    """Return a bare reading everyone reads a line of, so its heading is ``Responsive Reading``."""
    reading = Reading(reference, translation, text="x")
    section = ServiceSection(line=1, heading="Reading", reading=reading)
    return SectionPart(section, ("All: Lorem ipsum.",))


class TestChordsOutline:
    """Tests of :func:`songsheets.compose.combined.chords_outline`."""

    def test_a_heading_that_fits_stays_whole_with_no_note(self) -> None:
        """When a reading heading fits its column, chords_outline should leave it whole.

        Function under test: :func:`songsheets.compose.combined.chords_outline`
        """
        # Arrange
        part = reading_of("2 Corinthians 13:11-14", "LSB")

        # Act
        outline = chords_outline(DAY, (part,))

        # Assert
        heading = outline.blocks[1].paragraphs[0].lines[0]
        assert text_of(heading) == "Responsive Reading: 2 Corinthians 13:11-14 LSB"
        assert outline.notes == ()

    def test_a_heading_too_wide_is_abbreviated_and_noted(self) -> None:
        """When a reading heading is too wide, chords_outline should abbreviate it and say so.

        Function under test: :func:`songsheets.compose.combined.chords_outline`
        """
        # Arrange
        part = reading_of("1 Thessalonians 5:16-18, 23", "NIV")

        # Act
        outline = chords_outline(DAY, (part,))

        # Assert
        heading = outline.blocks[1].paragraphs[0].lines[0]
        assert text_of(heading) == "Responsive Reading: 1 Thess. 5:16-18, 23 NIV"
        assert outline.notes == (
            "reading heading abbreviated to fit its column: 1 Thess. 5:16-18, 23",
        )

    def test_combined_chords_returns_the_notes(self) -> None:
        """When a reading heading is abbreviated, combined_chords should return the note.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange
        part = reading_of("1 Thessalonians 5:16-18, 23", "NIV")

        # Act
        built = combined_chords(DAY, (part,))

        # Assert
        assert built.notes == (
            "reading heading abbreviated to fit its column: 1 Thess. 5:16-18, 23",
        )

    def test_combined_chords_returns_both_notes_for_a_heading_still_too_wide(self) -> None:
        """When a heading is too wide even abbreviated, combined_chords should return both notes.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange
        part = reading_of("1 Thessalonians 5:16-18, 23-24", "NIV")

        # Act
        built = combined_chords(DAY, (part,))

        # Assert
        assert built.notes == (
            "reading heading abbreviated to fit its column: 1 Thess. 5:16-18, 23-24",
            f"reading heading wider than its column: 1 Thess. 5:16-18, 23-24; {CHECK_THE_LAYOUT}",
        )
