"""Character positions from the output of Ghostscript's ``txtwrite`` device.

Ghostscript is run with ``-dTextFormat=0 -r7200`` (see `ghostscript.characters`). It then
writes only five kinds of line: ``<page>``, ``</page>``,
``<span bbox=".." font=".." size="..">``, ``</span>`` and
``<char bbox="x0 y x1 y" c=".."/>``. At 7200 dots per inch a unit is 1/100 pt, which is 10
millipoints. The two y values of a character are equal: the baseline, measured down from
the top of the page. Font names carry a six-letter subset prefix (``BAAAAA+``), which is
removed. A character's text is XML: the five named entities and numeric references only,
and a character outside the Basic Multilingual Plane arrives as two UTF-16 halves
(``&#xd834;`` and ``&#xdd2b;``), as two ``<char>`` lines of one span (the second has no
width) or as one value; they are joined into one `Char`. Anything else fails loudly,
naming the line.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from .errors import RenderFailedError

__all__ = ["UNIT_MILLIPOINTS", "Char", "Page", "parse_txtwrite"]

UNIT_MILLIPOINTS = 10
"""Millipoints in one unit of txtwrite output at 7200 dots per inch."""

_SPAN = re.compile(r'<span bbox="[-\d ]+" font="([^"]*)" size="(\d+(?:\.\d+)?)">')
_CHAR = re.compile(r'<char bbox="(-?\d+) (-?\d+) (-?\d+) (-?\d+)" c="([^"]*)"/>')
_SUBSET_PREFIX = re.compile(r"^[A-Z]{6}\+")
_REFERENCE = re.compile(r"&(?:#x([0-9A-Fa-f]+)|#([0-9]+)|([A-Za-z]+));")
_NAMED = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'"}
_HIGH_SURROGATES = range(0xD800, 0xDC00)
_LOW_SURROGATES = range(0xDC00, 0xE000)
_HALVES = range(0xD800, 0xE000)
_LAST_CODE_POINT = 0x10FFFF


@dataclass(frozen=True)
class Char:
    """One character as drawn on the page.

    ``left``, ``right`` and ``baseline`` are millipoints from the page's left and top
    edges. ``font`` is the PDF font name without its subset prefix (``Arial-BoldMT``).
    ``size`` is the size it was drawn at, in points: a 12 pt superscript reads 7.0.
    """

    text: str
    left: int
    right: int
    baseline: int
    font: str
    size: float


@dataclass(frozen=True)
class Page:
    """The characters of one page, in the order Ghostscript wrote them; ``number`` from 1."""

    number: int
    chars: tuple[Char, ...]


def _bad(line: int, what: str) -> RenderFailedError:
    """Return the error for text output Ghostscript wrote that this module does not expect."""
    return RenderFailedError("Ghostscript", None, f"text output line {line}: {what}")


def _code_points(written: str, line: int) -> list[int]:
    """Return the code points of ``written``, an XML attribute value, one per reference.

    UTF-16 halves are still separate here; `_decode` joins them.
    """
    points: list[int] = []
    position = 0
    for match in _REFERENCE.finditer(written):
        points.extend(ord(letter) for letter in written[position : match.start()])
        hexadecimal, decimal, name = match.groups()
        if name is not None:
            if name not in _NAMED:
                raise _bad(line, f"unknown entity &{name};")
            points.append(ord(_NAMED[name]))
        else:
            code = int(hexadecimal, 16) if hexadecimal is not None else int(decimal)
            if not 0 < code <= _LAST_CODE_POINT:
                raise _bad(line, f"{match.group(0)} is not a character")
            points.append(code)
        position = match.end()
    points.extend(ord(letter) for letter in written[position:])
    return points


def _decode(written: str, line: int) -> str:
    """Return the text of a ``c`` attribute: XML entities decoded, UTF-16 halves joined.

    A value that is exactly one UTF-16 half is returned as that half, for the caller to pair
    with the half on the next ``<char>`` line. Raises `RenderFailedError` for an unknown
    entity, a stray ``&`` or a half inside longer text without its partner, so a character
    is never silently replaced by U+FFFD.
    """
    if "&" in _REFERENCE.sub("", written):
        raise _bad(line, f"unknown entity in {written[:20]!r}")
    points = _code_points(written, line)
    if len(points) == 1 and points[0] in _HALVES:
        return chr(points[0])
    text: list[str] = []
    index = 0
    while index < len(points):
        code = points[index]
        if code in _HIGH_SURROGATES:
            following = points[index + 1] if index + 1 < len(points) else None
            if following is None or following not in _LOW_SURROGATES:
                raise _bad(line, f"unpaired surrogate in {written[:20]!r}")
            code = _pair(code, following)
            index += 1
        elif code in _LOW_SURROGATES:
            raise _bad(line, f"unpaired surrogate in {written[:20]!r}")
        text.append(chr(code))
        index += 1
    return "".join(text)


def _pair(high: int, low: int) -> int:
    """Return the code point that the UTF-16 halves ``high`` and ``low`` make together."""
    return 0x10000 + ((high - 0xD800) << 10) + (low - 0xDC00)


def _is_half(text: str, halves: range) -> bool:
    """Return True when ``text`` is exactly one UTF-16 half from ``halves``."""
    return len(text) == 1 and ord(text) in halves


def parse_txtwrite(text: str) -> tuple[Page, ...]:
    """Return the pages and characters in ``txtwrite`` output (``-dTextFormat=0 -r7200``)."""
    pages: list[Page] = []
    chars: list[Char] | None = None
    font: str | None = None
    size: float | None = None
    in_span = False
    first_half: Char | None = None
    number = 0
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        if line == "<page>":
            if chars is not None:
                raise _bad(number, "a page starts inside a page")
            chars = []
        elif line == "</page>":
            if chars is None:
                raise _bad(number, "a page ends that never started")
            if in_span:
                raise _bad(number, "a page ends inside a span")
            pages.append(Page(len(pages) + 1, tuple(chars)))
            chars, font, size = None, None, None
        elif span := _SPAN.fullmatch(line):
            if chars is None:
                raise _bad(number, "a span outside a page")
            if in_span:
                raise _bad(number, "a span starts inside a span")
            in_span = True
            font = _SUBSET_PREFIX.sub("", span.group(1), count=1)
            size = float(span.group(2))
        elif line == "</span>":
            if not in_span:
                raise _bad(number, "a span ends that never started")
            if first_half is not None:
                raise _bad(number, "a surrogate half is not followed by its partner")
            in_span = False
            font, size = None, None
        elif char := _CHAR.fullmatch(line):
            if chars is None:
                raise _bad(number, "a character outside a page")
            if font is None or size is None:
                raise _bad(number, "a character outside a span")
            if char.group(2) != char.group(4):
                raise _bad(number, "a character's two y values differ")
            left, baseline, right = (int(char.group(i)) for i in (1, 2, 3))
            drawn = Char(
                _decode(char.group(5), number),
                left * UNIT_MILLIPOINTS,
                right * UNIT_MILLIPOINTS,
                baseline * UNIT_MILLIPOINTS,
                font,
                size,
            )
            if first_half is not None:
                if (
                    not _is_half(drawn.text, _LOW_SURROGATES)
                    or drawn.baseline != first_half.baseline
                ):
                    raise _bad(number, "a surrogate half is not followed by its partner")
                joined = chr(_pair(ord(first_half.text), ord(drawn.text)))
                chars.append(
                    replace(first_half, text=joined, right=max(first_half.right, drawn.right))
                )
                first_half = None
            elif _is_half(drawn.text, _HIGH_SURROGATES):
                first_half = drawn
            elif _is_half(drawn.text, _LOW_SURROGATES):
                raise _bad(number, "unpaired surrogate: a second half with no first half")
            else:
                chars.append(drawn)
        else:
            raise _bad(number, f"unexpected line {line[:60]!r}")
    if chars is not None:
        raise _bad(number, "the last page never ended")
    return tuple(pages)
