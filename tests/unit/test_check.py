"""Unit tests for :mod:`songsheets.check`: the house-format rule checker.

Every document here is Lorem Ipsum, built in code or read from the four fixture samples.
"""

from __future__ import annotations

import pytest

from songsheets import profile
from songsheets.check import (
    CheckError,
    Finding,
    Format,
    Kind,
    Sheet,
    allowed_formats,
    kind_from_name,
)
from songsheets.docx_io import Run

NUMBERS = Kind(Sheet.NUMBERS_CHART)
KEYED = Kind(Sheet.KEYED_CHART, keys=("G",))
KEY_CHANGE = Kind(Sheet.KEYED_CHART, keys=("G", "A"))
LARGE_KEYED = Kind(Sheet.KEYED_CHART, large_print=True, keys=("G",))
SLIDE = Kind(Sheet.SLIDE_LYRICS)
CONGREGATION = Kind(Sheet.CONGREGATION_LYRICS)
COMBINED = Kind(Sheet.COMBINED_CHORDS)
COMBINED_LYRICS = Kind(Sheet.COMBINED_LYRICS)


class TestKindFromName:
    """Tests of :func:`songsheets.check.kind_from_name`."""

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("Lorem Ipsum - #.docx", NUMBERS),
            ("Lorem Ipsum - G.docx", KEYED),
            ("Lorem Ipsum - G,A.docx", KEY_CHANGE),
            ("Lorem Ipsum - G, A.docx", KEY_CHANGE),
            ("Lorem Ipsum - Bb.docx", Kind(Sheet.KEYED_CHART, keys=("Bb",))),
            ("Lorem Ipsum - G capo 3.docx", KEYED),
            ("Lorem Ipsum - G, short.docx", KEYED),
            ("Lorem - Ipsum - G.docx", KEYED),
            ("Lorem Ipsum - G (large print).docx", LARGE_KEYED),
            ("Lorem Ipsum - G (blues, no bridge, large print).docx", LARGE_KEYED),
            ("Lorem Ipsum - # (large print).docx", Kind(Sheet.NUMBERS_CHART, large_print=True)),
            ("Lorem Ipsum - lyrics.docx", SLIDE),
            ("Lorem Ipsum - PPT Lyrics.docx", SLIDE),
            ("Lorem Ipsum - lyrics (congregation sheet).docx", CONGREGATION),
            ("Lorem Ipsum - lyrics (congregation sheet, no bridge).docx", CONGREGATION),
            ("Lorem Ipsum - lyrics (large print).docx", SLIDE),
            ("11-22-26 chords.docx", COMBINED),
            ("11-22-26 chords (large print).docx", Kind(Sheet.COMBINED_CHORDS, large_print=True)),
            ("1-5-27 lyrics.docx", COMBINED_LYRICS),
            ("Lorem Ipsum - G.DOCX", KEYED),
        ],
    )
    def test_names(self, name: str, expected: Kind) -> None:
        """When a house file name is read, kind_from_name should give its kind of sheet.

        Function under test: :func:`songsheets.check.kind_from_name`
        """
        # Act
        kind = kind_from_name(name)

        # Assert
        assert kind == expected

    @pytest.mark.parametrize(
        "name",
        ["Lorem Ipsum.docx", "Lorem Ipsum - Copy.docx", "Lorem Ipsum - G.doc", "Lorem - .docx"],
    )
    def test_unknown_names(self, name: str) -> None:
        """When a name is none of the house shapes, kind_from_name should raise naming it.

        Function under test: :func:`songsheets.check.kind_from_name`
        """
        # Act & Assert
        with pytest.raises(CheckError, match="^" + name.replace(".", r"\.")):
            kind_from_name(name)


class TestKind:
    """Tests of :class:`songsheets.check.Kind`."""

    @pytest.mark.parametrize(
        ("kind", "expected"),
        [
            (NUMBERS, profile.CHART),
            (KEYED, profile.CHART),
            (LARGE_KEYED, profile.CHART_LARGE_PRINT),
            (SLIDE, profile.SLIDE_LYRICS),
            (CONGREGATION, profile.CONGREGATION_LYRICS),
            (COMBINED, profile.PACKET),
            (Kind(Sheet.COMBINED_CHORDS, large_print=True), profile.PACKET_LARGE_PRINT),
            (COMBINED_LYRICS, profile.PACKET_LYRICS),
        ],
    )
    def test_profile(self, kind: Kind, expected: profile.SheetProfile) -> None:
        """When a kind is asked for its profile, it should give the matching sheet profile.

        Function under test: :attr:`songsheets.check.Kind.profile`
        """
        # Act
        found = kind.profile

        # Assert
        assert found == expected

    @pytest.mark.parametrize(
        ("kind", "expected"),
        [
            (NUMBERS, "numbers chart"),
            (KEY_CHANGE, "keyed chart in G,A"),
            (LARGE_KEYED, "keyed chart in G (large print)"),
            (COMBINED_LYRICS, "combined lyrics file"),
        ],
    )
    def test_describe(self, kind: Kind, expected: str) -> None:
        """When a kind is described, describe should name the sheet, keys and large print.

        Function under test: :meth:`songsheets.check.Kind.describe`
        """
        # Act
        text = kind.describe()

        # Assert
        assert text == expected

    @pytest.mark.parametrize(
        ("kind", "chart", "combined"),
        [(KEYED, True, False), (SLIDE, False, False), (COMBINED_LYRICS, False, True)],
    )
    def test_is_chart_and_is_combined(self, kind: Kind, chart: bool, combined: bool) -> None:
        """When a kind is asked, is_chart and is_combined should say which group it is in.

        Function under test: :attr:`songsheets.check.Kind.is_chart`
        """
        # Act
        found = (kind.is_chart, kind.is_combined)

        # Assert
        assert found == (chart, combined)


