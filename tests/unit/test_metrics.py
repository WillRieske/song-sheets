"""Unit tests for songsheets.metrics."""

from __future__ import annotations

import copy
import math
import pickle
import struct
from collections.abc import Iterator
from pathlib import Path

import pytest

from songsheets import metrics
from songsheets.metrics import (
    Face,
    FontFileError,
    UnknownCharacterError,
    space_width,
    text_width,
)


@pytest.fixture
def fresh_font_cache() -> Iterator[None]:
    """Empty the font cache before and after a test, so cache counts do not depend on others."""
    metrics._load_font.cache_clear()
    yield
    metrics._load_font.cache_clear()


def _tiny_font(
    *,
    tables: list[str] | None = None,
    subtable_format: int = 4,
    subtable_offset: int = 12,
) -> bytes:
    """Build a minimal TrueType byte string with just enough structure for the parser.

    ``tables`` names the tables to include (default all four needed); the character map has one
    Windows Unicode record pointing at ``subtable_offset`` of the given ``subtable_format``.
    """
    names = tables if tables is not None else ["head", "hhea", "hmtx", "cmap"]
    bodies = {
        "head": bytes(18) + struct.pack(">H", 2048) + bytes(34),
        "hhea": bytes(34) + struct.pack(">H", 1),
        "hmtx": struct.pack(">Hh", 569, 0),
        "cmap": struct.pack(">HHHHI", 0, 1, 3, 1, subtable_offset)
        + struct.pack(">H", subtable_format)
        + bytes(20),
    }
    directory = b""
    body = b""
    start = 12 + 16 * len(names)
    for name in names:
        directory += struct.pack(">4sIII", name.encode("ascii"), 0, start + len(body), 0)
        body += bodies[name]
    header = b"\x00\x01\x00\x00" + struct.pack(">HHHH", len(names), 0, 0, 0)
    return header + directory + body


