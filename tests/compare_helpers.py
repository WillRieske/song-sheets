"""Helpers for the compare tests: draw a document's characters without a renderer."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from songsheets.compose.text import run_width
from songsheets.docx_io import Document, Run, read_docx, to_bytes
from songsheets.metrics import Face, text_width
from songsheets.profile import TWIPS_TO_MILLIPOINTS
from songsheets.render.positions import Char, Page

__all__ = [
    "CHORD_LINE",
    "COLUMN_PITCH",
    "FINE",
    "LINE_HEIGHT",
    "SPACE",
    "drawn",
    "last_chord_moved",
]

LINE_HEIGHT = 14_000
"""How far apart the helper draws two lines, in millipoints."""

COLUMN_PITCH = 295_200
"""From one column's left edge to the next on the house page, in millipoints: a 288 pt
column and a 7.2 pt gap."""

SPACE = text_width(" ", 12.0, Face.BOLD)
"""The width of one bold 12 pt space in millipoints: how far one more space moves a chord."""

FINE = text_width(" ", 2.0, Face.BOLD)
"""The width of one bold 2 pt space in millipoints: the finest step a hand-made chart uses."""

CHORD_LINE = 5
"""The index of the keyed sample's first chord line, which ends ``G/B   C``."""


def drawn(
    document: Document, *, second_column_from: int | None = None, pitch: int = COLUMN_PITCH
) -> tuple[Page, ...]:
    """Return one page holding every character of ``document`` where a renderer would draw it.

    Each line starts at its column's left edge, and each character is as wide as the font
    files say (``compose``'s widths). Spaces are drawn too, as Ghostscript reports them.
    Lines from index ``second_column_from`` on (counted from 0 over every line, empty ones
    too) are drawn in the second column, ``pitch`` millipoints to the right of the first, as when
    the text runs over into it.
    """
    first = document.page.margin_left * TWIPS_TO_MILLIPOINTS
    chars: list[Char] = []
    index = 0
    for paragraph in document.paragraphs:
        for line in paragraph.lines:
            second = second_column_from is not None and index >= second_column_from
            x = first + (pitch if second else 0)
            for run in line.runs:
                for character in run.text:
                    width = run_width(replace(run, text=character))
                    chars.append(
                        Char(character, x, x + width, (index + 1) * LINE_HEIGHT, run.font, run.size)
                    )
                    x += width
            index += 1
    return (Page(1, tuple(chars)),)


def last_chord_moved(source: Path, target: Path, *, fine: bool = False) -> Path:
    """Write ``source`` as ``target`` with the first chord line's last chord moved further right.

    By one bold space (3.34 pt), or with ``fine`` by one 2 pt bold space (0.56 pt). The
    runs it builds keep the font and every other attribute of the run they replace.
    """
    document = read_docx(source)
    paragraph = document.paragraphs[0]
    lines = list(paragraph.lines)
    line = lines[CHORD_LINE]
    run = line.runs[-1]
    assert run.text.endswith("G/B   C")
    runs: tuple[Run, ...]
    if fine:
        runs = (
            replace(run, text=run.text[:-1]),
            replace(run, text=" ", size=2.0),
            replace(run, text="C"),
        )
    else:
        runs = (replace(run, text=run.text[:-1] + " C"),)
    lines[CHORD_LINE] = replace(line, runs=(*line.runs[:-1], *runs))
    changed = replace(document, paragraphs=(replace(paragraph, lines=tuple(lines)),))
    target.write_bytes(to_bytes(changed))
    return target
