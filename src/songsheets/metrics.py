"""Character widths read from the Windows font files, with the standard library only.

Widths are integers in millipoints. A character's width in a font is its advance in
per-mille of an em, rounded once to a whole number (a space in Arial is 569/2048 em, which is
277.8 per mille and rounds to 278), then multiplied by the size. Rounding per mille first
makes the numbers the rules document gives (a space is 3.336 pt at 12 pt) come out exactly.
"""

from __future__ import annotations

import enum
import functools
import math
import os
import struct
from pathlib import Path

from songsheets.profile import SUPERSCRIPT_WIDTH_PERCENT

FONT_DIR_ENV = "SONGSHEETS_FONT_DIR"
"""Environment variable that overrides the folder the font files are read from."""


SYMBOL_FONT_FILE = "seguisym.ttf"
"""Segoe UI Symbol: measures any character Arial lacks, such as the flat sign U+266D."""


class Face(enum.Enum):
    """The four Arial faces, each valued with the file it is read from."""

    REGULAR = "arial.ttf"
    BOLD = "arialbd.ttf"
    ITALIC = "ariali.ttf"
    BOLD_ITALIC = "arialbi.ttf"


class FontFileError(OSError):
    """A font file is missing or is not a TrueType file this module can read."""


class UnknownCharacterError(ValueError):
    """A character has no width: neither Arial nor Segoe UI Symbol has it.

    Only code points up to U+FFFF are read (the fonts' format 4 character maps), so a character
    above U+FFFF is reported here even if Segoe UI Symbol has it. The caller adds where it was
    found (the song and line); this error carries the character.
    """

    def __init__(self, char: str) -> None:
        """Remember ``char``; its one argument keeps the error copyable and picklable."""
        super().__init__(char)
        self.char = char

    def __str__(self) -> str:
        """Name the character by code point, in plain ASCII, so any console can print it."""
        return (
            f"no width for {self.char!a} (U+{ord(self.char):04X}): not in Arial or Segoe UI "
            f"Symbol (only characters up to U+FFFF are read)"
        )


def _font_dir() -> Path:
    """Return the folder to read fonts from: the environment override, else Windows' own.

    Windows' own is ``Fonts`` under ``%SYSTEMROOT%``, so a Windows installed on another drive
    works; ``C:/Windows`` is used only when ``SYSTEMROOT`` is not set.
    """
    override = os.environ.get(FONT_DIR_ENV)
    if override:
        return Path(override)
    return Path(os.environ.get("SYSTEMROOT", "C:/Windows")) / "Fonts"


def _permille(advance: int, units_per_em: int) -> int:
    """Convert a font-unit advance to per-mille of an em, rounded half up."""
    return (advance * 2000 + units_per_em) // (2 * units_per_em)


@functools.cache
def _load_font(path: Path) -> dict[int, int]:
    """Read a TrueType file and return code point -> advance in per-mille of an em.

    Parses the ``head``, ``hhea``, ``hmtx`` and ``cmap`` tables (Windows Unicode BMP,
    format 4). Cached, so each file is read once per process. Code points above U+FFFF are
    not covered.

    Raises:
        FontFileError: the file is missing, is not TrueType, or is cut short.

    """
    try:
        data = path.read_bytes()
    except OSError as error:
        raise FontFileError(
            f"cannot read font file {path}: {error}. Set {FONT_DIR_ENV} to the folder that "
            f"holds Arial and Segoe UI Symbol."
        ) from error
    if data[:4] not in (b"\x00\x01\x00\x00", b"true"):
        raise FontFileError(f"{path} is not a TrueType font file")
    # Every list index in the parser is guarded first (a metric count of 0, a segment count of
    # 0 and a glyph past the last metric are handled), so a short read is always a
    # struct.error; an IndexError would be a bug here, not a damaged file.
    try:
        return _parse_widths(data, path)
    except struct.error as error:
        raise _damaged(path, str(error)) from error


