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

DEFAULT_FONT_DIR = Path("C:/Windows/Fonts")
"""Where Windows keeps its fonts."""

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
    """A character has no width: it is not in the Basic Multilingual Plane of either font.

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
            f"no width for {self.char!a} (U+{ord(self.char):04X}): not in the Basic "
            f"Multilingual Plane of Arial or Segoe UI Symbol"
        )


def _font_dir() -> Path:
    """Return the folder to read fonts from: the environment override, else Windows' own."""
    override = os.environ.get(FONT_DIR_ENV)
    return Path(override) if override else DEFAULT_FONT_DIR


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
    try:
        return _parse_widths(data, path)
    except (struct.error, IndexError) as error:
        raise FontFileError(f"{path} is cut short or damaged: {error}") from error


def _parse_widths(data: bytes, path: Path) -> dict[int, int]:
    """Return code point -> per-mille advance from the bytes of a TrueType file."""
    (table_count,) = struct.unpack_from(">H", data, 4)
    tables: dict[str, int] = {}
    for index in range(table_count):
        tag, _checksum, offset, _length = struct.unpack_from(">4sIII", data, 12 + 16 * index)
        tables[tag.decode("latin-1")] = offset
    for needed in ("head", "hhea", "hmtx", "cmap"):
        if needed not in tables:
            raise FontFileError(f"{path} has no '{needed}' table; it is not a TrueType font")
    (units_per_em,) = struct.unpack_from(">H", data, tables["head"] + 18)
    (metric_count,) = struct.unpack_from(">H", data, tables["hhea"] + 34)
    hmtx = tables["hmtx"]
    advances = [
        struct.unpack_from(">H", data, hmtx + 4 * index)[0] for index in range(metric_count)
    ]
    cmap = tables["cmap"]
    (subtable_count,) = struct.unpack_from(">H", data, cmap + 2)
    subtable = -1
    for index in range(subtable_count):
        platform, encoding, offset = struct.unpack_from(">HHI", data, cmap + 4 + 8 * index)
        if (platform, encoding) == (3, 1):
            subtable = cmap + offset
    if subtable >= 0 and subtable + 6 > len(data):
        raise FontFileError(f"{path} is damaged: its character map lies outside the file")
    if subtable < 0 or struct.unpack_from(">H", data, subtable)[0] != 4:
        raise FontFileError(f"{path} has no Windows Unicode format 4 character map")
    (segment_bytes,) = struct.unpack_from(">H", data, subtable + 6)
    segments = segment_bytes // 2
    ends = struct.unpack_from(f">{segments}H", data, subtable + 14)
    starts = struct.unpack_from(f">{segments}H", data, subtable + 16 + segment_bytes)
    deltas = struct.unpack_from(f">{segments}h", data, subtable + 16 + 2 * segment_bytes)
    range_base = subtable + 16 + 3 * segment_bytes
    range_offsets = struct.unpack_from(f">{segments}H", data, range_base)
    widths: dict[int, int] = {}
    for index in range(segments):
        for code in range(starts[index], ends[index] + 1):
            if code == 0xFFFF:
                continue
            if range_offsets[index] == 0:
                glyph = (code + deltas[index]) & 0xFFFF
            else:
                position = (
                    range_base + 2 * index + range_offsets[index] + 2 * (code - starts[index])
                )
                (raw,) = struct.unpack_from(">H", data, position)
                glyph = (raw + deltas[index]) & 0xFFFF if raw else 0
            if glyph:
                widths[code] = _permille(advances[min(glyph, metric_count - 1)], units_per_em)
    return widths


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
        ValueError: ``size_pt`` is not positive and finite.
        UnknownCharacterError: a character is in neither font.
        FontFileError: a font file is missing or unreadable.

    """
    if not (math.isfinite(size_pt) and size_pt > 0):
        raise ValueError(f"size must be positive and finite, got {size_pt}")
    size_millipoints = round(size_pt * 1000)
    percent = SUPERSCRIPT_WIDTH_PERCENT if superscript else 100
    font_dir = _font_dir()
    primary = _load_font(font_dir / face.value)
    total = 0
    for char in text:
        permille = primary.get(ord(char))
        if permille is None:
            permille = _load_font(font_dir / SYMBOL_FONT_FILE).get(ord(char))
        if permille is None:
            raise UnknownCharacterError(char)
        total += _scaled(permille, size_millipoints, percent)
    return total


def space_width(size_pt: float, face: Face = Face.REGULAR) -> int:
    """Return the width of one space in millipoints at ``size_pt`` in the given face."""
    return text_width(" ", size_pt, face)
