"""Unit tests for songsheets.profile."""

from __future__ import annotations

import dataclasses

import pytest

from songsheets import profile
from songsheets.profile import (
    CHART,
    CHART_LARGE_PRINT,
    CONGREGATION_LYRICS,
    PACKET,
    PACKET_LARGE_PRINT,
    SLIDE_LYRICS,
    SheetProfile,
)

ALL_PROFILES = [
    CHART,
    CHART_LARGE_PRINT,
    SLIDE_LYRICS,
    CONGREGATION_LYRICS,
    PACKET,
    PACKET_LARGE_PRINT,
]

SIZE_FIELDS = [
    "title_pt",
    "title_break_pt",
    "authors_pt",
    "authors_break_pt",
    "body_pt",
    "small_word_pt",
    "cue_pt",
    "spacer_pt",
    "ccli_pt",
]
PACKET_PAGE_FIELDS = [
    "margin_top",
    "margin_bottom",
    "margin_left",
    "margin_right",
    "footer_license_pt",
    "footer_page_number_pt",
]


class TestColumnWidth:
    """Tests of the column_width property."""

    @pytest.mark.parametrize("sheet", [CHART, CHART_LARGE_PRINT, SLIDE_LYRICS, CONGREGATION_LYRICS])
    def test_chart_page_column_is_four_inches(self, sheet: SheetProfile) -> None:
        """When the page has 0.2 in side margins, column_width should be 4.0 in.

        Function under test: :attr:`songsheets.profile.SheetProfile.column_width`
        """
        # Arrange
        expected = 288_000

        # Act
        width = sheet.column_width

        # Assert
        assert width == expected

    @pytest.mark.parametrize("sheet", [PACKET, PACKET_LARGE_PRINT])
    def test_packet_column_is_three_point_eight_inches(self, sheet: SheetProfile) -> None:
        """When the page has 0.3 in left and 0.5 in right margins, column_width should be 3.8 in.

        Function under test: :attr:`songsheets.profile.SheetProfile.column_width`
        """
        # Arrange
        # 12240 - 432 - 720 - 144 = 10944 twips, shared by two columns = 5472 twips = 273.6 pt
        expected = 273_600

        # Act
        width = sheet.column_width

        # Assert
        assert width == expected

    def test_one_column_has_no_gap_to_subtract(self) -> None:
        """When the page has one column, column_width should be the whole text width.

        Function under test: :attr:`songsheets.profile.SheetProfile.column_width`
        """
        # Arrange
        one_column = dataclasses.replace(CHART, columns=1)

        # Act
        width = one_column.column_width

        # Assert
        assert width == (12240 - 288 - 288) * 50