class TestFinding:
    """Tests of :class:`songsheets.check.Finding`."""

    def test_str(self) -> None:
        """When a finding is printed, it should give where, what, and the rule in one line.

        Function under test: :meth:`songsheets.check.Finding.__str__`
        """
        # Arrange
        finding = Finding("6.5", "line 4", "an empty line whose break is 12 pt, not 7 pt")

        # Act
        text = str(finding)

        # Assert
        assert text == "line 4: an empty line whose break is 12 pt, not 7 pt (rules 6.5)"


class TestFormat:
    """Tests of :class:`songsheets.check.Format`."""

    @pytest.mark.parametrize(
        ("fmt", "expected"),
        [
            (Format(12.0), "regular 12 pt"),
            (Format(10.5, bold=True), "bold 10.5 pt"),
            (
                Format(11.0, bold=True, italic=True, superscript=True),
                "bold italic superscript 11 pt",
            ),
        ],
    )
    def test_describe(self, fmt: Format, expected: str) -> None:
        """When a format is described, describe should name its toggles and size.

        Function under test: :meth:`songsheets.check.Format.describe`
        """
        # Act
        text = fmt.describe()

        # Assert
        assert text == expected

    def test_of(self) -> None:
        """When a run is given, of should keep its size, bold, italic and superscript.

        Function under test: :meth:`songsheets.check.Format.of`
        """
        # Arrange
        source = Run("st", 11.0, bold=True, italic=True, superscript=True, font="Calibri")

        # Act
        fmt = Format.of(source)

        # Assert
        assert fmt == Format(11.0, bold=True, italic=True, superscript=True)


class TestAllowedFormats:
    """Tests of :func:`songsheets.check.allowed_formats`."""

    def test_chart(self) -> None:
        """When a regular chart is asked for, allowed_formats should list its ten formats.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Act
        found = allowed_formats(KEYED)

        # Assert
        assert found == {
            Format(16, bold=True),
            Format(10, italic=True),
            Format(12),
            Format(12, bold=True),
            Format(12, bold=True, superscript=True),
            Format(10, bold=True),
            Format(12, bold=True, italic=True),
            Format(12, italic=True),
            Format(11, bold=True, italic=True),
            Format(6),
        }

    def test_large_print_chart(self) -> None:
        """When a large print chart is asked for, allowed_formats should use the 2.6 sizes.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Act
        found = allowed_formats(LARGE_KEYED)

        # Assert
        assert {Format(18, bold=True), Format(14), Format(11, bold=True), Format(7)} <= found
        assert Format(12, bold=True, italic=True, superscript=True) in found
        assert Format(12) not in found

    def test_slide_lyrics(self) -> None:
        """When a slide lyrics sheet is asked for, allowed_formats should list its six formats.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Act
        found = allowed_formats(SLIDE)

        # Assert
        assert found == {
            Format(14, bold=True),
            Format(10, italic=True),
            Format(14),
            Format(12, bold=True),
            Format(12, italic=True),
            Format(6),
        }

    def test_congregation_lyrics(self) -> None:
        """When a congregation sheet is asked for, there should be no marker or note format.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Act
        found = allowed_formats(CONGREGATION)

        # Assert
        assert found == {Format(14, bold=True), Format(10, italic=True), Format(14), Format(6)}

    @pytest.mark.parametrize("kind", [COMBINED, COMBINED_LYRICS])
    def test_combined_files_are_not_listed(self, kind: Kind) -> None:
        """When a combined file is asked for, allowed_formats should raise: not checked yet.

        Function under test: :func:`songsheets.check.allowed_formats`
        """
        # Act & Assert
        with pytest.raises(ValueError, match="not checked yet"):
            allowed_formats(kind)
