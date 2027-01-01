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
    date_line,
    license_footer,
    long_date,
)
from songsheets.compose.model import CHECK_THE_LAYOUT, ComposeError
from songsheets.compose.packet import packet_chart
from songsheets.compose.text import DRAWN_MARGIN, run_width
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


CHURCH = "Lorem Ipsum Church"
# A name whose date line is a whole number of column steps (50 millipoints) wide at 12 pt.
SNUG_CHURCH = "Lorem Ipsum Amet Minim Church"
ON = date(2027, 1, 10)


def overflowing_name(sheet: SheetProfile, down: int) -> str:
    """Return the shortest name whose date line overflows the column at the sheet's sizes.

    The name is cut from repeated Lorem Ipsum words one character at a time. It is the first
    name too wide at the sheet's sizes, so it is the one that fits after the fewest steps down.
    """
    assert sheet.date_pt is not None
    assert sheet.church_pt is not None
    words = "Lorem Ipsum Dolor Sit Amet " * 40
    for length in range(1, len(words)):
        name = words[:length].strip()
        runs = [
            Run(long_date(ON), sheet.date_pt - down),
            Run("  " + name, sheet.church_pt - down),
        ]
        if sum(run_width(run) for run in runs) > sheet.column_width - DRAWN_MARGIN:
            return name
    raise AssertionError("no name is wide enough")


