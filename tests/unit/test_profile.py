"""Unit tests for songsheets.profile."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from songsheets import profile
from songsheets.profile import (
    CHART,
    CHART_LARGE_PRINT,
    CONGREGATION_LYRICS,
    LARGE_PRINT_CHORDS,
    PACKET,
    PACKET_LARGE_PRINT,
    PACKET_LYRICS,
    REGULAR_CHORDS,
    SLIDE_LYRICS,
    ChordStyle,
    SheetProfile,
)

ALL_PROFILES = [
    CHART,
    CHART_LARGE_PRINT,
    SLIDE_LYRICS,
    CONGREGATION_LYRICS,
    PACKET,
    PACKET_LARGE_PRINT,
    PACKET_LYRICS,
]

SIZE_FIELDS = [
    "title_pt",
    "title_break_pt",
    "authors_pt",
    "authors_break_pt",
    "body_pt",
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

_SHEET_MARGINS: dict[str, float | int | None] = {
    "margin_top": 432,
    "margin_bottom": 288,
    "margin_left": 288,
    "margin_right": 288,
}
_PACKET_MARGINS: dict[str, float | int | None] = {
    "margin_top": 432,
    "margin_bottom": 720,
    "margin_left": 432,
    "margin_right": 720,
}
_NO_EXTRAS: dict[str, float | int | None] = {
    "cue_pt": None,
    "repeat_marker_pt": None,
    "repeat_marker_break_pt": None,
    "blank_slide_note_pt": None,
    "footer_license_pt": None,
    "footer_page_number_pt": None,
    "translation_pt": None,
    "date_pt": None,
    "church_pt": None,
}
_CHART_SIZES: dict[str, float | int | None] = {
    "title_pt": 16,
    "title_break_pt": 14,
    "authors_pt": 10,
    "authors_break_pt": 12,
    "body_pt": 12,
    "spacer_pt": 7,
    "ccli_pt": 6,
}
_LARGE_SIZES: dict[str, float | int | None] = {
    **_CHART_SIZES,
    "title_pt": 18,
    "body_pt": 14,
    "spacer_pt": 8,
    "ccli_pt": 7,
}
_LYRICS_SIZES: dict[str, float | int | None] = {**_CHART_SIZES, "title_pt": 14, "body_pt": 14}
HOUSE_VALUES: dict[str, dict[str, float | int | None]] = {
    "chart": {
        **_NO_EXTRAS,
        **_CHART_SIZES,
        **_SHEET_MARGINS,
        "cue_pt": 11,
    },
    "chart-large-print": {
        **_NO_EXTRAS,
        **_LARGE_SIZES,
        **_SHEET_MARGINS,
        "cue_pt": 12,
    },
    "slide-lyrics": {
        **_NO_EXTRAS,
        **_LYRICS_SIZES,
        **_SHEET_MARGINS,
        "authors_break_pt": 10,
        "repeat_marker_pt": 12,
        "repeat_marker_break_pt": 7,
        "blank_slide_note_pt": 12,
    },
    "congregation-lyrics": {**_NO_EXTRAS, **_LYRICS_SIZES, **_SHEET_MARGINS},
    "packet": {
        **_NO_EXTRAS,
        **_CHART_SIZES,
        **_PACKET_MARGINS,
        "cue_pt": 11,
        "footer_license_pt": 6,
        "footer_page_number_pt": 12,
        "translation_pt": 10,
        "date_pt": 12,
        "church_pt": 12,
    },
    "packet-large-print": {
        **_NO_EXTRAS,
        **_LARGE_SIZES,
        **_PACKET_MARGINS,
        "cue_pt": 12,
        "footer_license_pt": 6,
        "footer_page_number_pt": 12,
        "translation_pt": 10,
        "date_pt": 14,
        "church_pt": 12,
    },
    "packet-lyrics": {
        **_NO_EXTRAS,
        **_LYRICS_SIZES,
        "margin_top": 432,
        "margin_bottom": 432,
        "margin_left": 288,
        "margin_right": 288,
        "authors_break_pt": 10,
        "repeat_marker_pt": 12,
        "repeat_marker_break_pt": 7,
        "blank_slide_note_pt": 12,
        "footer_license_pt": 6,
        "footer_page_number_pt": 12,
        "translation_pt": 11,
        "date_pt": 12,
        "church_pt": 12,
    },
}
"""Every size and margin of each profile, written out so CI pins the house values. The rules
document test (local only) proves these equal the document."""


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

    @pytest.mark.parametrize("columns", [0, -1])
    def test_a_profile_needs_at_least_one_column(self, columns: int) -> None:
        """When a profile has fewer than one column, SheetProfile should raise ValueError.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        template = CHART

        # Act
        with pytest.raises(ValueError, match="columns must be at least 1") as raised:
            dataclasses.replace(template, columns=columns)

        # Assert
        assert str(columns) in str(raised.value)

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