def _damaged(path: Path, why: str) -> FontFileError:
    """Return the error for a font file that is cut short or damaged, saying why."""
    return FontFileError(f"{path} is cut short or damaged: {why}")


_MINIMUM_TABLE_LENGTH = {"head": 54, "hhea": 36, "hmtx": 0, "cmap": 4}
"""The tables the parser needs, each with the least length it can read from."""


def _read_directory(data: bytes, path: Path) -> dict[str, tuple[int, int]]:
    """Return table tag -> (offset, length) for the four tables the parser needs.

    Raises:
        FontFileError: a needed table is missing or lies outside the file.

    """
    (table_count,) = struct.unpack_from(">H", data, 4)
    tables: dict[str, tuple[int, int]] = {}
    for index in range(table_count):
        tag, _checksum, offset, length = struct.unpack_from(">4sIII", data, 12 + 16 * index)
        tables[tag.decode("latin-1")] = (offset, length)
    for needed, minimum in _MINIMUM_TABLE_LENGTH.items():
        if needed not in tables:
            raise FontFileError(f"{path} has no '{needed}' table; it is not a TrueType font")
        offset, length = tables[needed]
        if offset + length > len(data):
            raise _damaged(path, f"its '{needed}' table lies outside the file")
        if length < minimum:
            raise _damaged(path, f"its '{needed}' table is too short")
    return tables


def _read_advances(data: bytes, path: Path, tables: dict[str, tuple[int, int]]) -> list[int]:
    """Return the advance width of each horizontal metric, in font units.

    Raises:
        FontFileError: there is no metric, or the metrics do not fit in the ``hmtx`` table.

    """
    (metric_count,) = struct.unpack_from(">H", data, tables["hhea"][0] + 34)
    hmtx, hmtx_length = tables["hmtx"]
    if metric_count == 0:
        raise _damaged(path, "it has no horizontal metrics")
    if 4 * metric_count > hmtx_length:
        raise _damaged(path, "its horizontal metrics do not fit in the 'hmtx' table")
    pairs = struct.unpack_from(f">{2 * metric_count}H", data, hmtx)
    return list(pairs[::2])


def _read_glyph_map(
    data: bytes, path: Path, tables: dict[str, tuple[int, int]]
) -> list[tuple[int, int]]:
    """Return ``(code point, glyph index)`` for each character the Windows Unicode map covers.

    Reads the format 4 subtable. The U+FFFF end mark and glyph 0 (the missing glyph) are left
    out. The segments must ascend without overlap and end at U+FFFF, and every read must stay
    inside the ``cmap`` table, so the work is bounded by 65,535 code points however damaged
    the file is.

    Raises:
        FontFileError: there is no such map, or it is out of order or outside its table.

    """
    cmap, cmap_length = tables["cmap"]
    cmap_end = cmap + cmap_length
    (subtable_count,) = struct.unpack_from(">H", data, cmap + 2)
    subtable = -1
    for index in range(subtable_count):
        platform, encoding, offset = struct.unpack_from(">HHI", data, cmap + 4 + 8 * index)
        if (platform, encoding) == (3, 1):
            subtable = cmap + offset
    if subtable >= 0 and subtable + 6 > min(len(data), cmap_end):
        raise _damaged(path, "its character map lies outside the file")
    if subtable < 0 or struct.unpack_from(">H", data, subtable)[0] != 4:
        raise FontFileError(f"{path} has no Windows Unicode format 4 character map")
    (segment_bytes,) = struct.unpack_from(">H", data, subtable + 6)
    segments = segment_bytes // 2
    range_base = subtable + 16 + 3 * segment_bytes
    if segment_bytes % 2 or segments == 0 or range_base + segment_bytes > cmap_end:
        raise _damaged(path, "its character map segments do not fit in the 'cmap' table")
    ends = struct.unpack_from(f">{segments}H", data, subtable + 14)
    starts = struct.unpack_from(f">{segments}H", data, subtable + 16 + segment_bytes)
    deltas = struct.unpack_from(f">{segments}h", data, subtable + 16 + 2 * segment_bytes)
    range_offsets = struct.unpack_from(f">{segments}H", data, range_base)
    if ends[-1] != 0xFFFF:
        raise _damaged(path, "its last character map segment does not end at U+FFFF")
    glyphs: list[tuple[int, int]] = []
    previous_end = -1
    for index in range(segments):
        start, end = starts[index], ends[index]
        if end < start or start <= previous_end:
            raise _damaged(path, "its character map segments are not in ascending order")
        previous_end = end
        for code in range(start, end + 1):
            if code == 0xFFFF:
                continue
            if range_offsets[index] == 0:
                glyph = (code + deltas[index]) & 0xFFFF
            else:
                position = (
                    range_base + 2 * index + range_offsets[index] + 2 * (code - starts[index])
                )
                if position + 2 > cmap_end:
                    raise _damaged(path, "its character map reads past the 'cmap' table")
                (raw,) = struct.unpack_from(">H", data, position)
                glyph = (raw + deltas[index]) & 0xFFFF if raw else 0
            if glyph:
                glyphs.append((code, glyph))
    return glyphs