class TestTextWidth:
    """Tests of text_width."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [(" ", 3336), ("7", 6672), ("W", 11328)],
    )
    def test_regular_arial_at_12_pt(self, text: str, expected: int) -> None:
        """When a space, a 7 or a W is measured at 12 pt, text_width should give the known width.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange
        size = 12

        # Act
        width = text_width(text, size)

        # Assert
        assert width == expected

    def test_widths_are_added(self) -> None:
        """When a string is measured, text_width should add the widths of its characters.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange
        expected = 6672 + 3336 + 11328

        # Act
        width = text_width("7 W", 12)

        # Assert
        assert width == expected

    def test_empty_text_is_zero_wide(self) -> None:
        """When the text is empty, text_width should return 0.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange
        text = ""

        # Act
        width = text_width(text, 12)

        # Assert
        assert width == 0

    def test_superscript_is_65_percent_rounded_half_up(self) -> None:
        """When a 7 is measured as superscript at 12 pt, text_width should give 4337.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange: 556 per mille x 12 pt = 6672; x 65% = 4336.8, which rounds to 4337.
        expected = 4337

        # Act
        width = text_width("7", 12, superscript=True)

        # Assert
        assert width == expected

    def test_half_point_size(self) -> None:
        """When a space is measured at 2.5 pt, text_width should give 278 per mille of 2.5 pt.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange
        size = 2.5

        # Act
        width = text_width(" ", size)

        # Assert
        assert width == 695

    def test_bold_is_measured_from_the_bold_file(self) -> None:
        """When a b is measured in bold, text_width should differ from the regular b.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange: a W is the same width in both faces (944 per mille), a b is not (556, 611).
        text = "b"

        # Act
        regular = text_width(text, 12, Face.REGULAR)
        bold = text_width(text, 12, Face.BOLD)

        # Assert
        assert (regular, bold) == (6672, 7332)

    @pytest.mark.parametrize("face", list(Face))
    def test_every_face_loads(self, face: Face) -> None:
        """When a space is measured in any face, text_width should read that face's file.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange
        text = " "

        # Act
        width = text_width(text, 12, face)

        # Assert
        assert width == 3336

    def test_flat_sign_comes_from_segoe_ui_symbol(self) -> None:
        """When the flat sign is measured, text_width should use Segoe UI Symbol's width.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange: Arial has no U+266D, so the width comes from seguisym.ttf (451 per mille).
        arial = metrics._load_font(metrics._font_dir() / Face.REGULAR.value)

        # Act
        width = text_width(chr(0x266D), 12)

        # Assert
        assert 0x266D not in arial
        assert width == 451 * 12

    @pytest.mark.parametrize(
        ("char", "permille"),
        [
            ("~", 584),
            (chr(0xA9), 737),
            (chr(0xE9), 556),
            (chr(0xB0), 400),
            (chr(0x1FF), 611),
            (chr(0x266D), 451),
        ],
    )
    def test_widths_across_cmap_segments(self, char: str, permille: int) -> None:
        """When characters from each cmap segment kind are measured at 1 pt, text_width is exact.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange: ~ ends Arial's ASCII segment; the next four sit in the indirect segment
        # (U+00A0 to U+01FF); the flat sign comes from Segoe UI Symbol.
        size = 1

        # Act
        width = text_width(char, size)

        # Assert: at 1 pt (1000 millipoints) the width is the per-mille value.
        assert width == permille

    @pytest.mark.parametrize(
        ("text", "size", "expected"),
        [(" - ", 12, 10668), (" - ", 14, 12446), (" ", 14, 3892)],
    )
    def test_widths_that_placement_relies_on(self, text: str, size: float, expected: int) -> None:
        """When a spaced hyphen or a 14 pt space is measured, text_width should give placement's.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange
        face = Face.REGULAR

        # Act
        width = text_width(text, size, face)

        # Assert
        assert width == expected

    def test_unknown_character_raises_and_names_it(self) -> None:
        """When a character is in neither font, text_width should raise UnknownCharacterError.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange: U+0378 is unassigned, so neither font maps it.
        unknown = chr(0x378)

        # Act
        with pytest.raises(UnknownCharacterError) as raised:
            text_width("a" + unknown + "b", 12)

        # Assert
        assert raised.value.char == unknown
        assert "U+0378" in str(raised.value)
        assert isinstance(raised.value, ValueError)

    def test_unknown_character_error_can_be_copied_and_pickled(self) -> None:
        """When an UnknownCharacterError is copied or pickled, it should keep its character.

        Function under test: :class:`songsheets.metrics.UnknownCharacterError`
        """
        # Arrange
        original = UnknownCharacterError(chr(0x378))

        # Act
        copied = copy.copy(original)
        unpickled = pickle.loads(pickle.dumps(original))

        # Assert
        assert (copied.char, unpickled.char) == (chr(0x378), chr(0x378))
        assert str(unpickled) == str(original)

    def test_message_is_ascii_even_for_a_character_the_console_cannot_print(self) -> None:
        """When the character is above U+FFFF, the message should still be plain ASCII.

        Function under test: :class:`songsheets.metrics.UnknownCharacterError`
        """
        # Arrange: U+1D12B (a double flat) is in Segoe UI Symbol, but only above the BMP.
        error = UnknownCharacterError(chr(0x1D12B))

        # Act
        message = str(error)

        # Assert
        assert message.isascii()
        assert "U+1D12B" in message

    @pytest.mark.parametrize("size", [0, -12, math.nan, math.inf, -math.inf])
    def test_size_must_be_positive_and_finite(self, size: float) -> None:
        """When the size is zero, negative or not finite, text_width should raise ValueError.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange
        text = "a"

        # Act
        with pytest.raises(ValueError, match="size must be positive") as raised:
            text_width(text, size)

        # Assert
        assert str(size) in str(raised.value)

    def test_missing_font_file_is_a_clear_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the font folder has no Arial, text_width should raise FontFileError naming it.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange
        monkeypatch.setenv(metrics.FONT_DIR_ENV, str(tmp_path))

        # Act
        with pytest.raises(FontFileError, match=r"arial\.ttf") as raised:
            text_width("a", 12)

        # Assert
        assert metrics.FONT_DIR_ENV in str(raised.value)

    @pytest.mark.parametrize(
        ("content", "reason"),
        [
            (b"", "is not a TrueType font file"),
            (b"\x00\x01\x00\x00\x00", "is cut short or damaged"),
            (b"not a font at all", "is not a TrueType font file"),
        ],
    )
    def test_corrupt_font_file_is_a_clear_error(
        self, content: bytes, reason: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a font file is empty, cut short or no font, text_width should raise FontFileError.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange
        (tmp_path / Face.REGULAR.value).write_bytes(content)
        monkeypatch.setenv(metrics.FONT_DIR_ENV, str(tmp_path))

        # Act
        with pytest.raises(FontFileError, match=r"arial\.ttf") as raised:
            text_width("a", 12)

        # Assert
        assert reason in str(raised.value)

    @pytest.mark.parametrize(
        ("tables", "reason"),
        [
            ([], "has no 'head' table"),
            (["head", "hhea", "hmtx"], "has no 'cmap' table"),
        ],
    )
    def test_font_without_a_needed_table_is_a_clear_error(
        self, tables: list[str], reason: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a font lacks a needed table, text_width should raise FontFileError naming it.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange
        (tmp_path / Face.REGULAR.value).write_bytes(_tiny_font(tables=tables))
        monkeypatch.setenv(metrics.FONT_DIR_ENV, str(tmp_path))

        # Act
        with pytest.raises(FontFileError, match=r"arial\.ttf") as raised:
            text_width("a", 12)

        # Assert
        assert reason in str(raised.value)

    def test_font_without_a_format_4_character_map_is_a_clear_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the character map is not format 4, text_width should raise FontFileError.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange
        (tmp_path / Face.REGULAR.value).write_bytes(_tiny_font(subtable_format=6))
        monkeypatch.setenv(metrics.FONT_DIR_ENV, str(tmp_path))

        # Act
        with pytest.raises(FontFileError, match=r"arial\.ttf") as raised:
            text_width("a", 12)

        # Assert
        assert "format 4 character map" in str(raised.value)

    def test_character_map_offset_outside_the_file_is_a_clear_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the character map's offset is past the end, text_width should raise FontFileError.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange
        (tmp_path / Face.REGULAR.value).write_bytes(_tiny_font(subtable_offset=100_000))
        monkeypatch.setenv(metrics.FONT_DIR_ENV, str(tmp_path))

        # Act
        with pytest.raises(FontFileError, match=r"arial\.ttf") as raised:
            text_width("a", 12)

        # Assert
        assert "lies outside the file" in str(raised.value)

    def test_fonts_are_loaded_once(self, fresh_font_cache: None) -> None:
        """When the same face is measured twice, text_width should read its file once.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange
        texts = ("a", "b")

        # Act
        for text in texts:
            text_width(text, 12, Face.ITALIC)

        # Assert
        assert metrics._load_font.cache_info().misses == 1


class TestSpaceWidth:
    """Tests of space_width."""

    @pytest.mark.parametrize(
        ("size", "face", "expected"),
        [
            (12, Face.REGULAR, 3336),
            (12, Face.BOLD, 3336),
            (10, Face.BOLD, 2780),
            (2, Face.BOLD, 556),
        ],
    )
    def test_space_widths(self, size: float, face: Face, expected: int) -> None:
        """When a space is measured, space_width should give 278 per mille of the size.

        Function under test: :func:`songsheets.metrics.space_width`
        """
        # Arrange
        measured_face = face

        # Act
        width = space_width(size, measured_face)

        # Assert
        assert width == expected
