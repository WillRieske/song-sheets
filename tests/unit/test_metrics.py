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


Segment = tuple[int, int, int, int]
"""A format 4 segment: first code, last code, glyph delta, glyph range offset."""

TERMINAL: Segment = (0xFFFF, 0xFFFF, 2, 0)
"""The segment that ends every format 4 map. Its delta would give U+FFFF glyph 1."""


def _mapped(code: int, glyph: int) -> list[Segment]:
    """Return segments that map ``code`` to ``glyph`` (by delta), then the terminal one."""
    return [(code, code, glyph - code, 0), TERMINAL]


def _tiny_font(
    *,
    tables: list[str] | None = None,
    subtable_format: int = 4,
    subtable_offset: int = 12,
    units_per_em: int = 2048,
    advances: tuple[int, ...] = (569,),
    metric_count: int | None = None,
    segments: list[Segment] | None = None,
    glyph_array: tuple[int, ...] = (),
    segment_bytes: int | None = None,
    padding: bytes = b"",
    lengths: dict[str, int] | None = None,
) -> bytes:
    """Build a minimal TrueType byte string with just enough structure for the parser.

    ``tables`` names the tables to include (default all four needed). ``advances`` are the
    advance widths of the ``hmtx`` table, of which ``metric_count`` (default all) are declared.
    The character map has one Windows Unicode record pointing at ``subtable_offset``. With
    ``segments`` the subtable is a real format 4 map (``glyph_array`` follows its offsets, and
    ``segment_bytes`` overrides the declared segment count times two); without, it is a stub
    of the given ``subtable_format``. ``padding`` is added to the end of the ``cmap`` table
    and ``lengths`` overrides the directory length of named tables.
    """
    names = tables if tables is not None else ["head", "hhea", "hmtx", "cmap"]
    if segments is None:
        subtable = struct.pack(">H", subtable_format) + bytes(20)
    else:
        count = len(segments)
        subtable = struct.pack(">HHHH", subtable_format, 0, 0, segment_bytes or 2 * count)
        subtable += bytes(6)
        subtable += struct.pack(f">{count}H", *(segment[1] for segment in segments)) + bytes(2)
        subtable += struct.pack(f">{count}H", *(segment[0] for segment in segments))
        subtable += struct.pack(f">{count}h", *(segment[2] for segment in segments))
        subtable += struct.pack(f">{count}H", *(segment[3] for segment in segments))
        subtable += struct.pack(f">{len(glyph_array)}H", *glyph_array)
    declared = len(advances) if metric_count is None else metric_count
    bodies = {
        "head": bytes(18) + struct.pack(">H", units_per_em) + bytes(34),
        "hhea": bytes(34) + struct.pack(">H", declared),
        "hmtx": b"".join(struct.pack(">Hh", advance, 0) for advance in advances),
        "cmap": struct.pack(">HHHHI", 0, 1, 3, 1, subtable_offset) + subtable + padding,
    }
    directory = b""
    body = b""
    start = 12 + 16 * len(names)
    for name in names:
        length = (lengths or {}).get(name, len(bodies[name]))
        directory += struct.pack(">4sIII", name.encode("ascii"), 0, start + len(body), length)
        body += bodies[name]
    header = b"\x00\x01\x00\x00" + struct.pack(">HHHH", len(names), 0, 0, 0)
    return header + directory + body