def _parse_widths(data: bytes, path: Path) -> dict[int, int]:
    """Return code point -> per-mille advance from the bytes of a TrueType file."""
    tables = _read_directory(data, path)
    (units_per_em,) = struct.unpack_from(">H", data, tables["head"][0] + 18)
    if units_per_em == 0:
        raise _damaged(path, "its units per em is 0")
    advances = _read_advances(data, path, tables)
    last_metric = len(advances) - 1
    return {
        code: _permille(advances[min(glyph, last_metric)], units_per_em)
        for code, glyph in _read_glyph_map(data, path, tables)
    }


def _scaled(permille: int, size_millipoints: int, percent: int) -> int:
    """Return ``permille`` of an em at the given size, times ``percent``/100, rounded half up."""
    return (permille * size_millipoints * percent + 50_000) // 100_000


def text_width(
    text: str, size_pt: float, face: Face = Face.REGULAR, *, superscript: bool = False
) -> int:
    """Return the width of ``text`` in millipoints at ``size_pt`` in the given Arial face.

    Each character is measured from the face's own font file, rounded to a whole millipoint
    (half up), and the results are added. A character Arial lacks is measured from Segoe UI
    Symbol (regular, whatever the face). ``superscript`` takes 65% of full size per character
    (``SUPERSCRIPT_WIDTH_PERCENT``).

    Raises:
        ValueError: ``size_pt`` is not positive and finite, or is under one millipoint.
        UnknownCharacterError: a character is in neither font.
        FontFileError: a font file is missing or unreadable.

    """
    if not (math.isfinite(size_pt) and size_pt > 0):
        raise ValueError(f"size must be positive and finite, got {size_pt}")
    if not math.isfinite(size_pt * 1000):
        raise ValueError(f"size must be positive and finite, got {size_pt}")
    size_millipoints = round(size_pt * 1000)
    if size_millipoints < 1:
        raise ValueError(f"size must be at least one millipoint (0.001 pt), got {size_pt}")
    percent = SUPERSCRIPT_WIDTH_PERCENT if superscript else 100
    font_dir = _font_dir()
    primary = _load_font(font_dir / face.value)
    symbols: dict[int, int] | None = None
    total = 0
    for char in text:
        permille = primary.get(ord(char))
        if permille is None:
            if symbols is None:
                symbols = _load_font(font_dir / SYMBOL_FONT_FILE)
            permille = symbols.get(ord(char))
        if permille is None:
            raise UnknownCharacterError(char)
        total += _scaled(permille, size_millipoints, percent)
    return total


def space_width(size_pt: float, face: Face = Face.REGULAR) -> int:
    """Return the width of one space in millipoints at ``size_pt`` in the given face."""
    return text_width(" ", size_pt, face)
