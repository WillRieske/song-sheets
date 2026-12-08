"""Character positions from the output of Ghostscript's ``txtwrite`` device.

Ghostscript is run with ``-dTextFormat=0 -r7200`` (see `ghostscript.characters`). It then
writes only five kinds of line: ``<page>``, ``</page>``,
``<span bbox=".." font=".." size="..">``, ``</span>`` and
``<char bbox="x0 y x1 y" c=".."/>``. At 7200 dots per inch a unit is 1/100 pt, which is 10
millipoints. The two y values of a character are equal: the baseline, measured down from
the top of the page. Font names carry a six-letter subset prefix (``BAAAAA+``), which is
removed. Anything else fails loudly, naming the line.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

from .errors import RenderFailedError

__all__ = ["UNIT_MILLIPOINTS", "Char", "Page", "parse_txtwrite"]

UNIT_MILLIPOINTS = 10
"""Millipoints in one unit of txtwrite output at 7200 dots per inch."""

_SPAN = re.compile(r'<span bbox="[-\d ]+" font="([^"]*)" size="(\d+(?:\.\d+)?)">')
_CHAR = re.compile(r'<char bbox="(-?\d+) (-?\d+) (-?\d+) (-?\d+)" c="([^"]*)"/>')
_SUBSET_PREFIX = re.compile(r"^[A-Z]{6}\+")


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


def parse_txtwrite(text: str) -> tuple[Page, ...]:
    """Return the pages and characters in ``txtwrite`` output (``-dTextFormat=0 -r7200``)."""
    pages: list[Page] = []
    chars: list[Char] | None = None
    font: str | None = None
    size: float | None = None
    in_span = False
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
            in_span = False
            font, size = None, None
        elif char := _CHAR.fullmatch(line):
            if chars is None:
                raise _bad(number, "a character outside a page")
            if font is None or size is None:
                raise _bad(number, "a character outside a span")
            left, baseline, right = (int(char.group(i)) for i in (1, 2, 3))
            chars.append(
                Char(
                    html.unescape(char.group(5)),
                    left * UNIT_MILLIPOINTS,
                    right * UNIT_MILLIPOINTS,
                    baseline * UNIT_MILLIPOINTS,
                    font,
                    size,
                )
            )
        else:
            raise _bad(number, f"unexpected line {line[:60]!r}")
    if chars is not None:
        raise _bad(number, "the last page never ended")
    return tuple(pages)