def _install_fonts(folder: Path, monkeypatch: pytest.MonkeyPatch, **fonts: bytes) -> None:
    """Write each ``name=bytes`` pair as ``<name>.ttf`` in ``folder`` and read fonts from it.

    Names are Arial's ``arial``, ``arialbd``, ``ariali``, ``arialbi`` and Segoe's ``seguisym``.
    """
    for name, content in fonts.items():
        (folder / f"{name}.ttf").write_bytes(content)
    monkeypatch.setenv(metrics.FONT_DIR_ENV, str(folder))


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

    @pytest.mark.parametrize("size", [0, -12, math.nan, math.inf, -math.inf, 1e306])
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

    @pytest.mark.parametrize("size", [0.0004, 0.0005])
    def test_size_under_one_millipoint_is_an_error(self, size: float) -> None:
        """When the size rounds to zero millipoints, text_width should raise ValueError.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange
        text = "abc"

        # Act
        with pytest.raises(ValueError, match="at least one millipoint") as raised:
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

    @pytest.mark.parametrize(
        ("font", "reason"),
        [
            pytest.param(
                _tiny_font(units_per_em=0, segments=_mapped(0x61, 1)),
                "units per em is 0",
                id="units-per-em-0",
            ),
            pytest.param(
                _tiny_font(advances=(), segments=_mapped(0x61, 1)),
                "no horizontal metrics",
                id="no-metrics",
            ),
            pytest.param(
                _tiny_font(metric_count=65535, segments=_mapped(0x61, 1)),
                "do not fit in the 'hmtx' table",
                id="more-metrics-than-the-table-holds",
            ),
            pytest.param(
                _tiny_font(segments=_mapped(0x61, 1), lengths={"cmap": 1_000_000}),
                "'cmap' table lies outside the file",
                id="table-longer-than-the-file",
            ),
            pytest.param(
                _tiny_font(segments=[(0x62, 0x61, 0, 0), TERMINAL]),
                "not in ascending order",
                id="segment-ends-before-it-starts",
            ),
            pytest.param(
                _tiny_font(segments=[(0x61, 0x62, 0, 0), (0x61, 0x61, 0, 0), TERMINAL]),
                "not in ascending order",
                id="segments-overlap",
            ),
            pytest.param(
                _tiny_font(segments=[(0x70, 0x71, 0, 0), (0x61, 0x62, 0, 0), TERMINAL]),
                "not in ascending order",
                id="segments-descend",
            ),
            pytest.param(
                _tiny_font(segments=[(0x61, 0x61, 0, 0)]),
                "does not end at U+FFFF",
                id="no-terminal-segment",
            ),
            pytest.param(
                _tiny_font(segments=_mapped(0x61, 1), segment_bytes=3),
                "do not fit in the 'cmap' table",
                id="odd-segment-bytes",
            ),
            pytest.param(
                _tiny_font(segments=[(0x61, 0x61, 0, 500), TERMINAL]),
                "reads past the 'cmap' table",
                id="glyph-array-offset-past-the-table",
            ),
            pytest.param(
                _tiny_font(
                    segments=_mapped(0x61, 1), segment_bytes=0xFFFE, padding=b"\xff" * 400_000
                ),
                "not in ascending order",
                id="32767-segments-of-garbage-do-not-hang",
            ),
            pytest.param(
                _tiny_font(segments=_mapped(0x61, 1), segment_bytes=0xFFFE, padding=bytes(400_000)),
                "does not end at U+FFFF",
                id="32767-empty-segments-do-not-hang",
            ),
            pytest.param(
                _tiny_font(units_per_em=1000, lengths={"head": 10}, segments=_mapped(0x61, 1)),
                "'head' table is too short",
                id="head-too-short",
            ),
            pytest.param(
                _tiny_font(lengths={"hhea": 20}, segments=_mapped(0x61, 1)),
                "'hhea' table is too short",
                id="hhea-too-short",
            ),
            pytest.param(
                _tiny_font(lengths={"cmap": 2}, segments=_mapped(0x61, 1)),
                "'cmap' table is too short",
                id="cmap-too-short",
            ),
            pytest.param(
                _tiny_font(
                    tables=["cmap", "head", "hhea", "hmtx"],
                    segments=_mapped(0x61, 1),
                    segment_bytes=20,
                ),
                "segments do not fit in the 'cmap' table",
                id="segment-arrays-run-past-cmap-into-other-tables",
            ),
            pytest.param(
                _tiny_font(segments=[]),
                "segments do not fit in the 'cmap' table",
                id="no-segments",
            ),
        ],
    )
    def test_damaged_font_is_a_clear_error_and_never_hangs(
        self, font: bytes, reason: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a font file is damaged inside, text_width should raise FontFileError at once.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange
        _install_fonts(tmp_path, monkeypatch, arial=font)

        # Act
        with pytest.raises(FontFileError, match=r"arial\.ttf") as raised:
            text_width("a", 12)

        # Assert
        assert reason in str(raised.value)

    @pytest.mark.parametrize(
        ("units_per_em", "advance", "size", "expected"),
        [
            (1000, 500, 12, 6000),
            (1024, 512, 10, 5000),
            (2000, 5, 1, 3),
            (2000, 1, 1, 1),
            (2000, 7, 1, 4),
        ],
    )
    def test_advance_is_rounded_to_per_mille_half_up(
        self,
        units_per_em: int,
        advance: int,
        size: float,
        expected: int,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """When a font does not use 2048 units per em, text_width should round per mille half up.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange: 2000 units per em makes 1 unit half a per mille, so 5 units is 2.5 (to 3),
        # 1 unit is 0.5 (to 1) and 7 units is 3.5 (to 4); banker's rounding would give 2, 0, 4.
        font = _tiny_font(
            units_per_em=units_per_em, advances=(0, advance), segments=_mapped(0x61, 1)
        )
        _install_fonts(tmp_path, monkeypatch, arial=font)

        # Act
        width = text_width("a", size)

        # Assert
        assert width == expected

    def test_superscript_tie_is_rounded_half_up(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a superscript width is exactly half a millipoint, text_width should round up.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange: 1 per mille at 10 pt is 10 millipoints; 65% of that is 6.5, which becomes 7.
        font = _tiny_font(units_per_em=1000, advances=(0, 1), segments=_mapped(0x61, 1))
        _install_fonts(tmp_path, monkeypatch, arial=font)

        # Act
        width = text_width("a", 10, superscript=True)

        # Assert
        assert width == 7

    def test_a_glyph_past_the_last_metric_uses_the_last_advance(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a glyph has no metric of its own, text_width should use the last advance.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange: two metrics (glyphs 0 and 1) but the character maps to glyph 9.
        font = _tiny_font(units_per_em=1000, advances=(0, 700), segments=_mapped(0x61, 9))
        _install_fonts(tmp_path, monkeypatch, arial=font)

        # Act
        width = text_width("a", 1)

        # Assert
        assert width == 700

    def test_a_character_mapped_to_glyph_0_has_no_width(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a character maps to the missing glyph, text_width should treat it as unknown.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange
        font = _tiny_font(units_per_em=1000, advances=(900, 700), segments=_mapped(0x61, 0))
        _install_fonts(tmp_path, monkeypatch, arial=font, seguisym=font)

        # Act
        with pytest.raises(UnknownCharacterError) as raised:
            text_width("a", 12)

        # Assert
        assert raised.value.char == "a"

    def test_the_terminal_segment_is_not_a_character(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When U+FFFF is measured, text_width should not read it from the end mark.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange: the terminal segment's delta would map U+FFFF to glyph 1 if it were read.
        font = _tiny_font(units_per_em=1000, advances=(0, 700), segments=_mapped(0x61, 1))
        _install_fonts(tmp_path, monkeypatch, arial=font, seguisym=font)

        # Act
        with pytest.raises(UnknownCharacterError) as raised:
            text_width(chr(0xFFFF), 12)

        # Assert
        assert raised.value.char == chr(0xFFFF)

    def test_a_segment_with_a_range_offset_reads_the_glyph_array(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a segment has a range offset, text_width should read each glyph from the array.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange: with two segments the array starts 4 bytes after the first offset; its
        # entries 2 and 0 map a to glyph 2 and b to the missing glyph.
        font = _tiny_font(
            units_per_em=1000,
            advances=(0, 300, 800),
            segments=[(0x61, 0x62, 0, 4), TERMINAL],
            glyph_array=(2, 0),
        )
        _install_fonts(tmp_path, monkeypatch, arial=font, seguisym=font)

        # Act
        width = text_width("a", 1)
        with pytest.raises(UnknownCharacterError):
            text_width("b", 1)

        # Assert
        assert width == 800

    def test_a_glyph_array_entry_is_shifted_by_the_segment_delta(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a segment has a range offset and a delta, text_width should add the delta.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange: the array entry 1 plus the delta 1 is glyph 2, not glyph 1.
        font = _tiny_font(
            units_per_em=1000,
            advances=(0, 300, 800),
            segments=[(0x61, 0x61, 1, 4), TERMINAL],
            glyph_array=(1,),
        )
        _install_fonts(tmp_path, monkeypatch, arial=font)

        # Act
        width = text_width("a", 1)

        # Assert
        assert width == 800

    def test_a_character_above_ffff_is_unknown_even_in_segoe_ui_symbol(self) -> None:
        """When a character above U+FFFF is measured, text_width should raise and say why.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange: U+1D12B is in Segoe UI Symbol, but only the Basic Multilingual Plane is read.
        double_flat = chr(0x1D12B)

        # Act
        with pytest.raises(UnknownCharacterError) as raised:
            text_width(double_flat, 12)

        # Assert
        assert raised.value.char == double_flat
        assert "only characters up to U+FFFF are read" in str(raised.value)

    @pytest.mark.parametrize("char", [chr(0x378), "\t", chr(0x1D12B)])
    def test_unknown_character_message_does_not_blame_the_plane(self, char: str) -> None:
        """When a character is unknown, UnknownCharacterError should name both fonts and U+FFFF.

        Function under test: :class:`songsheets.metrics.UnknownCharacterError`
        """
        # Arrange
        error = UnknownCharacterError(char)

        # Act
        message = str(error)

        # Assert
        assert "not in Arial or Segoe UI Symbol" in message
        assert "up to U+FFFF" in message
        assert "Basic Multilingual Plane" not in message

    def test_segoe_ui_symbol_missing_is_a_clear_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When Arial lacks a character and seguisym.ttf is absent, text_width should say so.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange
        font = _tiny_font(units_per_em=1000, advances=(0, 700), segments=_mapped(0x61, 1))
        _install_fonts(tmp_path, monkeypatch, arial=font)

        # Act
        with pytest.raises(FontFileError, match=r"seguisym\.ttf") as raised:
            text_width("b", 12)

        # Assert
        assert metrics.FONT_DIR_ENV in str(raised.value)

    def test_segoe_ui_symbol_is_not_read_when_arial_has_every_character(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When Arial has every character, text_width should not need seguisym.ttf.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange
        font = _tiny_font(units_per_em=1000, advances=(0, 700), segments=_mapped(0x61, 1))
        _install_fonts(tmp_path, monkeypatch, arial=font)

        # Act
        width = text_width("aa", 1)

        # Assert
        assert width == 1400

    def test_superscript_applies_to_a_segoe_ui_symbol_character(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a superscript character comes from Segoe UI Symbol, text_width should scale it.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange: the symbol font gives the flat sign 1 per mille: 10 millipoints at 10 pt.
        arial = _tiny_font(units_per_em=1000, advances=(0, 700), segments=_mapped(0x61, 1))
        symbols = _tiny_font(units_per_em=1000, advances=(0, 1), segments=_mapped(0x266D, 1))
        _install_fonts(tmp_path, monkeypatch, arial=arial, seguisym=symbols)

        # Act
        width = text_width(chr(0x266D), 10, superscript=True)

        # Assert
        assert width == 7

    @pytest.mark.parametrize("face", [Face.BOLD, Face.ITALIC, Face.BOLD_ITALIC])
    def test_symbols_come_from_regular_segoe_in_every_face(
        self, face: Face, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When a bold or italic face lacks a character, text_width should use Segoe UI Symbol.

        Function under test: :func:`songsheets.metrics.text_width`
        """
        # Arrange: only the named face and seguisym.ttf exist; there is no Segoe bold or italic.
        arial = _tiny_font(units_per_em=1000, advances=(0, 700), segments=_mapped(0x61, 1))
        symbols = _tiny_font(units_per_em=1000, advances=(0, 450), segments=_mapped(0x266D, 1))
        _install_fonts(tmp_path, monkeypatch, seguisym=symbols)
        (tmp_path / face.value).write_bytes(arial)

        # Act
        width = text_width(chr(0x266D), 1, face)

        # Assert
        assert width == 450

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


class TestFontDir:
    """Tests of the font folder choice."""

    def test_the_override_wins(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """When SONGSHEETS_FONT_DIR is set, _font_dir should return it.

        Function under test: :func:`songsheets.metrics._font_dir`
        """
        # Arrange
        monkeypatch.setenv(metrics.FONT_DIR_ENV, str(tmp_path))

        # Act
        folder = metrics._font_dir()

        # Assert
        assert folder == tmp_path

    def test_default_is_fonts_under_the_system_root(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When Windows is not on C:, _font_dir should use the Fonts folder under SYSTEMROOT.

        Function under test: :func:`songsheets.metrics._font_dir`
        """
        # Arrange
        monkeypatch.delenv(metrics.FONT_DIR_ENV, raising=False)
        monkeypatch.setenv("SYSTEMROOT", str(tmp_path / "Win"))

        # Act
        folder = metrics._font_dir()

        # Assert
        assert folder == tmp_path / "Win" / "Fonts"

    def test_default_without_a_system_root_is_c_windows(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When SYSTEMROOT is not set, _font_dir should fall back to C:/Windows/Fonts.

        Function under test: :func:`songsheets.metrics._font_dir`
        """
        # Arrange
        monkeypatch.delenv(metrics.FONT_DIR_ENV, raising=False)
        monkeypatch.delenv("SYSTEMROOT", raising=False)

        # Act
        folder = metrics._font_dir()

        # Assert
        assert folder == Path("C:/Windows/Fonts")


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