class TestDateLine:
    """Tests of :func:`songsheets.compose.combined.date_line`."""

    def test_no_church_gives_the_date_alone(self) -> None:
        """When there is no church, date_line should give the date at 12 pt and no notes.

        Function under test: :func:`songsheets.compose.combined.date_line`
        """
        # Arrange & Act
        line, notes = date_line(ON, None, PACKET)

        # Assert
        assert line == Line((Run("January 10, 2027", 12),), 12)
        assert notes == ()

    def test_a_church_follows_the_date_in_one_run_on_the_packet(self) -> None:
        """When a church is known, date_line should join it to the date in one 12 pt run.

        Function under test: :func:`songsheets.compose.combined.date_line`
        """
        # Arrange & Act
        line, notes = date_line(ON, CHURCH, PACKET)

        # Assert
        assert line == Line((Run("January 10, 2027  Lorem Ipsum Church", 12),), 12)
        assert notes == ()

    def test_a_church_is_set_at_12_pt_after_the_large_print_date(self) -> None:
        """When a church is known in large print, date_line should set the name at 12 pt.

        Function under test: :func:`songsheets.compose.combined.date_line`
        """
        # Arrange & Act
        line, notes = date_line(ON, CHURCH, PACKET_LARGE_PRINT)

        # Assert
        assert line == Line((Run("January 10, 2027", 14), Run("  Lorem Ipsum Church", 12)), 14)
        assert notes == ()

    @pytest.mark.parametrize(
        ("sheet", "date_pt", "name_pt"),
        [(PACKET_LARGE_PRINT, 13, 11), (PACKET, 11, 11)],
    )
    def test_a_long_name_steps_both_sizes_down_and_says_so(
        self, sheet: SheetProfile, date_pt: int, name_pt: int
    ) -> None:
        """When the line overflows, date_line should step both sizes down until it fits.

        Function under test: :func:`songsheets.compose.combined.date_line`
        """
        # Arrange
        name = overflowing_name(sheet, 0)

        # Act
        line, notes = date_line(ON, name, sheet)

        # Assert
        assert line.runs[0].size == date_pt
        assert line.runs[-1].size == name_pt
        assert line.break_size == date_pt
        assert notes == (
            f"the date line is set at {date_pt} pt and {name_pt} pt to fit the column",
        )

    def test_a_name_too_long_at_the_floor_is_set_at_the_floor_and_says_so(self) -> None:
        """When the name does not fit at 8 pt, date_line should stop there and say so.

        Function under test: :func:`songsheets.compose.combined.date_line`
        """
        # Arrange
        name = overflowing_name(PACKET_LARGE_PRINT, 4)

        # Act
        line, notes = date_line(ON, name, PACKET_LARGE_PRINT)

        # Assert
        assert [run.size for run in line.runs] == [10, 8]
        assert notes == ("the date line is wider than the column and is not cut",)

    @staticmethod
    def _sheet_with_column(sheet: SheetProfile, width: int) -> SheetProfile:
        """Return ``sheet`` with its page made wide enough for a text column of ``width`` (mpt).

        The page is in twips, 50 millipoints each, so ``width`` must be a multiple of 50.
        """
        assert width % 50 == 0
        gaps = (sheet.columns - 1) * sheet.column_gap
        page = width // 50 * sheet.columns + gaps + sheet.margin_left + sheet.margin_right
        narrowed = replace(sheet, page_width=page)
        assert narrowed.column_width == width
        return narrowed

    @staticmethod
    def _width_at_full_size(sheet: SheetProfile) -> int:
        """Return the width of the date line of ``SNUG_CHURCH`` at the sheet's own sizes."""
        assert sheet.date_pt is not None
        assert sheet.church_pt is not None
        runs = (Run(long_date(ON), sheet.date_pt), Run("  " + SNUG_CHURCH, sheet.church_pt))
        return sum(run_width(run) for run in runs)

    def test_a_line_exactly_as_wide_as_the_column_less_the_margin_fits(self) -> None:
        """When the line is as wide as the column less the margin, date_line should not shrink it.

        Function under test: :func:`songsheets.compose.combined.date_line`
        """
        # Arrange
        sheet = self._sheet_with_column(PACKET, self._width_at_full_size(PACKET) + DRAWN_MARGIN)

        # Act
        line, notes = date_line(ON, SNUG_CHURCH, sheet)

        # Assert
        assert line.runs == (Run(f"January 10, 2027  {SNUG_CHURCH}", 12),)
        assert notes == ()

    def test_a_line_wider_than_the_column_less_the_margin_is_stepped_down(self) -> None:
        """When the line is wider than the column less the margin, date_line should shrink it.

        Function under test: :func:`songsheets.compose.combined.date_line`
        """
        # Arrange
        # One column step (50 millipoints) narrower: the line fits the column itself, not the
        # column less the margin.
        width = self._width_at_full_size(PACKET) + DRAWN_MARGIN - 50
        sheet = self._sheet_with_column(PACKET, width)

        # Act
        line, notes = date_line(ON, SNUG_CHURCH, sheet)

        # Assert
        assert line.runs[0].size == 11
        assert notes == ("the date line is set at 11 pt and 11 pt to fit the column",)

    @pytest.mark.parametrize("church", ["", "   "])
    def test_an_empty_name_is_no_church(self, church: str) -> None:
        """When the name is empty or only spaces, date_line should give the date alone.

        Function under test: :func:`songsheets.compose.combined.date_line`
        """
        # Arrange & Act
        line, notes = date_line(ON, church, PACKET)

        # Assert
        assert line == Line((Run("January 10, 2027", 12),), 12)
        assert notes == ()

    def test_a_character_a_word_file_cannot_hold_is_refused(self) -> None:
        """When the name holds a control character, date_line should raise ComposeError.

        Function under test: :func:`songsheets.compose.combined.date_line`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError):
            date_line(ON, "Lorem\x00 Church", PACKET)

    def test_a_character_no_house_font_holds_is_refused_naming_two_words(self) -> None:
        """When the name has a character with no width, date_line should raise ComposeError.

        Function under test: :func:`songsheets.compose.combined.date_line`
        """
        # Arrange
        church = "\u6559\u4f1a Church Lorem Ipsum"

        # Act
        with pytest.raises(ComposeError) as raised:
            date_line(ON, church, PACKET_LARGE_PRINT)

        # Assert
        message = str(raised.value)
        assert message.startswith("the church's name \u6559\u4f1a Church ...: ")
        assert "Lorem" not in message

    def test_a_sheet_with_no_date_size_is_refused(self) -> None:
        """When the sheet has no date or church size, date_line should raise ComposeError.

        Function under test: :func:`songsheets.compose.combined.date_line`
        """
        # Arrange & Act & Assert
        with pytest.raises(ComposeError):
            date_line(ON, CHURCH, CHART)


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


class TestCombinedChordsChurch:
    """Tests of the church name in :func:`songsheets.compose.combined.combined_chords`."""

    def test_the_first_line_names_the_church(self) -> None:
        """When a church is given, combined_chords should print it after the date.

        Function under test: :func:`songsheets.compose.combined.combined_chords`
        """
        # Arrange & Act
        built = combined_chords(DAY, PARTS, church=CHURCH)

        # Assert
        assert texts(built.document)[0] == "January 4, 2026  Lorem Ipsum Church"
        assert built.notes == ()

    def test_the_outline_holds_the_date_lines_notes(self) -> None:
        """When the name is too long, chords_outline should keep the date line's notes.

        Function under test: :func:`songsheets.compose.combined.chords_outline`
        """
        # Arrange
        name = overflowing_name(PACKET, 0)

        # Act
        outline = chords_outline(ON, PARTS, PACKET, church=name)

        # Assert
        assert outline.notes == ("the date line is set at 11 pt and 11 pt to fit the column",)
        assert combined_chords(ON, PARTS, PACKET, church=name).notes == outline.notes

    def test_no_church_gives_no_notes(self) -> None:
        """When no church is given, chords_outline should hold no notes.

        Function under test: :func:`songsheets.compose.combined.chords_outline`
        """
        # Arrange & Act
        outline = chords_outline(DAY, PARTS)

        # Assert
        assert outline.notes == ()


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