class TestChordStyle:
    """Tests of :class:`songsheets.profile.ChordStyle` and the chord style of each profile."""

    def test_the_regular_style_holds_the_sizes_of_the_rules(self) -> None:
        """When the regular style is read, REGULAR_CHORDS should hold rules 2.4's sizes.

        Function under test: :data:`songsheets.profile.REGULAR_CHORDS`
        """
        # Arrange
        expected = ChordStyle(
            root_pt=12,
            root_accidental_pt=12,
            set_apart_pt=12,
            minor_pt=12,
            word_pt=10,
            word_superscript=False,
            number_pt=12,
            bass_pt=12,
            bass_accidental_pt=12,
        )

        # Act
        found = REGULAR_CHORDS

        # Assert
        assert found == expected

    def test_the_large_print_style_holds_the_sizes_of_the_rules(self) -> None:
        """When the large print style is read, LARGE_PRINT_CHORDS should hold rules 2.6's sizes.

        Function under test: :data:`songsheets.profile.LARGE_PRINT_CHORDS`
        """
        # Arrange
        expected = ChordStyle(
            root_pt=14,
            root_accidental_pt=15,
            set_apart_pt=16,
            minor_pt=13,
            word_pt=15,
            word_superscript=True,
            number_pt=15,
            bass_pt=13,
            bass_accidental_pt=14,
        )

        # Act
        found = LARGE_PRINT_CHORDS

        # Assert
        assert found == expected

    @pytest.mark.parametrize(
        ("sheet", "style"),
        [
            (CHART, REGULAR_CHORDS),
            (PACKET, REGULAR_CHORDS),
            (CHART_LARGE_PRINT, LARGE_PRINT_CHORDS),
            (PACKET_LARGE_PRINT, LARGE_PRINT_CHORDS),
            (SLIDE_LYRICS, None),
            (CONGREGATION_LYRICS, None),
            (PACKET_LYRICS, None),
        ],
        ids=lambda value: getattr(value, "name", "style"),
    )
    def test_each_profile_names_its_chord_style(
        self, sheet: SheetProfile, style: ChordStyle | None
    ) -> None:
        """When a profile is read, SheetProfile should name the chord style of its kind.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        # (the profile and its style come from the parametrize table)

        # Act
        found = sheet.chord_style

        # Assert
        assert found == style

    def test_the_large_print_style_gives_these_formats(self) -> None:
        """When the large print style is asked for its formats, formats should list each one.

        Function under test: :meth:`songsheets.profile.ChordStyle.formats`
        """
        # Arrange
        style = LARGE_PRINT_CHORDS

        # Act
        found = style.formats()

        # Assert
        assert found == {(14, False), (13, False), (15, True), (16, True), (14, True)}

    def test_the_regular_style_gives_these_formats(self) -> None:
        """When the regular style is asked for its formats, formats should list each one.

        Function under test: :meth:`songsheets.profile.ChordStyle.formats`
        """
        # Arrange
        style = REGULAR_CHORDS

        # Act
        found = style.formats()

        # Assert
        assert found == {(12, False), (10, False), (12, True)}

    @pytest.mark.parametrize("sheet", ALL_PROFILES, ids=lambda sheet: sheet.name)
    def test_no_profile_has_a_small_word_size(self, sheet: SheetProfile) -> None:
        """When a profile is read, SheetProfile should no longer have small_word_pt.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        # (the profile comes from the parametrize table)

        # Act
        found = hasattr(sheet, "small_word_pt")

        # Assert
        assert found is False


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

    @pytest.mark.parametrize("sheet", ALL_PROFILES, ids=lambda sheet: sheet.name)
    def test_every_size_and_margin_is_the_house_value(self, sheet: SheetProfile) -> None:
        """When a profile is read, SheetProfile should hold the house sizes and margins.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        expected = HOUSE_VALUES[sheet.name]

        # Act
        found = {field: getattr(sheet, field) for field in expected}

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
        fields = ["body_pt", "title_pt", "cue_pt", "spacer_pt", "ccli_pt"]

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

    def test_only_slide_lyrics_have_a_repeat_marker(self) -> None:
        """When profiles are read, SheetProfile should give a repeat marker to slide lyrics only.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        profiles = ALL_PROFILES

        # Act
        with_marker = [sheet.name for sheet in profiles if sheet.repeat_marker_pt]

        # Assert
        assert with_marker == ["slide-lyrics", "packet-lyrics"]

    def test_only_the_combined_files_have_a_footer(self) -> None:
        """When every profile is read, SheetProfile should give a footer to combined files only.

        Function under test: :class:`songsheets.profile.SheetProfile`
        """
        # Arrange
        profiles = ALL_PROFILES

        # Act
        with_footer = [sheet.name for sheet in profiles if sheet.footer_license_pt]

        # Assert
        assert with_footer == ["packet", "packet-large-print", "packet-lyrics"]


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
            ("__MACOSX", "thumbnail", "CCLI docs", "_backups"),
        )

        # Act
        found = (
            profile.CONTAINER_FOLDERS,
            profile.MASHUP_PREFIX,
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


class TestCcliLicense:
    """Tests for :func:`songsheets.profile.ccli_license`."""

    def test_returns_the_number_from_the_environment(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When the variable holds digits, ccli_license should return them, spaces stripped."""
        # Arrange
        monkeypatch.setenv(profile.CCLI_LICENSE_ENV, " 00000 ")

        # Act
        found = profile.ccli_license()

        # Assert
        assert found == "00000"

    @pytest.mark.parametrize("value", [None, "", "   "], ids=["unset", "empty", "blank"])
    def test_raises_when_not_set(self, value: str | None, monkeypatch: pytest.MonkeyPatch) -> None:
        """When the variable is unset or blank, ccli_license should raise naming the variable."""
        # Arrange
        if value is None:
            monkeypatch.delenv(profile.CCLI_LICENSE_ENV, raising=False)
        else:
            monkeypatch.setenv(profile.CCLI_LICENSE_ENV, value)

        # Act
        with pytest.raises(ValueError) as raised:
            profile.ccli_license()

        # Assert
        assert "the CCLI license number is not set" in str(raised.value)
        assert profile.CCLI_LICENSE_ENV in str(raised.value)

    @pytest.mark.parametrize("value", ["#00000", "0000O", "00 000", "\u0661\u0662"])
    def test_raises_when_not_digits(self, value: str, monkeypatch: pytest.MonkeyPatch) -> None:
        """When the variable holds anything but ASCII digits, ccli_license should raise."""
        # Arrange
        monkeypatch.setenv(profile.CCLI_LICENSE_ENV, value)

        # Act
        with pytest.raises(ValueError) as raised:
            profile.ccli_license()

        # Assert
        assert "must hold only digits" in str(raised.value)


class TestSongsRoot:
    """Tests for :func:`songsheets.profile.songs_root`."""

    def test_returns_the_folder_the_variable_names(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the variable names an existing folder, songs_root should return it.

        Function under test: :func:`songsheets.profile.songs_root`
        """
        # Arrange
        monkeypatch.setenv(profile.SONGS_ENV, f"  {tmp_path}  ")

        # Act
        root = profile.songs_root()

        # Assert
        assert root == tmp_path

    @pytest.mark.parametrize("value", [None, "", "   "], ids=["unset", "empty", "blank"])
    def test_an_unset_variable_says_how_to_set_it(
        self, value: str | None, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the variable is unset, empty or blank, songs_root should raise naming it.

        Function under test: :func:`songsheets.profile.songs_root`
        """
        # Arrange
        if value is None:
            monkeypatch.delenv(profile.SONGS_ENV, raising=False)
        else:
            monkeypatch.setenv(profile.SONGS_ENV, value)

        # Act & Assert
        with pytest.raises(ValueError, match="is not set") as caught:
            profile.songs_root()
        assert "SONGSHEETS_SONGS" in str(caught.value)

    @pytest.mark.parametrize("value", ["Songs", r".\Songs", r"..\Songs", "Songs/Lorem"])
    def test_a_relative_path_is_refused_even_when_it_names_a_folder(
        self, value: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the variable is not a full path, songs_root should say to give the full path.

        The folder exists relative to the current folder, which is what must not be used.

        Function under test: :func:`songsheets.profile.songs_root`
        """
        # Arrange
        (tmp_path / "Songs" / "Lorem").mkdir(parents=True)
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv(profile.SONGS_ENV, value)

        # Act & Assert
        with pytest.raises(ValueError, match="must be a full path"):
            profile.songs_root()

    def test_a_folder_that_is_not_there_is_refused(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the variable names no folder, songs_root should raise ValueError.

        Function under test: :func:`songsheets.profile.songs_root`
        """
        # Arrange
        monkeypatch.setenv(profile.SONGS_ENV, str(tmp_path / "missing"))

        # Act & Assert
        with pytest.raises(ValueError, match="is not a folder"):
            profile.songs_root()

    def test_a_file_is_refused(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """When the variable names a file, songs_root should raise ValueError.

        Function under test: :func:`songsheets.profile.songs_root`
        """
        # Arrange
        file = tmp_path / "a.txt"
        file.write_text("lorem", encoding="utf-8")
        monkeypatch.setenv(profile.SONGS_ENV, str(file))

        # Act & Assert
        with pytest.raises(ValueError, match="is not a folder"):
            profile.songs_root()