class TestSheetProfile:
    """Tests of the SheetProfile instances as a whole."""

    @pytest.mark.parametrize("sheet", ALL_PROFILES)
    def test_every_profile_is_two_columns_on_us_letter(self, sheet: SheetProfile) -> None:
        """When any profile is read, SheetProfile should describe two columns on US Letter.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        expected = (12240, 15840, 2, 144)

        # Act
        found = (sheet.page_width, sheet.page_height, sheet.columns, sheet.column_gap)

        # Assert
        assert found == expected

    def test_profile_is_immutable(self) -> None:
        """When a field of a profile is assigned, SheetProfile should raise.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        sheet = CHART

        # Act
        with pytest.raises(dataclasses.FrozenInstanceError) as raised:
            sheet.body_pt = 99  # type: ignore[misc]

        # Assert
        assert raised.value.args

    def test_large_print_chart_is_larger_than_the_regular_chart(self) -> None:
        """When the two chart profiles are compared, SheetProfile should give large print more.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        fields = ["body_pt", "title_pt", "small_word_pt", "cue_pt", "spacer_pt", "ccli_pt"]

        # Act
        larger = [getattr(CHART_LARGE_PRINT, f) > getattr(CHART, f) for f in fields]

        # Assert
        assert all(larger)

    def test_large_print_chart_keeps_the_regular_break_sizes(self) -> None:
        """When the two chart profiles are compared, SheetProfile should keep the break sizes.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        # The rules document gives no break sizes for large print (see Task 3 prose).
        fields = ["title_break_pt", "authors_break_pt"]

        # Act
        large = [getattr(CHART_LARGE_PRINT, field) for field in fields]

        # Assert
        assert large == [getattr(CHART, field) for field in fields]

    @pytest.mark.parametrize(
        ("packet", "chart"), [(PACKET, CHART), (PACKET_LARGE_PRINT, CHART_LARGE_PRINT)]
    )
    def test_packet_uses_its_chart_sizes(self, packet: SheetProfile, chart: SheetProfile) -> None:
        """When a packet and its chart are compared, SheetProfile should give both the same sizes.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        packet_sizes = [getattr(packet, field) for field in SIZE_FIELDS]

        # Act
        chart_sizes = [getattr(chart, field) for field in SIZE_FIELDS]

        # Assert
        assert packet_sizes == chart_sizes

    def test_large_print_packet_has_the_packet_page(self) -> None:
        """When the two packets are compared, SheetProfile should give both the same page.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        large = [getattr(PACKET_LARGE_PRINT, field) for field in PACKET_PAGE_FIELDS]

        # Act
        regular = [getattr(PACKET, field) for field in PACKET_PAGE_FIELDS]

        # Assert
        assert large == regular

    def test_only_the_slide_sheet_has_a_repeat_marker(self) -> None:
        """When every profile is read, SheetProfile should give a repeat marker to slides only.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        profiles = ALL_PROFILES

        # Act
        with_marker = [sheet.name for sheet in profiles if sheet.repeat_marker_pt]

        # Assert
        assert with_marker == ["slide-lyrics"]

    def test_only_the_packets_have_a_footer(self) -> None:
        """When every profile is read, SheetProfile should give a footer to the packets only.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        profiles = ALL_PROFILES

        # Act
        with_footer = [sheet.name for sheet in profiles if sheet.footer_license_pt]

        # Assert
        assert with_footer == ["packet", "packet-large-print"]


class TestConstants:
    """Tests of the module constants."""

    def test_placement_constants(self) -> None:
        """When the placement constants are read, profile should hold the house values.

        Function under test: :data:`songsheets.profile.ALLOWANCE`
        """
        # Arrange
        expected = (800, 2, 1, (2, 4, 6, 8, 10), 65, " - ", 2)

        # Act
        found = (
            profile.ALLOWANCE,
            profile.MIN_CHORD_GAP_SPACES,
            profile.TIGHT_CHORD_GAP_SPACES,
            profile.FINE_SPACE_SIZES_PT,
            profile.SUPERSCRIPT_WIDTH_PERCENT,
            profile.SPACED_HYPHEN,
            profile.MIN_LEAD_IN_INDENT_SPACES,
        )

        # Assert
        assert found == expected

    def test_folder_constants(self) -> None:
        """When the folder constants are read, profile should hold the catalog's names.

        Function under test: :data:`songsheets.profile.CONTAINER_FOLDERS`
        """
        # Arrange
        expected = (
            ("Christmas songs", "Psalms"),
            "mashup",
            "00000",
            ("__MACOSX", "thumbnail", "CCLI docs", "_backups"),
        )

        # Act
        found = (
            profile.CONTAINER_FOLDERS,
            profile.MASHUP_PREFIX,
            profile.CCLI_LICENSE,
            profile.NEVER_READ_FOLDERS,
        )

        # Assert
        assert found == expected

    def test_labels_include_refrain_and_reading(self) -> None:
        """When the label list is read, LABELS should hold the thirteen spellings.

        Function under test: :data:`songsheets.profile.LABELS`
        """
        # Arrange
        labels = profile.LABELS

        # Act
        has_both = "Refrain" in labels and "Reading" in labels

        # Assert
        assert len(labels) == 13
        assert has_both

    def test_road_map_tokens_cover_the_eight_initials(self) -> None:
        """When the road map table is read, ROADMAP_TOKENS should map eight initials.

        Function under test: :data:`songsheets.profile.ROADMAP_TOKENS`
        """
        # Arrange
        expected = ["B", "C", "E", "I", "O", "P", "R", "V"]

        # Act
        initials = sorted(profile.ROADMAP_TOKENS)

        # Assert
        assert initials == expected
